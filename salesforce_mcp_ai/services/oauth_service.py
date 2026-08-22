from __future__ import annotations

from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import frappe
import httpx
from frappe.utils import add_to_date, get_datetime, now_datetime
from frappe.utils.password import set_encrypted_password

from salesforce_mcp_ai.utils.pkce import generate_code_challenge, generate_code_verifier, generate_state
from salesforce_mcp_ai.utils.security import validate_https_url

STATE_TTL_SECONDS = 600


class SalesforceOAuthError(RuntimeError):
    pass


def parse_salesforce_issued_at(value) -> datetime:
    """Convert Salesforce epoch milliseconds to MariaDB-compatible naive UTC."""
    if value in (None, ""):
        return now_datetime()
    try:
        return get_datetime(
            datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc).replace(tzinfo=None)
        )
    except (TypeError, ValueError, OverflowError, OSError):
        return now_datetime()


class SalesforceOAuthService:
    def __init__(self):
        self.settings = frappe.get_single("Salesforce MCP Settings")
        self.login_url = validate_https_url(self.settings.salesforce_login_url)
        self.timeout = max(5, min(int(self.settings.request_timeout or 60), 120))

    @property
    def callback_url(self) -> str:
        return frappe.utils.get_url(
            "/api/method/salesforce_mcp_ai.api.auth.salesforce_callback"
        )

    def authorization_url(self, user: str) -> str:
        verifier = generate_code_verifier()
        state = generate_state()
        frappe.cache.set_value(
            f"salesforce_mcp_oauth:{state}",
            {"user": user, "verifier": verifier},
            expires_in_sec=STATE_TTL_SECONDS,
        )
        params = {
            "response_type": "code",
            "client_id": self.settings.external_client_app_consumer_key,
            "redirect_uri": self.callback_url,
            "scope": "mcp_api refresh_token offline_access",
            "state": state,
            "code_challenge": generate_code_challenge(verifier),
            "code_challenge_method": "S256",
        }
        return f"{self.login_url}/services/oauth2/authorize?{urlencode(params)}"

    def consume_state(self, state: str) -> dict:
        key = f"salesforce_mcp_oauth:{state}"
        payload = frappe.cache.get_value(key)
        frappe.cache.delete_value(key)
        if not payload or not payload.get("user") or not payload.get("verifier"):
            raise SalesforceOAuthError("OAuth state is invalid or expired. Please reconnect.")
        return payload

    def exchange_code(self, code: str, verifier: str) -> dict:
        data = {
            "grant_type": "authorization_code",
            "client_id": self.settings.external_client_app_consumer_key,
            "redirect_uri": self.callback_url,
            "code": code,
            "code_verifier": verifier,
        }
        secret = self.settings.get_password("external_client_app_client_secret", raise_exception=False)
        if secret:
            data["client_secret"] = secret
        return self._token_request(data)

    def refresh(self, refresh_token: str) -> dict:
        data = {
            "grant_type": "refresh_token",
            "client_id": self.settings.external_client_app_consumer_key,
            "refresh_token": refresh_token,
        }
        secret = self.settings.get_password("external_client_app_client_secret", raise_exception=False)
        if secret:
            data["client_secret"] = secret
        return self._token_request(data)

    def _token_request(self, data: dict) -> dict:
        try:
            response = httpx.post(
                f"{self.login_url}/services/oauth2/token", data=data, timeout=self.timeout
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise SalesforceOAuthError("Salesforce rejected the OAuth request.") from exc
        if not payload.get("access_token"):
            raise SalesforceOAuthError("Salesforce did not return an access token.")
        return payload

    def save_connection(self, user: str, token: dict) -> None:
        name = frappe.db.exists("Salesforce Connection", {"frappe_user": user})
        doc = frappe.get_doc("Salesforce Connection", name) if name else frappe.new_doc("Salesforce Connection")
        doc.frappe_user = user
        doc.salesforce_instance_url = token.get("instance_url")
        doc.salesforce_identity_url = token.get("id")
        doc.salesforce_user_id = (token.get("id") or "").rstrip("/").split("/")[-1] or None
        doc.connected = 1
        issued = parse_salesforce_issued_at(token.get("issued_at"))
        doc.token_issued_at = issued
        doc.token_expiry = issued + timedelta(hours=2)
        doc.last_connected_on = now_datetime()
        doc.flags.ignore_permissions = True
        doc.save()
        set_encrypted_password(
            "Salesforce Connection", doc.name, token["access_token"], fieldname="access_token"
        )
        if token.get("refresh_token"):
            set_encrypted_password(
                "Salesforce Connection", doc.name, token["refresh_token"], fieldname="refresh_token"
            )
        frappe.db.commit()
