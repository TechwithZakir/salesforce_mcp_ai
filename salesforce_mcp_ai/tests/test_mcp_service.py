from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from salesforce_mcp_ai.services.mcp_service import (
    MCPError,
    SalesforceMCPService,
    filter_tools,
    is_sobject_server,
    tool_is_read_only,
)


class TestMCPToolSafety(FrappeTestCase):
    def test_write_tool_filtering(self):
        tools = [{"name": name} for name in ["discover", "describe", "dispatch", "dispatch_readonly", "unknown"]]
        self.assertEqual(
            [tool["name"] for tool in filter_tools(tools, False)],
            ["discover", "describe", "dispatch_readonly"],
        )
        self.assertIn("dispatch", [tool["name"] for tool in filter_tools(tools, True)])

    def test_sobject_read_only_filtering(self):
        tools = [
            {"name": "getObjectSchema"},
            {"name": "soqlQuery"},
            {"name": "find"},
            {"name": "createSobjectRecord"},
            {"name": "deleteSobjectRecord"},
        ]
        filtered = filter_tools(tools, False, sobject_server=True)
        self.assertEqual(
            [tool["name"] for tool in filtered],
            ["getObjectSchema", "soqlQuery", "find"],
        )
        self.assertEqual(len(filter_tools(tools, True, sobject_server=True)), len(tools))

    def test_mcp_read_only_annotation_takes_precedence(self):
        self.assertTrue(
            tool_is_read_only(
                {"name": "futureReadTool", "annotations": {"readOnlyHint": True}},
                sobject_server=True,
            )
        )
        self.assertFalse(
            tool_is_read_only(
                {"name": "futureMutation", "annotations": {"readOnlyHint": False}},
                sobject_server=True,
            )
        )

    def test_sobject_server_detection(self):
        self.assertTrue(
            is_sobject_server("https://api.salesforce.com/platform/mcp/v1/platform/sobject-all")
        )

    def test_sobject_mutation_is_classified_as_write(self):
        service = object.__new__(SalesforceMCPService)
        service.sobject_server = True
        service._tool_write_map = {
            "soqlQuery": False,
            "createSobjectRecord": True,
            "deleteSobjectRecord": True,
        }
        self.assertFalse(service.is_write_tool("soqlQuery"))
        self.assertTrue(service.is_write_tool("createSobjectRecord"))
        self.assertTrue(service.is_write_tool("deleteSobjectRecord"))

    def test_call_tool_blocks_write_in_python(self):
        service = object.__new__(SalesforceMCPService)
        service.settings = MagicMock(allow_write_operations=0)
        service._connected = True
        with self.assertRaisesRegex(MCPError, "Write operations are disabled"):
            service.call_tool("dispatch", {"operation": "anything"})
