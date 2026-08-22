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

    def test_object_definitions_are_hidden_by_default(self):
        result = {
            "structuredContent": {"fields": [
                {
                    "label": "Opportunity ID",
                    "name": "Id",
                    "type": "id",
                    "length": 18,
                    "required": False,
                    "picklistValues": [],
                    "referenceTo": [],
                }
            ]}
        }
        self.assertIsNone(build_presentation("schema", [result])["table"])

    def test_object_definitions_can_be_enabled(self):
        result = {
            "structuredContent": {"fields": [
                {
                    "label": "Opportunity ID",
                    "name": "Id",
                    "type": "id",
                    "length": 18,
                    "required": False,
                    "picklistValues": [],
                    "referenceTo": [],
                }
            ]}
        }
        presentation = build_presentation("schema", [result], include_object_definitions=True)
        self.assertEqual(presentation["table"]["total_rows"], 1)

    def test_salesforce_records_take_priority_over_larger_object_definition(self):
        fields = [
            {
                "label": f"Field {index}",
                "name": f"Field{index}",
                "type": "string",
                "length": 255,
                "required": False,
                "picklistValues": [],
                "referenceTo": [],
            }
            for index in range(20)
        ]
        opportunities = [
            {"Name": "Acme Renewal", "StageName": "Proposal", "Amount": 5000},
            {"Name": "Global Upgrade", "StageName": "Negotiation", "Amount": 9000},
        ]
        result = {"structuredContent": {"objectInfo": {"fields": fields}, "records": opportunities}}

        presentation = build_presentation("opportunities", [result], include_object_definitions=True)

        self.assertEqual(presentation["table"]["total_rows"], 2)
        self.assertEqual(presentation["table"]["columns"], ["Name", "StageName", "Amount"])
        self.assertTrue(any(metric["label"] == "Total Amount" for metric in presentation["metrics"]))
        self.assertEqual(presentation["charts"][0]["title"], "Amount by Name")
