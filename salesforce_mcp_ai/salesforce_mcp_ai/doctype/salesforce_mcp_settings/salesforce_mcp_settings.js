frappe.ui.form.on("Salesforce MCP Settings", {
  refresh(frm) {
    frm.add_custom_button(__("Open AI Assistant"), () => window.open("/salesforce-ai", "_blank"));
  },
});

