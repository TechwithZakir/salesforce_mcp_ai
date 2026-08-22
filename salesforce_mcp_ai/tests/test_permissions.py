from types import SimpleNamespace
from unittest.mock import patch

from frappe.tests.utils import FrappeTestCase

from salesforce_mcp_ai.permissions import connection_permission, log_permission


class TestOwnership(FrappeTestCase):
    @patch("salesforce_mcp_ai.permissions.frappe.get_roles", return_value=["Salesforce MCP User"])
    def test_connection_owner_only(self, _roles):
        doc = SimpleNamespace(frappe_user="owner@example.com")
        self.assertTrue(connection_permission(doc, "owner@example.com"))
        self.assertFalse(connection_permission(doc, "other@example.com"))

    @patch("salesforce_mcp_ai.permissions.frappe.get_roles", return_value=["Salesforce MCP User"])
    def test_log_owner_only(self, _roles):
        doc = SimpleNamespace(user="owner@example.com")
        self.assertTrue(log_permission(doc, "owner@example.com"))
        self.assertFalse(log_permission(doc, "other@example.com"))

    @patch("salesforce_mcp_ai.permissions.frappe.get_roles", return_value=["Salesforce MCP Manager"])
    def test_manager_can_view_all(self, _roles):
        self.assertTrue(connection_permission(SimpleNamespace(frappe_user="owner"), "manager"))
        self.assertTrue(log_permission(SimpleNamespace(user="owner"), "manager"))

