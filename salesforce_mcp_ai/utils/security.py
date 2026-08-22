from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlparse

import frappe

MAX_PROMPT_LENGTH = 8000
MAX_LOG_TEXT = 12000


def require_login() -> str:
    if frappe.session.user == "Guest":
        frappe.throw("Please sign in to use Salesforce MCP AI.", frappe.AuthenticationError)
    return frappe.session.user


def require_app_role(user: str | None = None) -> None:
    user = user or require_login()
    if not set(frappe.get_roles(user)).intersection(
        {"Salesforce MCP User", "Salesforce MCP Manager", "System Manager"}
    ):
        frappe.throw("You do not have permission to use Salesforce MCP AI.", frappe.PermissionError)


def validate_prompt(message: str) -> str:
    message = (message or "").strip()
    if not message:
        frappe.throw("Please enter a question.")
    if len(message) > MAX_PROMPT_LENGTH:
        frappe.throw(f"Questions are limited to {MAX_PROMPT_LENGTH} characters.")
    return message


def validate_https_url(url: str, *, salesforce_api_only: bool = False) -> str:
    parsed = urlparse((url or "").strip())
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("A valid HTTPS URL is required.")
    host = parsed.hostname.lower()
    if salesforce_api_only and host != "api.salesforce.com":
        raise ValueError("The MCP endpoint must use api.salesforce.com.")
    return url.rstrip("/")


def safe_json(value: Any, limit: int = MAX_LOG_TEXT) -> str:
    text = json.dumps(value, ensure_ascii=False, default=str, separators=(",", ":"))
    return text if len(text) <= limit else text[:limit] + "…[truncated]"


def redact(value: Any) -> Any:
    sensitive = {"access_token", "refresh_token", "client_secret", "authorization", "api_key"}
    if isinstance(value, dict):
        return {key: "[REDACTED]" if key.lower() in sensitive else redact(val) for key, val in value.items()}
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value

