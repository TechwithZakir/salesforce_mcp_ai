from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from salesforce_mcp_ai.services.oauth_service import (
    SalesforceOAuthError,
    SalesforceOAuthService,
    parse_salesforce_issued_at,
)


class TestOAuthState(FrappeTestCase):
    def test_salesforce_timestamp_is_naive_utc(self):
        issued = parse_salesforce_issued_at("1787379841167")
        self.assertIsNone(issued.tzinfo)

    def test_state_is_single_use(self):
        service = object.__new__(SalesforceOAuthService)
        frappe.cache.set_value("salesforce_mcp_oauth:test-state", {"user": "test@example.com", "verifier": "secret"}, expires_in_sec=60)
        self.assertEqual(service.consume_state("test-state")["user"], "test@example.com")
        with self.assertRaises(SalesforceOAuthError):
            service.consume_state("test-state")
