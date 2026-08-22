import frappe

from salesforce_mcp_ai.services.mcp_service import SalesforceMCPService
from salesforce_mcp_ai.utils.security import require_app_role, require_login


@frappe.whitelist()
def get_mcp_tools():
    user = require_login()
    require_app_role(user)
    with SalesforceMCPService(user) as mcp:
        return [
            {"name": tool.get("name"), "description": tool.get("description", "")}
            for tool in mcp.list_tools()
        ]

