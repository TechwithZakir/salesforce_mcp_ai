import frappe


def get_context(context):
    if frappe.session.user == "Guest":
        frappe.local.flags.redirect_location = "/login?redirect-to=/salesforce-ai"
        raise frappe.Redirect
    context.no_cache = 1
    context.title = "Salesforce Headless MCP AI"
    context.csrf_token = frappe.session.data.csrf_token
    settings = frappe.get_single("Salesforce MCP Settings")
    context.debug_panel_enabled = bool(settings.enable_debug_panel)
    return context
