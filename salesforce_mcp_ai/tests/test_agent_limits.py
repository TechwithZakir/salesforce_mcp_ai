from frappe.tests.utils import FrappeTestCase

from salesforce_mcp_ai.services.openai_service import AgentError, ensure_tool_call_budget


class TestAgentLimitConfiguration(FrappeTestCase):
    def test_default_maximum_is_six(self):
        settings = self.get_settings()
        self.assertEqual(int(settings.maximum_mcp_tool_calls), 6)

    def test_maximum_is_enforced_across_calls(self):
        ensure_tool_call_budget(6, 6)
        with self.assertRaisesRegex(AgentError, "Maximum MCP tool calls reached"):
            ensure_tool_call_budget(7, 6)

    @staticmethod
    def get_settings():
        import frappe
        return frappe.get_single("Salesforce MCP Settings")
