from __future__ import annotations

import json
from typing import Any

import frappe
import httpx

from salesforce_mcp_ai.services.salesforce_service import SalesforceService
from salesforce_mcp_ai.utils.security import validate_https_url

PROTOCOL_VERSION = "2025-06-18"
SAFE_TOOLS = {"discover", "describe", "dispatch_readonly"}
WRITE_TOOL = "dispatch"
SOBJECT_READ_TOOLS = {
    "getobjectschema",
    "soqlquery",
    "find",
    "getidentity",
    "listrecentsobjectrecords",
    "getrelatedrecords",
}


class MCPError(RuntimeError):
    pass


def _normalized_tool_name(name: str) -> str:
    return "".join(character for character in (name or "").lower() if character.isalnum())


def is_sobject_server(url: str) -> bool:
    return "/platform/sobject-" in url.lower()


def tool_is_read_only(tool: dict, *, sobject_server: bool = False) -> bool:
    annotation = (tool.get("annotations") or {}).get("readOnlyHint")
    if annotation is not None:
        return bool(annotation)
    name = tool.get("name", "")
    if sobject_server:
        return _normalized_tool_name(name) in SOBJECT_READ_TOOLS
    return name in SAFE_TOOLS


def filter_tools(tools: list[dict], allow_write: bool, *, sobject_server: bool = False) -> list[dict]:
    if allow_write:
        if sobject_server:
            return tools
        allowed = SAFE_TOOLS | {WRITE_TOOL}
        return [tool for tool in tools if tool.get("name") in allowed]
    return [tool for tool in tools if tool_is_read_only(tool, sobject_server=sobject_server)]


