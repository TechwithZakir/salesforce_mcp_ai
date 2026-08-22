from __future__ import annotations

from datetime import timedelta

import frappe
from frappe.utils import now_datetime
from frappe.utils.password import remove_encrypted_password, set_encrypted_password

from salesforce_mcp_ai.services.oauth_service import SalesforceOAuthError, SalesforceOAuthService


class SalesforceNotConnected(RuntimeError):
    pass


class SalesforceService:
    def __init__(self, user: str):
        self.user = user

    def get_connection(self):
        name = frappe.db.exists("Salesforce Connection", {"frappe_user": self.user})
        if not name:
            raise SalesforceNotConnected("Connect your Salesforce account first.")
        doc = frappe.get_doc("Salesforce Connection", name)
        if doc.frappe_user != self.user or not doc.connected:
            raise SalesforceNotConnected("Connect your Salesforce account first.")
        return doc

    def get_valid_salesforce_token(self, force_refresh: bool = False) -> str:
        doc = self.get_connection()
        token = doc.get_password("access_token", raise_exception=False)
        expiry = doc.token_expiry
        if token and not force_refresh and (not expiry or expiry > now_datetime() + timedelta(minutes=5)):
            return token
        refresh_token = doc.get_password("refresh_token", raise_exception=False)
        if not refresh_token:
            self._disconnect(doc)
            raise SalesforceNotConnected("Your Salesforce session expired. Please reconnect.")
        try:
            payload = SalesforceOAuthService().refresh(refresh_token)
            doc.salesforce_instance_url = payload.get("instance_url") or doc.salesforce_instance_url
            doc.token_issued_at = now_datetime()
            doc.token_expiry = now_datetime() + timedelta(hours=2)
            doc.last_token_refresh = now_datetime()
            doc.flags.ignore_permissions = True
            doc.save()
            set_encrypted_password(
                "Salesforce Connection", doc.name, payload["access_token"], fieldname="access_token"
            )
            if payload.get("refresh_token"):
                set_encrypted_password(
                    "Salesforce Connection", doc.name, payload["refresh_token"], fieldname="refresh_token"
                )
            frappe.db.commit()
            return payload["access_token"]
        except SalesforceOAuthError:
            self._disconnect(doc)
            raise

    @staticmethod
    def _disconnect(doc) -> None:
        doc.connected = 0
        doc.flags.ignore_permissions = True
        doc.save()
        remove_encrypted_password("Salesforce Connection", doc.name, fieldname="access_token")
        remove_encrypted_password("Salesforce Connection", doc.name, fieldname="refresh_token")
        frappe.db.commit()
