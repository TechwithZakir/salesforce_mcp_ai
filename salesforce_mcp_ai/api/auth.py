from __future__ import annotations

from urllib.parse import quote

import frappe

from salesforce_mcp_ai.services.oauth_service import SalesforceOAuthService
from salesforce_mcp_ai.services.salesforce_service import SalesforceService
from salesforce_mcp_ai.utils.security import require_app_role, require_login


@frappe.whitelist()
def get_connection_status():
    user = require_login()
    require_app_role(user)
    settings = frappe.get_single("Salesforce MCP Settings")
    name = frappe.db.exists("Salesforce Connection", {"frappe_user": user})
    connection = frappe.get_doc("Salesforce Connection", name) if name else None
    return {
        "enabled": bool(settings.enabled),
        "has_connection": bool(connection),
        "connected": bool(connection and connection.connected),
        "salesforce_username": connection.salesforce_username if connection else None,
        "instance_url": connection.salesforce_instance_url if connection else None,
        "mode": "Write with confirmation" if settings.allow_write_operations else "Read Only",
        "ai_provider": settings.ai_provider or "OpenAI",
        "ai_model": settings.azure_openai_deployment if settings.ai_provider == "Azure OpenAI" else settings.openai_model,
        "trace_enabled": bool(settings.enable_mcp_trace),
    }


@frappe.whitelist()
def start_salesforce_oauth():
    user = require_login()
    require_app_role(user)
    settings = frappe.get_single("Salesforce MCP Settings")
    if not settings.enabled:
        frappe.throw("Salesforce MCP AI is disabled.")
    if not settings.external_client_app_consumer_key:
        frappe.throw("The Salesforce External Client App is not configured.")
    return {"authorization_url": SalesforceOAuthService().authorization_url(user)}


@frappe.whitelist(allow_guest=True)
def salesforce_callback(code: str | None = None, state: str | None = None, error: str | None = None, error_description: str | None = None):
    redirect = "/salesforce-ai"
    try:
        if error:
            raise RuntimeError(error_description or error)
        if not code or not state:
            raise RuntimeError("Salesforce returned an incomplete OAuth response.")
        service = SalesforceOAuthService()
        state_data = service.consume_state(state)
        token = service.exchange_code(code, state_data["verifier"])
        service.save_connection(state_data["user"], token)
        redirect += "?salesforce_connected=1"
    except Exception as exc:
        frappe.log_error(message=frappe.get_traceback(), title="Salesforce OAuth callback failed")
        redirect += f"?salesforce_error={quote(str(exc)[:300])}"
    frappe.local.response["type"] = "redirect"
    frappe.local.response["location"] = redirect


@frappe.whitelist()
def disconnect_salesforce():
    user = require_login()
    require_app_role(user)
    name = frappe.db.exists("Salesforce Connection", {"frappe_user": user})
    if name:
        doc = frappe.get_doc("Salesforce Connection", name)
        SalesforceService._disconnect(doc)
        frappe.delete_doc("Salesforce Connection", name, ignore_permissions=True)
        frappe.db.commit()
    return {"connected": False, "has_connection": False}
