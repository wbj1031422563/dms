"""Minimal Streamable HTTP MCP client used by the DMS capability registry.

The client deliberately does not turn a registered server into unrestricted
execution authority. It only speaks JSON-RPC, keeps credentials out of the
database, and leaves risk/authorization decisions to Agent Runtime and the
bound ProcessAction.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from urllib.parse import parse_qs, urlparse

import requests
from django.core.cache import cache
from django.conf import settings
from django.utils import timezone


MCP_PROTOCOL_VERSION = "2025-06-18"
_TOKEN_KEY_PATTERN = re.compile(r"[^A-Z0-9]+")


class McpClientError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


_SENSITIVE_AUDIT_KEYS = {
    "token", "password", "passwd", "secret", "api_key", "apikey", "authorization",
    "access_token", "refresh_token", "client_secret", "private_key",
}
_AUDIT_VALUE_LIMIT = 2000
_AUDIT_COLLECTION_LIMIT = 100
_AUDIT_JSON_LIMIT = 16 * 1024
_MCP_UPSTREAM_FAILURE_CODES = frozenset({
    "MCP_TIMEOUT",
    "MCP_UNAVAILABLE",
    "MCP_UPSTREAM_RETRYABLE",
    "MCP_HTTP_ERROR",
    "MCP_INVALID_RESPONSE",
    "MCP_RPC_ERROR",
    "MCP_CALL_FAILED",
})
_MCP_RETRYABLE_FAILURE_CODES = frozenset({
    "MCP_TIMEOUT",
    "MCP_UNAVAILABLE",
    "MCP_UPSTREAM_RETRYABLE",
})
logger = logging.getLogger(__name__)


def _is_sensitive_audit_key(key: Any) -> bool:
    normalized_key = str(key).strip().lower().replace("-", "_")
    return (
        normalized_key in _SENSITIVE_AUDIT_KEYS
        or normalized_key.endswith("_token")
        or normalized_key.endswith("_secret")
        or "password" in normalized_key
        or "authorization" in normalized_key
    )


def _redact_for_audit(value: Any, *, depth: int = 0) -> Any:
    """Keep audit records useful without turning them into a credential store."""

    if depth > 5:
        return "[nested value truncated]"
    if isinstance(value, dict):
        output = {}
        for key, item in list(value.items())[:_AUDIT_COLLECTION_LIMIT]:
            output[str(key)] = "[redacted]" if _is_sensitive_audit_key(key) else _redact_for_audit(item, depth=depth + 1)
        if len(value) > _AUDIT_COLLECTION_LIMIT:
            output["_truncated"] = True
        return output
    if isinstance(value, (list, tuple)):
        output = [_redact_for_audit(item, depth=depth + 1) for item in list(value)[:_AUDIT_COLLECTION_LIMIT]]
        if len(value) > _AUDIT_COLLECTION_LIMIT:
            output.append("[collection truncated]")
        return output
    if isinstance(value, str):
        return value if len(value) <= _AUDIT_VALUE_LIMIT else f"{value[:_AUDIT_VALUE_LIMIT]}...[truncated]"
    if isinstance(value, (bool, int, float)) or value is None:
        return value
    return str(value)[:_AUDIT_VALUE_LIMIT]


def _bounded_audit_value(value: Any) -> Any:
    redacted = _redact_for_audit(value)
    try:
        serialized = json.dumps(redacted, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError):
        return {"_unserializable": True}
    if len(serialized) <= _AUDIT_JSON_LIMIT:
        return redacted
    return {"_truncated": True, "preview": serialized[:_AUDIT_JSON_LIMIT]}


def _validate_mcp_arguments(schema: dict[str, Any] | None, value: Any, *, label: str = "arguments") -> Any:
    """Validate the portable JSON-Schema subset used by registered MCP tools."""

    schema = schema if isinstance(schema, dict) else {}
    if not schema:
        return value
    expected_type = schema.get("type")
    if isinstance(expected_type, list):
        expected_types = [str(item) for item in expected_type]
        if not any(_json_type_matches(value, item) for item in expected_types):
            raise McpClientError("MCP_ARGUMENTS_INVALID", f"{label}类型不符合 MCP 工具输入结构。")
    elif expected_type and not _json_type_matches(value, str(expected_type)):
        raise McpClientError("MCP_ARGUMENTS_INVALID", f"{label}类型不符合 MCP 工具输入结构。")
    if "enum" in schema and value not in schema.get("enum", []):
        raise McpClientError("MCP_ARGUMENTS_INVALID", f"{label}不在 MCP 工具允许值范围内。")

    if isinstance(value, dict):
        required = schema.get("required") or []
        missing = [str(key) for key in required if key not in value]
        if missing:
            raise McpClientError("MCP_ARGUMENTS_INVALID", f"MCP 工具缺少必填参数：{'、'.join(missing)}。")
        properties = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        if schema.get("additionalProperties") is False:
            unknown = [str(key) for key in value if key not in properties]
            if unknown:
                raise McpClientError("MCP_ARGUMENTS_INVALID", f"MCP 工具包含未登记参数：{'、'.join(unknown)}。")
        for key, item in value.items():
            child_schema = properties.get(key)
            if isinstance(child_schema, dict):
                _validate_mcp_arguments(child_schema, item, label=f"参数 {key}")

    if isinstance(value, str):
        if isinstance(schema.get("minLength"), int) and len(value) < schema["minLength"]:
            raise McpClientError("MCP_ARGUMENTS_INVALID", f"参数 {label}长度不能少于 {schema['minLength']} 个字符。")
        if isinstance(schema.get("maxLength"), int) and len(value) > schema["maxLength"]:
            raise McpClientError("MCP_ARGUMENTS_INVALID", f"参数 {label}长度不能超过 {schema['maxLength']} 个字符。")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if isinstance(schema.get("minimum"), (int, float)) and value < schema["minimum"]:
            raise McpClientError("MCP_ARGUMENTS_INVALID", f"参数 {label}不能小于 {schema['minimum']}。")
        if isinstance(schema.get("maximum"), (int, float)) and value > schema["maximum"]:
            raise McpClientError("MCP_ARGUMENTS_INVALID", f"参数 {label}不能大于 {schema['maximum']}。")

    if isinstance(value, list):
        if isinstance(schema.get("minItems"), int) and len(value) < schema["minItems"]:
            raise McpClientError("MCP_ARGUMENTS_INVALID", f"参数 {label}至少需要 {schema['minItems']} 项。")
        if isinstance(schema.get("maxItems"), int) and len(value) > schema["maxItems"]:
            raise McpClientError("MCP_ARGUMENTS_INVALID", f"参数 {label}最多允许 {schema['maxItems']} 项。")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(value):
                _validate_mcp_arguments(item_schema, item, label=f"参数 {label}[{index}]")
    return value


def _json_type_matches(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    return True


def _begin_mcp_audit(tool, arguments: dict[str, Any], user, *, source: str, action_code: str, run_id: str, request_id: str, trace_id: str):
    try:
        from .models import McpInvocation

        started_at = timezone.now()
        return McpInvocation.objects.create(
            server=tool.server,
            tool=tool,
            actor=user if getattr(user, "is_authenticated", False) else None,
            source=source if source in {item[0] for item in McpInvocation.SOURCE_CHOICES} else "agent_runtime",
            run_id=str(run_id or "")[:64],
            action_code=str(action_code or "")[:96],
            request_id=str(request_id or "")[:96],
            trace_id=str(trace_id or "")[:96],
            status="running",
            arguments=_bounded_audit_value(arguments or {}),
            started_at=started_at,
        )
    except Exception:
        logger.exception("MCP audit start failed for tool=%s", getattr(tool, "tool_code", ""))
        return None


def _finish_mcp_audit(invocation, *, status: str, result: Any = None, error_code: str = "", error_message: str = "") -> None:
    if invocation is None:
        return
    completed_at = timezone.now()
    started_at = invocation.started_at or completed_at
    duration_ms = max(0, int((completed_at - started_at).total_seconds() * 1000))
    invocation.status = status
    invocation.result = _bounded_audit_value(result if result is not None else {})
    invocation.error_code = str(error_code or "")[:64]
    invocation.error_message = str(error_message or "")[:512]
    invocation.completed_at = completed_at
    invocation.duration_ms = duration_ms
    try:
        invocation.save(update_fields=("status", "result", "error_code", "error_message", "completed_at", "duration_ms", "update_datetime"))
    except Exception:
        logger.exception("MCP audit completion failed for invocation=%s", getattr(invocation, "pk", None))
        return


def stale_mcp_invocations(*, stale_seconds: int | None = None, now=None):
    from .models import McpInvocation

    seconds = stale_seconds if stale_seconds is not None else getattr(settings, "MCP_INVOCATION_STALE_SECONDS", 900)
    try:
        seconds = max(int(seconds), 1)
    except (TypeError, ValueError):
        seconds = 900
    now = now or timezone.now()
    return McpInvocation.objects.filter(
        status="running",
        started_at__isnull=False,
        started_at__lt=now - timedelta(seconds=seconds),
    ).order_by("id")


def cleanup_stale_mcp_invocations(*, stale_seconds: int | None = None, now=None) -> int:
    """Close abandoned audit rows after a worker/process disappears."""

    from .models import McpInvocation

    now = now or timezone.now()
    stale = list(stale_mcp_invocations(stale_seconds=stale_seconds, now=now))
    for invocation in stale:
        invocation.status = "timeout"
        invocation.error_code = "MCP_AUDIT_STALE"
        invocation.error_message = "调用进程未回传完成状态，已由回收任务标记为超时。"
        invocation.result = {"_cleanup": "stale_invocation"}
        invocation.completed_at = now
        invocation.duration_ms = max(0, int((now - (invocation.started_at or now)).total_seconds() * 1000))
        invocation.update_datetime = now
    if stale:
        McpInvocation.objects.bulk_update(
            stale,
            fields=("status", "error_code", "error_message", "result", "completed_at", "duration_ms", "update_datetime"),
        )
    return len(stale)


def _mcp_circuit_cache_key(server) -> str:
    return f"dms:mcp:circuit:{getattr(server, 'pk', '') or getattr(server, 'server_code', '')}"


def mcp_circuit_status(server) -> dict[str, Any]:
    """Return safe circuit state metadata without exposing endpoint credentials."""
    try:
        state = cache.get(_mcp_circuit_cache_key(server))
    except Exception:
        # Circuit protection is best-effort telemetry; a cache outage must not
        # turn a locally authorized MCP call or the governance page into a 500.
        return {"state": "closed", "failures": 0, "retry_after_seconds": 0}
    if not isinstance(state, dict):
        return {"state": "closed", "failures": 0, "retry_after_seconds": 0}
    now_timestamp = timezone.now().timestamp()
    opened_until = float(state.get("opened_until") or 0)
    retry_after = max(0, int(opened_until - now_timestamp))
    return {
        "state": "open" if retry_after > 0 else "closed",
        "failures": max(0, int(state.get("failures") or 0)),
        "retry_after_seconds": retry_after,
    }


def _record_mcp_circuit_failure(server) -> dict[str, Any]:
    current = mcp_circuit_status(server)
    failures = current["failures"] + 1
    try:
        threshold = max(1, int(getattr(settings, "MCP_CIRCUIT_FAILURE_THRESHOLD", 3)))
    except (TypeError, ValueError):
        threshold = 3
    try:
        open_seconds = max(1, int(getattr(settings, "MCP_CIRCUIT_OPEN_SECONDS", 60)))
    except (TypeError, ValueError):
        open_seconds = 60
    opened_until = timezone.now().timestamp() + open_seconds if failures >= threshold else 0
    try:
        cache.set(
            _mcp_circuit_cache_key(server),
            {"failures": failures, "opened_until": opened_until},
            timeout=max(open_seconds, 60),
        )
    except Exception:
        return {"state": "closed", "failures": 0, "retry_after_seconds": 0}
    return mcp_circuit_status(server)


def clear_mcp_circuit(server) -> None:
    """Close a circuit after a successful call or an explicit health probe."""
    try:
        cache.delete(_mcp_circuit_cache_key(server))
    except Exception:
        return


def _mcp_rate_limit_cache_key(server, user) -> str:
    actor_id = getattr(user, "pk", None) or "anonymous"
    return f"dms:mcp:rate:{getattr(server, 'pk', '') or getattr(server, 'server_code', '')}:{actor_id}"


def _consume_mcp_rate_limit(server, user) -> dict[str, Any]:
    """Consume one per-user/server request slot, failing open on cache outages."""
    try:
        limit = int(getattr(settings, "MCP_RATE_LIMIT_PER_MINUTE", 60))
        window = max(1, int(getattr(settings, "MCP_RATE_LIMIT_WINDOW_SECONDS", 60)))
    except (TypeError, ValueError):
        limit, window = 60, 60
    if limit <= 0:
        return {"allowed": True, "retry_after_seconds": 0}
    key = _mcp_rate_limit_cache_key(server, user)
    try:
        created = cache.add(key, 1, timeout=window)
        count = 1 if created else cache.incr(key)
    except Exception:
        # Rate limiting is protective telemetry; a cache outage must not turn
        # a locally authorized call into an availability incident.
        return {"allowed": True, "retry_after_seconds": 0}
    if count <= limit:
        return {"allowed": True, "retry_after_seconds": 0}
    return {"allowed": False, "retry_after_seconds": window}


def _mcp_retry_attempts(tool) -> int:
    if str(getattr(tool, "risk_level", "confirm")) != "readonly" and not bool(
        getattr(settings, "MCP_RETRY_WRITE_ENABLED", False)
    ):
        return 0
    try:
        return min(max(int(getattr(settings, "MCP_RETRY_ATTEMPTS", 1)), 0), 3)
    except (TypeError, ValueError):
        return 1


def _call_mcp_tool_with_retry(server, tool, payload: dict[str, Any], *, request_id: str = "", trace_id: str = "") -> dict[str, Any]:
    attempts = _mcp_retry_attempts(tool)
    try:
        backoff_seconds = max(float(getattr(settings, "MCP_RETRY_BACKOFF_SECONDS", 0.25)), 0)
    except (TypeError, ValueError):
        backoff_seconds = 0.25
    for attempt in range(attempts + 1):
        try:
            return StreamableHttpMcpClient(server, request_id=request_id, trace_id=trace_id).call_tool(tool.tool_code, payload)
        except McpClientError as exc:
            if exc.code not in _MCP_RETRYABLE_FAILURE_CODES or attempt >= attempts:
                raise
            delay = backoff_seconds * (2 ** attempt)
            if delay:
                time.sleep(delay)
    raise McpClientError("MCP_CALL_FAILED", "MCP 工具调用失败，请查看调用审计和服务健康状态。")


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
    if not config.allowed_hosts:
        raise McpClientError("MCP_HOST_NOT_ALLOWED", "MCP 出站连接未配置允许的服务主机。")
    if hostname not in config.allowed_hosts:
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

    def __init__(self, server, *, config: McpClientSettings | None = None, request_id: str = "", trace_id: str = ""):
        self.server = server
        self.config = config or McpClientSettings.from_django()
        self.endpoint_url, self.endpoint_host = _validate_endpoint(server.endpoint_url, self.config)
        if server.transport != "streamable_http":
            raise McpClientError("MCP_TRANSPORT_UNSUPPORTED", "当前客户端只支持 Streamable HTTP MCP。")
        self.session_id = ""
        self._request_id = 0
        self._initialized = False
        self.request_id = str(request_id or "")[:96]
        self.trace_id = str(trace_id or "")[:96]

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
        if self.request_id:
            headers["X-Request-ID"] = self.request_id
        if self.trace_id:
            headers["X-Trace-ID"] = self.trace_id
        server_auth_mode = str(self.server.auth_mode or "none")
        if server_auth_mode in {"token", "api_key"}:
            token = _server_token(self.server.server_code)
            if not token:
                raise McpClientError("MCP_TOKEN_MISSING", "MCP 服务配置为 Token 认证，但服务端没有注入令牌。")
            if server_auth_mode == "api_key":
                headers["X-API-Key"] = token
            else:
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
        except requests.Timeout as exc:
            raise McpClientError("MCP_TIMEOUT", "MCP 服务响应超时，请稍后重试或检查服务健康状态。") from exc
        except requests.RequestException as exc:
            raise McpClientError("MCP_UNAVAILABLE", "无法连接已登记的 MCP 服务。") from exc
        response_session = response.headers.get("Mcp-Session-Id") or response.headers.get("mcp-session-id")
        if response_session:
            self.session_id = response_session
        if response.status_code in {408, 425, 429} or response.status_code >= 500:
            raise McpClientError("MCP_UPSTREAM_RETRYABLE", f"MCP 服务返回可重试的 HTTP {response.status_code}。")
        if response.status_code >= 400:
            raise McpClientError("MCP_HTTP_ERROR", f"MCP 服务返回 HTTP {response.status_code}。")
        if response.status_code == 202 or not response.content:
            return None
        content_type = (response.headers.get("Content-Type") or "").lower()
        try:
            if "text/event-stream" in content_type:
                # requests may infer ISO-8859-1 for an SSE response without an
                # explicit charset. MCP payloads are UTF-8 JSON, so decode the
                # raw bytes explicitly to keep Chinese names and citations intact.
                result = _json_from_sse(response.content.decode("utf-8", errors="replace"))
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
    clear_mcp_circuit(server)
    return {
        "status": "healthy",
        "transport": server.transport,
        "endpoint_host": client.endpoint_host,
        "protocol_version": initialize_result.get("protocolVersion"),
        "server_info": initialize_result.get("serverInfo") or {},
        "capabilities": initialize_result.get("capabilities") or {},
        "tools": tools,
    }


def _mark_server_health(server, status: str) -> None:
    """Persist the last observed upstream health without exposing credentials."""
    if getattr(server, "health_status", None) == status:
        return
    server.health_status = status
    server.last_health_checked_at = timezone.now()
    server.save(update_fields=("health_status", "last_health_checked_at", "update_datetime"))


def call_registered_mcp_tool(
    tool,
    arguments: dict[str, Any] | None = None,
    *,
    user=None,
    action_code: str = "",
    from_agent: bool = False,
    source: str = "",
    run_id: str = "",
    request_id: str = "",
    trace_id: str = "",
) -> dict[str, Any]:
    """Call a registered tool after enforcing its local risk boundary.

    ``from_agent`` is intentionally explicit: an administrator may still use
    the verification endpoint for a disabled Agent tool, while a model-driven
    request must pass the per-tool Agent allow switch before it reaches MCP.
    """
    server = tool.server
    payload = arguments if isinstance(arguments, dict) else {}
    effective_source = source or ("process_action" if action_code else "agent_runtime" if from_agent else "admin_invoke")
    invocation = _begin_mcp_audit(
        tool,
        payload,
        user,
        source=effective_source,
        action_code=action_code,
        run_id=run_id,
        request_id=request_id,
        trace_id=trace_id,
    )
    if invocation is None and bool(getattr(settings, "MCP_AUDIT_FAIL_CLOSED", True)) and effective_source in {"agent_runtime", "process_action"}:
        raise McpClientError("MCP_AUDIT_UNAVAILABLE", "MCP 调用审计暂不可用，已阻止 Agent 或流程调用。")

    try:
        if server.status != "active":
            raise McpClientError("MCP_SERVER_INACTIVE", "MCP 服务尚未启用。")
        circuit = mcp_circuit_status(server)
        if circuit["state"] == "open":
            raise McpClientError(
                "MCP_CIRCUIT_OPEN",
                f"MCP 服务连续异常，已暂时熔断，请在 {circuit['retry_after_seconds']} 秒后重试或先执行健康探测。",
            )
        if (from_agent or action_code) and server.health_status != "healthy":
            can_auto_probe = (
                from_agent
                and getattr(tool, "risk_level", "confirm") == "readonly"
                and server.health_status == "unknown"
                and bool(getattr(settings, "MCP_AUTO_PROBE_UNKNOWN", True))
            )
            if can_auto_probe:
                try:
                    probe_mcp_server(server)
                    _mark_server_health(server, "healthy")
                except McpClientError:
                    _mark_server_health(server, "unhealthy")
            if server.health_status != "healthy":
                raise McpClientError("MCP_SERVER_UNHEALTHY", "MCP 服务尚未通过最近一次健康检查，暂不允许 Agent 或流程调用。")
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
        _validate_mcp_arguments(getattr(tool, "input_schema", {}), payload)
        rate_limit = _consume_mcp_rate_limit(server, user)
        if not rate_limit["allowed"]:
            raise McpClientError(
                "MCP_RATE_LIMITED",
                f"MCP 服务请求过于频繁，请在 {rate_limit['retry_after_seconds']} 秒后重试。",
            )
        result = _call_mcp_tool_with_retry(server, tool, payload, request_id=request_id, trace_id=trace_id)
        clear_mcp_circuit(server)
        _mark_server_health(server, "healthy")
    except McpClientError as exc:
        if exc.code in _MCP_UPSTREAM_FAILURE_CODES:
            circuit = _record_mcp_circuit_failure(server)
            if circuit["state"] == "open":
                _mark_server_health(server, "unhealthy")
        denied_codes = {"MCP_AGENT_DENIED", "MCP_ACTION_REQUIRED", "MCP_ACTION_DENIED", "MCP_SERVER_INACTIVE", "MCP_SERVER_UNHEALTHY", "MCP_TOOL_DISABLED", "MCP_ARGUMENTS_INVALID", "MCP_CIRCUIT_OPEN", "MCP_RATE_LIMITED"}
        audit_status = "denied" if exc.code in denied_codes else "timeout" if exc.code == "MCP_TIMEOUT" else "failed"
        _finish_mcp_audit(invocation, status=audit_status, error_code=exc.code, error_message=exc.message)
        raise
    except Exception as exc:
        _finish_mcp_audit(invocation, status="failed", error_code="MCP_CALL_FAILED", error_message=str(exc))
        raise McpClientError("MCP_CALL_FAILED", "MCP 工具调用失败，请查看调用审计和服务健康状态。") from exc

    _finish_mcp_audit(invocation, status="completed", result=result)
    return result
