frappe.ui.form.on("Salesforce MCP Settings", {
  refresh(frm) {
    frm.add_custom_button(__("Open AI Assistant"), () => window.open("/salesforce-ai", "_blank"));
  },
  ai_provider(frm) {
    const defaults = {
      "OpenAI": "gpt-5.6",
      "Claude": "claude-sonnet-4-5",
      "Gemini": "gemini-2.5-flash",
      "Azure OpenAI": "",
      "Local LLM (OpenAI-compatible)": "",
    };
    if (Object.prototype.hasOwnProperty.call(defaults, frm.doc.ai_provider)) {
      frm.set_value("openai_model", defaults[frm.doc.ai_provider]);
    }
  },
});
