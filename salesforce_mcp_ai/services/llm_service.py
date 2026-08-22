from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx
from openai import AzureOpenAI, OpenAI


class LLMProviderError(RuntimeError):
    pass


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMResult:
    text: str
    tool_calls: list[ToolCall]


def normalized_tools(mcp_tools: list[dict]) -> list[dict]:
    return [
        {
            "name": tool["name"],
            "description": (tool.get("description") or "Salesforce MCP tool")[:1024],
            "parameters": tool.get("inputSchema") or {"type": "object", "properties": {}},
        }
        for tool in mcp_tools
    ]


class BaseLLMSession:
    def __init__(self, settings, instructions: str, tools: list[dict]):
        self.settings = settings
        self.instructions = instructions
        self.tools = normalized_tools(tools)
        self.model = settings.openai_model
        self.temperature = float(settings.temperature or 0.2)
        self.max_tokens = int(settings.max_tokens or 4000)
        self.timeout = max(5, min(int(settings.request_timeout or 60), 120))

    def start(self, prompt: str) -> LLMResult:
        raise NotImplementedError

    def continue_with(self, outputs: list[tuple[ToolCall, dict, bool]]) -> LLMResult:
        raise NotImplementedError


class OpenAICompatibleSession(BaseLLMSession):
    def __init__(self, settings, instructions, tools, *, provider: str):
        super().__init__(settings, instructions, tools)
        api_key = settings.get_password("openai_api_key", raise_exception=False)
        self.provider = provider
        kwargs: dict[str, Any] = {"api_key": api_key or "local-no-key", "timeout": self.timeout, "max_retries": 1}
        if provider == "Local LLM (OpenAI-compatible)":
            kwargs["base_url"] = settings.local_llm_base_url.rstrip("/")
        elif provider == "Azure OpenAI":
            endpoint = settings.azure_openai_endpoint.rstrip("/")
            self.model = settings.azure_openai_deployment
            api_version = (settings.azure_openai_api_version or "v1").strip()
            if api_version.lower() != "v1":
                self.client = AzureOpenAI(
                    api_key=api_key,
                    azure_endpoint=endpoint,
                    api_version=api_version,
                    timeout=self.timeout,
                    max_retries=1,
                )
            else:
                kwargs["base_url"] = f"{endpoint}/openai/v1"
                kwargs["default_headers"] = {"api-key": api_key}
                self.client = OpenAI(**kwargs)
        if not hasattr(self, "client"):
            self.client = OpenAI(**kwargs)
        self.messages: list[dict] = []

    def start(self, prompt: str) -> LLMResult:
        self.messages = [
            {"role": "system", "content": self.instructions},
            {"role": "user", "content": prompt},
        ]
        return self._complete()

    def continue_with(self, outputs: list[tuple[ToolCall, dict, bool]]) -> LLMResult:
        for call, result, is_error in outputs:
            self.messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": _json_text({"error": result} if is_error else result),
                }
            )
        return self._complete()

    def _complete(self) -> LLMResult:
        tools = [
            {"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["parameters"]}}
            for t in self.tools
        ]
        request: dict[str, Any] = {
            "model": self.model,
            "messages": self.messages,
        }
        if self.provider == "Local LLM (OpenAI-compatible)" or not self.model.lower().startswith("gpt-5"):
            request["temperature"] = self.temperature
        if tools:
            request["tools"] = tools
            request["tool_choice"] = "auto"
            if self.provider in {"OpenAI", "Azure OpenAI"}:
                # GPT-5 reasoning is not compatible with function tools on
                # /v1/chat/completions. Explicitly disable it for this adapter.
                request["reasoning_effort"] = "none"
        if self.provider == "Local LLM (OpenAI-compatible)":
            request["max_tokens"] = self.max_tokens
        else:
            request["max_completion_tokens"] = self.max_tokens
        try:
            response = self.client.chat.completions.create(**request)
            message = response.choices[0].message
        except Exception as exc:
            raise LLMProviderError(f"{self.provider} request failed: {_safe_error(exc)}") from exc
        self.messages.append(message.model_dump(exclude_none=True))
        calls = []
        for call in message.tool_calls or []:
            try:
                import json
                arguments = json.loads(call.function.arguments or "{}")
            except (ValueError, TypeError) as exc:
                raise LLMProviderError(f"{self.provider} returned invalid tool arguments.") from exc
            calls.append(ToolCall(call.id, call.function.name, arguments))
        return LLMResult(message.content or "", calls)


class ClaudeSession(BaseLLMSession):
    API_URL = "https://api.anthropic.com/v1/messages"

    def __init__(self, settings, instructions, tools):
        super().__init__(settings, instructions, tools)
        self.api_key = settings.get_password("openai_api_key")
        self.messages: list[dict] = []

    def start(self, prompt: str) -> LLMResult:
        self.messages = [{"role": "user", "content": prompt}]
        return self._complete()

    def continue_with(self, outputs: list[tuple[ToolCall, dict, bool]]) -> LLMResult:
        blocks = [
            {
                "type": "tool_result",
                "tool_use_id": call.id,
                "content": _json_text(result),
                "is_error": is_error,
            }
            for call, result, is_error in outputs
        ]
        self.messages.append({"role": "user", "content": blocks})
        return self._complete()

    def _complete(self) -> LLMResult:
        payload = {
            "model": self.model,
            "system": self.instructions,
            "messages": self.messages,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
        }
        if self.tools:
            payload["tools"] = [{"name": t["name"], "description": t["description"], "input_schema": t["parameters"]} for t in self.tools]
        try:
            response = httpx.post(
                self.API_URL,
                headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise LLMProviderError(f"Claude request failed: {_http_error(exc)}") from exc
        content = data.get("content")
        if not isinstance(content, list):
            raise LLMProviderError("Claude returned an invalid response.")
        self.messages.append({"role": "assistant", "content": content})
        calls = [ToolCall(block["id"], block["name"], block.get("input") or {}) for block in content if block.get("type") == "tool_use"]
        text = "\n".join(block.get("text", "") for block in content if block.get("type") == "text")
        return LLMResult(text, calls)


class GeminiSession(BaseLLMSession):
    def __init__(self, settings, instructions, tools):
        super().__init__(settings, instructions, tools)
        self.api_key = settings.get_password("openai_api_key")
        self.contents: list[dict] = []

    def start(self, prompt: str) -> LLMResult:
        self.contents = [{"role": "user", "parts": [{"text": prompt}]}]
        return self._complete()

    def continue_with(self, outputs: list[tuple[ToolCall, dict, bool]]) -> LLMResult:
        parts = []
        for call, result, is_error in outputs:
            response = {"error": result} if is_error else {"result": result}
            function_response = {"name": call.name, "response": response}
            if call.id:
                function_response["id"] = call.id
            parts.append({"functionResponse": function_response})
        self.contents.append({"role": "user", "parts": parts})
        return self._complete()

    def _complete(self) -> LLMResult:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{quote(self.model, safe='')}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": self.instructions}]},
            "contents": self.contents,
            "generationConfig": {"temperature": self.temperature, "maxOutputTokens": self.max_tokens},
        }
        if self.tools:
            payload["tools"] = [{"functionDeclarations": self.tools}]
            payload["toolConfig"] = {"functionCallingConfig": {"mode": "AUTO"}}
        try:
            response = httpx.post(url, headers={"x-goog-api-key": self.api_key, "content-type": "application/json"}, json=payload, timeout=self.timeout)
            response.raise_for_status()
            data = response.json()
            content = data["candidates"][0]["content"]
        except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
            raise LLMProviderError(f"Gemini request failed: {_http_error(exc)}") from exc
        self.contents.append(content)
        calls, text_parts = [], []
        for part in content.get("parts", []):
            if "functionCall" in part:
                call = part["functionCall"]
                calls.append(ToolCall(call.get("id") or "", call["name"], call.get("args") or {}))
            elif part.get("text"):
                text_parts.append(part["text"])
        return LLMResult("\n".join(text_parts), calls)


def create_llm_session(settings, instructions: str, tools: list[dict]) -> BaseLLMSession:
    provider = settings.ai_provider or "OpenAI"
    if provider in {"OpenAI", "Azure OpenAI", "Local LLM (OpenAI-compatible)"}:
        return OpenAICompatibleSession(settings, instructions, tools, provider=provider)
    if provider == "Claude":
        return ClaudeSession(settings, instructions, tools)
    if provider == "Gemini":
        return GeminiSession(settings, instructions, tools)
    raise LLMProviderError(f"Unsupported AI provider: {provider}")


def _json_text(value: Any) -> str:
    import json
    return json.dumps(value, ensure_ascii=False, default=str, separators=(",", ":"))


def _safe_error(exc: Exception) -> str:
    text = str(exc).replace("\n", " ")
    return text[:300] or "provider unavailable"


def _http_error(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        return f"HTTP {exc.response.status_code}"
    if isinstance(exc, httpx.TimeoutException):
        return "request timed out"
    return _safe_error(exc)
