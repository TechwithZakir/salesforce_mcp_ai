import frappe

from salesforce_mcp_ai.services.export_service import get_export, render_csv, render_pdf
from salesforce_mcp_ai.utils.security import require_app_role, require_login


@frappe.whitelist()
def download_response(export_id: str, format: str = "pdf"):
    user = require_login()
    require_app_role(user)
    payload = get_export(export_id, user)
    requested_format = (format or "pdf").lower()
    if requested_format == "csv":
        content = render_csv(payload)
        filename = "salesforce-mcp-analysis.csv"
    elif requested_format == "pdf":
        content = render_pdf(payload)
        filename = "salesforce-mcp-analysis.pdf"
    else:
        frappe.throw("Supported export formats are PDF and CSV.")
    frappe.local.response.filename = filename
    frappe.local.response.filecontent = content
    frappe.local.response.type = "download"