class SalesforceMCPService:
    """Small synchronous Streamable HTTP MCP client scoped to one Frappe user."""

    def __init__(self, user: str | None = None):
        self.user = user or frappe.session.user
        self.settings = frappe.get_single("Salesforce MCP Settings")
        self.url = validate_https_url(self.settings.salesforce_mcp_url, salesforce_api_only=True)
        self.sobject_server = is_sobject_server(self.url)
        self.timeout = max(5, min(int(self.settings.request_timeout or 60), 120))
        self.salesforce = SalesforceService(self.user)
        self.session_id: str | None = None
        self.protocol_version = PROTOCOL_VERSION
        self._request_id = 0
        self._client = httpx.Client(timeout=self.timeout)
        self._connected = False
        self._tool_write_map: dict[str, bool] = {}

    def connect(self) -> "SalesforceMCPService":
        result = self._rpc(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "salesforce-mcp-ai-frappe", "version": "0.1.0"},
            },
            initializing=True,
        )
        if not result.get("protocolVersion"):
            raise MCPError("The Salesforce MCP server returned an invalid initialization response.")
        self.protocol_version = result["protocolVersion"]
        self._notify("notifications/initialized", {})
        self._connected = True
        return self

    def list_tools(self) -> list[dict]:
        self._ensure_connected()
        tools: list[dict] = []
        cursor = None
        while True:
            params = {"cursor": cursor} if cursor else {}
            result = self._rpc("tools/list", params)
            page = result.get("tools")
            if not isinstance(page, list):
                raise MCPError("The MCP server returned an invalid tool list.")
            tools.extend(page)
            cursor = result.get("nextCursor")
            if not cursor:
                break
        self._tool_write_map = {
            tool.get("name", ""): not tool_is_read_only(tool, sobject_server=self.sobject_server)
            for tool in tools
        }
        return filter_tools(
            tools,
            bool(self.settings.allow_write_operations),
            sobject_server=self.sobject_server,
        )

    def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict:
        self._ensure_connected()
        if tool_name not in self._tool_write_map:
            self.list_tools()
        is_write = self.is_write_tool(tool_name)
        if is_write and not self.settings.allow_write_operations:
            if tool_name == WRITE_TOOL or self.sobject_server:
                raise MCPError("Write operations are disabled for this Salesforce MCP connection.")
        allowed_names = set(self._tool_write_map)
        if tool_name not in allowed_names:
            raise MCPError(f"Unsupported Salesforce MCP tool: {tool_name}")
        if not isinstance(arguments, dict):
            raise MCPError("MCP tool arguments must be a JSON object.")
        result = self._rpc("tools/call", {"name": tool_name, "arguments": arguments})
        if result.get("isError"):
            raise MCPError(self._result_text(result) or f"Salesforce MCP tool {tool_name} failed.")
        return result

    def is_write_tool(self, tool_name: str) -> bool:
        if tool_name in self._tool_write_map:
            return self._tool_write_map[tool_name]
        if self.sobject_server:
            return _normalized_tool_name(tool_name) not in SOBJECT_READ_TOOLS
        return tool_name == WRITE_TOOL

    def agent_instructions(self) -> str:
        if self.sobject_server:
            return """This Salesforce MCP server exposes direct SObject tools. Use getObjectSchema when
field names are uncertain. Use soqlQuery for precise record queries and always include a WHERE clause
and LIMIT. Use find for cross-object text search. Never call a create, update, or delete tool unless the
user explicitly requested that mutation."""
        return """For Headless 360 operations follow discover, then describe, then dispatch_readonly.
Only use dispatch for an explicitly requested mutation when it is available."""

    def close(self) -> None:
        if self.session_id:
            try:
                self._client.delete(self.url, headers=self._headers())
            except httpx.HTTPError:
                pass
        self._client.close()
        self.session_id = None
        self._connected = False

    def __enter__(self):
        return self.connect()

    def __exit__(self, exc_type, exc, traceback):
        self.close()

    def _ensure_connected(self) -> None:
        if not self._connected:
            self.connect()

    def _headers(self, method: str | None = None, name: str | None = None, force_refresh=False) -> dict:
        headers = {
            "Authorization": f"Bearer {self.salesforce.get_valid_salesforce_token(force_refresh)}",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
            "MCP-Protocol-Version": self.protocol_version,
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        if method:
            headers["Mcp-Method"] = method
        if name:
            headers["Mcp-Name"] = name
        return headers

    def _rpc(self, method: str, params: dict, initializing: bool = False) -> dict:
        self._request_id += 1
        request_id = self._request_id
        body = {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}
        name = params.get("name") if method == "tools/call" else None
        for attempt in range(2):
            try:
                response = self._client.post(
                    self.url, json=body, headers=self._headers(method, name, force_refresh=attempt == 1)
                )
                if response.status_code == 401 and attempt == 0:
                    continue
                response.raise_for_status()
                if initializing:
                    self.session_id = response.headers.get("Mcp-Session-Id")
                payload = self._decode_response(response, request_id)
                if payload.get("error"):
                    error = payload["error"]
                    raise MCPError(error.get("message", "Salesforce MCP request failed."))
                result = payload.get("result")
                if not isinstance(result, dict):
                    raise MCPError("The Salesforce MCP server returned an invalid response.")
                return result
            except httpx.TimeoutException as exc:
                raise MCPError("The Salesforce MCP request timed out.") from exc
            except httpx.HTTPStatusError as exc:
                raise MCPError(f"Salesforce MCP is unavailable (HTTP {exc.response.status_code}).") from exc
            except httpx.HTTPError as exc:
                raise MCPError("Could not reach Salesforce MCP.") from exc
        raise MCPError("Salesforce authorization failed after token refresh.")

    def _notify(self, method: str, params: dict) -> None:
        body = {"jsonrpc": "2.0", "method": method, "params": params}
        response = self._client.post(self.url, json=body, headers=self._headers(method))
        response.raise_for_status()

    @staticmethod
    def _decode_response(response: httpx.Response, request_id: int) -> dict:
        content_type = response.headers.get("content-type", "")
        if "text/event-stream" not in content_type:
            return response.json()
        for block in response.text.replace("\r\n", "\n").split("\n\n"):
            data = "\n".join(line[5:].lstrip() for line in block.splitlines() if line.startswith("data:"))
            if not data:
                continue
            payload = json.loads(data)
            if payload.get("id") == request_id:
                return payload
        raise MCPError("The MCP event stream ended without a response.")

    @staticmethod
    def _result_text(result: dict) -> str:
        return "\n".join(
            item.get("text", "") for item in result.get("content", []) if item.get("type") == "text"
        )
