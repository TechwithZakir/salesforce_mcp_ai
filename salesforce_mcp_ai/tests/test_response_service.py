import unittest

from salesforce_mcp_ai.services.response_service import build_presentation


class TestResponsePresentation(unittest.TestCase):
    def test_extracts_nested_salesforce_records_and_builds_analytics(self):
        result = {
            "structuredContent": {
                "body": {
                    "records": [
                        {"Name": "Acme", "StageName": "Prospecting", "Amount": 100},
                        {"Name": "Global", "StageName": "Proposal", "Amount": 300},
                    ]
                }
            }
        }
        presentation = build_presentation("answer", [result])
        self.assertEqual(presentation["table"]["total_rows"], 2)
        self.assertIn("Amount", presentation["table"]["columns"])
        self.assertTrue(presentation["charts"])
        self.assertTrue(any(item["label"] == "Total Amount" for item in presentation["metrics"]))

    def test_plain_text_has_no_fake_table(self):
        presentation = build_presentation("answer", [{"content": [{"type": "text", "text": "No records"}]}])
        self.assertIsNone(presentation["table"])
