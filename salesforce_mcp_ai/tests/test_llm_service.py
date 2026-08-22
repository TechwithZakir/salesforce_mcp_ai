from types import SimpleNamespace
from unittest.mock import MagicMock

from frappe.tests.utils import FrappeTestCase

from salesforce_mcp_ai.services.llm_service import (
    ClaudeSession,
    GeminiSession,
    OpenAICompatibleSession,
    create_llm_session,
    normalized_tools,
)


class TestLLMProviders(FrappeTestCase):
    def settings(self, provider):
        settings = MagicMock()
        settings.ai_provider = provider
        settings.openai_model = "test-model"
        settings.temperature = 0.2
        settings.max_tokens = 1000
        settings.request_timeout = 60
        settings.local_llm_base_url = "http://127.0.0.1:11434/v1"
        settings.azure_openai_endpoint = "https://example.openai.azure.com"
        settings.azure_openai_deployment = "deployment"
        settings.azure_openai_api_version = "v1"
        settings.get_password.return_value = "test-key"
        return settings

    def test_mcp_schema_is_normalized(self):
        result = normalized_tools([{"name": "discover", "description": "Find", "inputSchema": {"type": "object"}}])
        self.assertEqual(result[0]["parameters"], {"type": "object"})

    def test_provider_factory(self):
        tools = [{"name": "discover", "inputSchema": {"type": "object"}}]
        self.assertIsInstance(create_llm_session(self.settings("OpenAI"), "system", tools), OpenAICompatibleSession)
        self.assertIsInstance(create_llm_session(self.settings("Claude"), "system", tools), ClaudeSession)
        self.assertIsInstance(create_llm_session(self.settings("Gemini"), "system", tools), GeminiSession)
