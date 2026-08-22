import frappe

from salesforce_mcp_ai.services.openai_service import OpenAIAgentService
from salesforce_mcp_ai.utils.security import require_app_role, require_login, validate_prompt


def _friendly_error(exc: Exception) -> None:
    frappe.log_error(message=frappe.get_traceback(), title="Salesforce MCP AI request failed")
    known = str(exc) or "The request could not be completed."
    frappe.throw(known[:500])


@frappe.whitelist()
def ask_salesforce(message: str):
    user = require_login()
    require_app_role(user)
    message = validate_prompt(message)
    try:
        return OpenAIAgentService(user).run_agent(message)
    except Exception as exc:
        _friendly_error(exc)


@frappe.whitelist()
def confirm_salesforce_action(confirmation_id: str):
    user = require_login()
    require_app_role(user)
    try:
        return OpenAIAgentService(user).execute_confirmed_action(confirmation_id)
    except Exception as exc:
        _friendly_error(exc)


@frappe.whitelist()
def cancel_salesforce_action(confirmation_id: str):
    user = require_login()
    require_app_role(user)
    key = f"salesforce_mcp_confirmation:{confirmation_id}"
    pending = frappe.cache.get_value(key)
    if pending and pending.get("user") == user:
        frappe.cache.delete_value(key)
    return {"cancelled": True}

