from datetime import timedelta
from unittest.mock import MagicMock, patch

from frappe.tests.utils import FrappeTestCase
from frappe.utils import now_datetime

from salesforce_mcp_ai.services.salesforce_service import SalesforceService


class TestTokenRefresh(FrappeTestCase):
    @patch("salesforce_mcp_ai.services.salesforce_service.frappe.db.commit")
    @patch("salesforce_mcp_ai.services.salesforce_service.SalesforceOAuthService")
    def test_expired_token_refreshes(self, oauth_cls, _commit):
        doc = MagicMock(token_expiry=now_datetime() - timedelta(minutes=1), salesforce_instance_url="https://old.example")
        doc.get_password.side_effect = ["old-access", "refresh"]
        oauth_cls.return_value.refresh.return_value = {"access_token": "new-access", "instance_url": "https://new.example"}
        service = SalesforceService("user@example.com")
        service.get_connection = MagicMock(return_value=doc)
        self.assertEqual(service.get_valid_salesforce_token(), "new-access")
        oauth_cls.return_value.refresh.assert_called_once_with("refresh")

