"""Minimal Streamable HTTP MCP client used by the DMS capability registry.

The client deliberately does not turn a registered server into unrestricted
execution authority. It only speaks JSON-RPC, keeps credentials out of the
database, and leaves risk/authorization decisions to Agent Runtime and the
bound ProcessAction.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlparse

import requests
from django.conf import settings


MCP_PROTOCOL_VERSION = "2025-06-18"
_TOKEN_KEY_PATTERN = re.compile(r"[^A-Z0-9]+")


class McpClientError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class McpClientSettings:
    timeout_seconds: float
    allowed_hosts: tuple[str, ...]
    require_https: bool
    origin: str

    @classmethod
    def from_django(cls) -> "McpClientSettings":
        raw_hosts = getattr(settings, "MCP_CLIENT_ALLOWED_HOSTS", ())
        if isinstance(raw_hosts, str):
            raw_hosts = raw_hosts.split(",")
        hosts = tuple(str(item).strip().lower() for item in (raw_hosts or ()) if str(item).strip())
        return cls(
            timeout_seconds=float(getattr(settings, "MCP_CLIENT_TIMEOUT_SECONDS", 20)),
            allowed_hosts=hosts,
            require_https=bool(getattr(settings, "MCP_CLIENT_REQUIRE_HTTPS", False)),
            origin=str(getattr(settings, "MCP_CLIENT_ORIGIN", "") or "").strip(),
        )


def _server_token(server_code: str) -> str:
    token_map = getattr(settings, "MCP_SERVER_TOKENS", {})
    if isinstance(token_map, dict):
        configured = token_map.get(server_code)
        if configured:
            return str(configured)
    env_key = f"DMS_MCP_TOKEN_{_TOKEN_KEY_PATTERN.sub('_', server_code.upper()).strip('_')}"
    return str(os.environ.get(env_key, "") or "")


def _validate_endpoint(endpoint_url: str, config: McpClientSettings) -> tuple[str, str]:
    parsed = urlparse(str(endpoint_url or "").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise McpClientError("MCP_ENDPOINT_INVALID", "MCP 地址必须是带主机名的 HTTP 或 HTTPS 地址。")
    if parsed.username or parsed.password:
        raise McpClientError("MCP_ENDPOINT_INVALID", "MCP 地址不能内嵌用户名或密码。")
    query_keys = {key.lower() for key in parse_qs(parsed.query).keys()}
    if query_keys.intersection({"token", "access_token", "api_key", "apikey", "secret"}):
        raise McpClientError("MCP_ENDPOINT_SECRET", "MCP 凭据不能通过 URL 查询参数传递。")
    hostname = parsed.hostname.lower()
    if config.require_https and parsed.scheme != "https":
        raise McpClientError("MCP_HTTPS_REQUIRED", "当前环境只允许通过 HTTPS 连接 MCP 服务。")
    if config.allowed_hosts and hostname not in config.allowed_hosts:
        raise McpClientError("MCP_HOST_NOT_ALLOWED", "MCP 主机不在服务端允许的连接范围内。")
    return parsed.geturl(), hostname


def _json_from_sse(text: str) -> dict[str, Any] | None:
    events: list[dict[str, Any]] = []
    data_lines: list[str] = []
    for line in str(text or "").splitlines() + [""]:
        if line.startswith("data:"):
            data_lines.append(line[5:].lstrip())
        elif not line.strip() and data_lines:
            try:
                value = json.loads("\n".join(data_lines))
            except ValueError:
                data_lines = []
                continue
            if isinstance(value, dict):
                events.append(value)
            data_lines = []
    return events[-1] if events else None


class StreamableHttpMcpClient:
    """One short-lived MCP session for initialize/list/call operations."""

    def __init__(self, server, *, config: McpClientSettings | None = None):
        self.server = server
        self.config = config or McpClientSettings.from_django()
        self.endpoint_url, self.endpoint_host = _validate_endpoint(server.endpoint_url, self.config)
        if server.transport != "streamable_http":
            raise McpClientError("MCP_TRANSPORT_UNSUPPORTED", "当前客户端只支持 Streamable HTTP MCP。")
        self.session_id = ""
        self._request_id = 0
        self._initialized = False

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
            "MCP-Protocol-Version": MCP_PROTOCOL_VERSION,
            "User-Agent": "DMS-AgentRuntime-MCP/1.0",
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        if self.config.origin:
            headers["Origin"] = self.config.origin
        server_auth_mode = str(self.server.auth_mode or "none")
        if server_auth_mode == "token":
            token = _server_token(self.server.server_code)
            if not token:
                raise McpClientError("MCP_TOKEN_MISSING", "MCP 服务配置为 Token 认证，但服务端没有注入令牌。")
            headers["Authorization"] = f"Bearer {token}"
        elif server_auth_mode in {"oauth2", "iam"}:
            raise McpClientError("MCP_AUTH_UNSUPPORTED", "当前客户端暂未直接托管 OAuth2/IAM 令牌，请通过网关注入认证。")
        return headers

    def _post(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        try:
            response = requests.post(
                self.endpoint_url,
                headers=self._headers(),
                json=payload,
                timeout=self.config.timeout_seconds,
            )
        except requests.RequestException as exc:
            raise McpClientError("MCP_UNAVAILABLE", "无法连接已登记的 MCP 服务。") from exc
        response_session = response.headers.get("Mcp-Session-Id") or response.headers.get("mcp-session-id")
        if response_session:
            self.session_id = response_session
        if response.status_code >= 400:
            raise McpClientError("MCP_HTTP_ERROR", f"MCP 服务返回 HTTP {response.status_code}。")
        if response.status_code == 202 or not response.content:
            return None
        content_type = (response.headers.get("Content-Type") or "").lower()
        try:
            if "text/event-stream" in content_type:
                result = _json_from_sse(response.text)
            else:
                result = response.json()
        except ValueError as exc:
            raise McpClientError("MCP_INVALID_RESPONSE", "MCP 服务返回了无法解析的 JSON-RPC 响应。") from exc
        if result is not None and not isinstance(result, dict):
            raise McpClientError("MCP_INVALID_RESPONSE", "MCP 服务返回的数据结构不是 JSON-RPC 对象。")
        if isinstance(result, dict) and result.get("error"):
            error = result.get("error")
            message = error.get("message") if isinstance(error, dict) else str(error)
            raise McpClientError("MCP_RPC_ERROR", str(message or "MCP 工具调用失败。"))
        return result

    def _request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._request_id += 1
        response = self._post({"jsonrpc": "2.0", "id": self._request_id, "method": method, "params": params or {}})
        if not isinstance(response, dict) or not isinstance(response.get("result"), dict):
            raise McpClientError("MCP_INVALID_RESPONSE", f"MCP {method} 未返回有效 result。")
        return response["result"]

    def _notification(self, method: str, params: dict[str, Any] | None = None) -> None:
        self._post({"jsonrpc": "2.0", "method": method, "params": params or {}})

    def initialize(self) -> dict[str, Any]:
        result = self._request(
            "initialize",
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "dms-agent-runtime", "version": "1.0"},
            },
        )
        self._notification("notifications/initialized")
        self._initialized = True
        return result

    def list_tools(self) -> list[dict[str, Any]]:
        if not self._initialized:
            self.initialize()
        tools: list[dict[str, Any]] = []
        cursor = None
        for _ in range(20):
            params = {"cursor": cursor} if cursor else {}
            result = self._request("tools/list", params)
            page = result.get("tools", [])
            tools.extend(item for item in page if isinstance(item, dict))
            cursor = result.get("nextCursor")
            if not cursor:
                break
        return tools

    def call_tool(self, tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self._initialized:
            self.initialize()
        return self._request("tools/call", {"name": tool_name, "arguments": arguments or {}})


def probe_mcp_server(server) -> dict[str, Any]:
    client = StreamableHttpMcpClient(server)
    initialize_result = client.initialize()
    tools = client.list_tools()
    return {
        "status": "healthy",
        "transport": server.transport,
        "endpoint_host": client.endpoint_host,
        "protocol_version": initialize_result.get("protocolVersion"),
        "server_info": initialize_result.get("serverInfo") or {},
        "capabilities": initialize_result.get("capabilities") or {},
        "tools": tools,
    }


def call_registered_mcp_tool(
    tool,
    arguments: dict[str, Any] | None = None,
    *,
    user=None,
    action_code: str = "",
    from_agent: bool = False,
) -> dict[str, Any]:
    """Call a registered tool after enforcing its local risk boundary.

    ``from_agent`` is intentionally explicit: an administrator may still use
    the verification endpoint for a disabled Agent tool, while a model-driven
    request must pass the per-tool Agent allow switch before it reaches MCP.
    """
    server = tool.server
    if server.status != "active":
        raise McpClientError("MCP_SERVER_INACTIVE", "MCP 服务尚未启用。")
    if tool.status != "enabled":
        raise McpClientError("MCP_TOOL_DISABLED", "MCP 工具尚未启用。")
    if from_agent and not bool(getattr(tool, "allow_agent", False)):
        raise McpClientError("MCP_AGENT_DENIED", "该 MCP 工具已禁止 Agent 调用。")
    if tool.risk_level != "readonly":
        if not action_code:
            raise McpClientError("MCP_ACTION_REQUIRED", "非只读 MCP 工具必须绑定已授权的流程动作。")
        from .action_services import authorize_process_action

        authorization = authorize_process_action(user, action_code)
        if not authorization.get("allowed"):
            raise McpClientError("MCP_ACTION_DENIED", authorization.get("reason") or "当前用户未获得 MCP 动作授权。")
    return StreamableHttpMcpClient(server).call_tool(tool.tool_code, arguments)
