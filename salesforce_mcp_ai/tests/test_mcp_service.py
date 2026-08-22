from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from salesforce_mcp_ai.services.mcp_service import MCPError, SalesforceMCPService, filter_tools


class TestMCPToolSafety(FrappeTestCase):
    def test_write_tool_filtering(self):
        tools = [{"name": name} for name in ["discover", "describe", "dispatch", "dispatch_readonly", "unknown"]]
        self.assertEqual(
            [tool["name"] for tool in filter_tools(tools, False)],
            ["discover", "describe", "dispatch_readonly"],
        )
        self.assertIn("dispatch", [tool["name"] for tool in filter_tools(tools, True)])

    def test_call_tool_blocks_write_in_python(self):
        service = object.__new__(SalesforceMCPService)
        service.settings = MagicMock(allow_write_operations=0)
        service._connected = True
        with self.assertRaisesRegex(MCPError, "Write operations are disabled"):
            service.call_tool("dispatch", {"operation": "anything"})

