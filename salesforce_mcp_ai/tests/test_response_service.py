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

        presentation = build_presentation("opportunities", [result])

        self.assertEqual(presentation["table"]["total_rows"], 2)
        self.assertEqual(presentation["table"]["columns"], ["Name", "StageName", "Amount"])
        self.assertTrue(any(metric["label"] == "Total Amount" for metric in presentation["metrics"]))
        self.assertEqual(presentation["charts"][0]["title"], "Amount by Name")

    def test_child_relationship_definitions_do_not_replace_lead_records(self):
        child_relationships = [
            {
                "childObject": f"RelatedObject{index}",
                "field": "LeadId",
                "relationshipName": f"RelatedObjects{index}",
            }
            for index in range(46)
        ]
        leads = [
            {"Name": f"Lead {index}", "Company": "Acme", "AnnualRevenue": index * 1000}
            for index in range(1, 11)
        ]
        tool_results = [
            {"structuredContent": {"childRelationships": child_relationships}},
            {"structuredContent": {"records": leads}},
        ]

        presentation = build_presentation("latest leads", tool_results)

        self.assertEqual(presentation["table"]["total_rows"], 10)
        self.assertEqual(presentation["table"]["columns"], ["Name", "Company", "AnnualRevenue"])
        self.assertTrue(any(metric["label"] == "Total AnnualRevenue" for metric in presentation["metrics"]))

    def test_child_relationship_definitions_are_hidden_without_records(self):
        result = {
            "structuredContent": {
                "childRelationships": [
                    {"childObject": "ActivityHistory", "field": "WhoId", "relationshipName": "ActivityHistories"}
                ]
            }
        }

        self.assertIsNone(build_presentation("schema", [result])["table"])

    def test_record_response_always_has_cards_chart_and_table(self):
        result = {
            "structuredContent": {
                "records": [
                    {"Id": "001", "Description": "First unique response"},
                    {"Id": "002", "Description": "Second unique response"},
                ]
            }
        }

        presentation = build_presentation("records", [result])

        self.assertTrue(presentation["metrics"])
        self.assertEqual(presentation["table"]["total_rows"], 2)
        self.assertTrue(presentation["charts"])
        self.assertEqual(sum(presentation["charts"][0]["values"]), 2)

    def test_semantic_table_formats_currency_numbers_email_and_website(self):
        result = {
            "structuredContent": {
                "records": [
                    {
                        "Name": "Acme",
                        "AnnualRevenue": 1250000,
                        "Employees": 12345,
                        "Email": "sales@example.com",
                        "Website": "https://example.com",
                        "CurrencyIsoCode": "USD",
                    }
                ]
            }
        }

        table = build_presentation("account", [result])["table"]
        values = dict(zip(table["columns"], table["rows"][0]))

        self.assertEqual(values["AnnualRevenue"], "USD 1,250,000.00")
        self.assertEqual(values["Employees"], "12,345")
        self.assertEqual(table["column_types"]["Email"], "email")
        self.assertEqual(table["column_types"]["Website"], "url")
