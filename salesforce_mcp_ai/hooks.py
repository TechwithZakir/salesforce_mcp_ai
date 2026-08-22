app_name = "salesforce_mcp_ai"
app_title = "Salesforce Headless MCP AI"
app_publisher = "Salesforce MCP AI contributors"
app_description = "Frappe AI assistant for Salesforce Hosted MCP"
app_email = "support@example.com"
app_license = "MIT"
required_apps = ["frappe"]
after_install = "salesforce_mcp_ai.install.after_install"

fixtures = [
    {"dt": "Role", "filters": [["name", "in", ["Salesforce MCP User", "Salesforce MCP Manager"]]]}
]

permission_query_conditions = {
    "Salesforce Connection": "salesforce_mcp_ai.permissions.connection_query",
    "Salesforce MCP Log": "salesforce_mcp_ai.permissions.log_query",
}
has_permission = {
    "Salesforce Connection": "salesforce_mcp_ai.permissions.connection_permission",
    "Salesforce MCP Log": "salesforce_mcp_ai.permissions.log_permission",
}
