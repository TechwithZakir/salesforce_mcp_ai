import ipaddress
from urllib.parse import urlparse

import frappe
from frappe.model.document import Document


class SalesforceMCPSettings(Document):
    def validate(self):
        self.ai_provider = self.ai_provider or "OpenAI"
        self.temperature = max(0.0, min(float(self.temperature or 0), 2.0))
        self.max_tokens = max(1, min(int(self.max_tokens or 4000), 128000))
        if self.ai_provider != "Azure OpenAI" and not self.openai_model:
            frappe.throw("Model is required for the selected AI provider.")
        if self.ai_provider == "Local LLM (OpenAI-compatible)":
            self._validate_local_url()
        if self.ai_provider == "Azure OpenAI":
            parsed = urlparse(self.azure_openai_endpoint or "")
            if parsed.scheme != "https" or not parsed.hostname:
                frappe.throw("Azure OpenAI Endpoint must be a valid HTTPS URL.")
            if not self.azure_openai_deployment:
                frappe.throw("Azure OpenAI Deployment is required.")

    def _validate_local_url(self):
        parsed = urlparse(self.local_llm_base_url or "")
        if not parsed.hostname or parsed.username or parsed.password:
            frappe.throw("Enter a valid Local LLM Base URL without embedded credentials.")
        loopback = parsed.hostname.lower() == "localhost"
        try:
            loopback = loopback or ipaddress.ip_address(parsed.hostname).is_loopback
        except ValueError:
            pass
        if parsed.scheme != "https" and not (parsed.scheme == "http" and loopback):
            frappe.throw("Remote Local LLM endpoints must use HTTPS; HTTP is allowed only on loopback.")
