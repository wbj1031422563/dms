"""Universal ProcessAction executor.

ProcessAction is the stable contract between the planner and business
systems. This module deliberately keeps the model out of the execution path:
the model may suggest an action and arguments, while this executor resolves a
published action, checks the user's grant, validates the schema, applies the
confirmation policy, dispatches to a registered adapter and persists the
result for idempotency/audit.
"""

from __future__ import annotations

import json
import uuid
from typing import Any, Callable
from urllib.parse import parse_qs, urljoin, urlparse

import requests
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from agent_registry.action_services import authorize_process_action, get_process_action
from agent_registry.mcp_client import McpClientError, call_registered_mcp_tool

from .models import AgentActionExecution, AgentActionExecutionStatus, AgentRun
from .services import RunTransitionError, append_event


class ActionExecutionError(RuntimeError):
    def __init__(self, code: str, message: str, *, action: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.action = action or {}


def get_execution_mode() -> str:
    mode = str(getattr(settings, "AGENT_EXECUTION_MODE", "strict") or "strict").strip().lower()
    return mode if mode in {"strict", "assisted", "experimental", "autonomous"} else "strict"


def is_experimental_execution() -> bool:
    return get_execution_mode() in {"experimental", "autonomous"}


def is_assisted_execution() -> bool:
    """Whether the runtime may continue low-risk, already-authorized actions."""
    return get_execution_mode() in {"assisted", "experimental", "autonomous"}


def action_policy_allows_auto_execute(authorization: dict[str, Any] | None) -> bool:
    """Apply an action-level veto or mode allow-list before auto-execution.

    The environment mode is a ceiling, not a grant.  A published action can
    explicitly keep confirmation required with ``authorization_policy``:

    ``{"allow_auto_execute": false}``
    ``{"allowed_execution_modes": ["assisted"]}``

    Existing actions without these optional keys retain the legacy mode-based
    behavior, while new high-impact actions can opt out without changing the
    whole deployment.
    """
    policy = authorization.get("authorization_policy") if isinstance(authorization, dict) else {}
    if not isinstance(policy, dict):
        return True
    if policy.get("requires_explicit_confirmation") is True or policy.get("allow_auto_execute") is False:
        return False
    allowed_modes = policy.get("allowed_execution_modes")
    if isinstance(allowed_modes, (list, tuple, set)) and allowed_modes:
        return get_execution_mode() in {str(item).strip().lower() for item in allowed_modes if str(item).strip()}
    return True


def can_auto_execute_authorized_action(authorization: dict[str, Any] | None) -> bool:
    """Decide whether the planner may skip an extra confirmation.

    This is not an authorization grant. The executor still re-checks the
    action grant, input schema, idempotency key and registered adapter.
    """
    authorization = authorization if isinstance(authorization, dict) else {}
    if not authorization.get("allowed"):
        return False
    if not action_policy_allows_auto_execute(authorization):
        return False
    if authorization.get("risk_level") == "readonly":
        return True
    if is_experimental_execution():
        return True
    return (
        get_execution_mode() == "assisted"
        and authorization.get("risk_level") == "confirm"
        and authorization.get("action_kind") in {"query", "start", "draft"}
    )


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


def validate_action_payload(schema: dict[str, Any] | None, payload: Any, *, label: str = "输入参数") -> Any:
    """Validate the safe JSON-Schema subset used by registered actions.

    We keep this dependency-free because the DMS backend is deployed in
    several environments. The supported subset covers object properties,
    required fields, primitive types, enum and array items. Unknown schema
    keywords are ignored rather than treated as execution authority.
    """

    schema = schema if isinstance(schema, dict) else {}
    if not schema:
        return payload
    expected_type = schema.get("type")
    if expected_type and not _json_type_matches(payload, str(expected_type)):
        raise ActionExecutionError("ACTION_INPUT_INVALID", f"{label}类型不符合动作输入结构。")
    if "enum" in schema and payload not in schema.get("enum", []):
        raise ActionExecutionError("ACTION_INPUT_INVALID", f"{label}不在允许值范围内。")
    if isinstance(payload, dict):
        required = schema.get("required") or []
        missing = [str(key) for key in required if key not in payload]
        if missing:
            raise ActionExecutionError("ACTION_INPUT_INVALID", f"缺少必填参数：{'、'.join(missing)}。")
        properties = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        for key, value in payload.items():
            child_schema = properties.get(key)
            if isinstance(child_schema, dict):
                validate_action_payload(child_schema, value, label=f"参数 {key}")
        if schema.get("additionalProperties") is False:
            unknown = [str(key) for key in payload if key not in properties]
            if unknown:
                raise ActionExecutionError("ACTION_INPUT_INVALID", f"包含未登记参数：{'、'.join(unknown)}。")
    if isinstance(payload, list) and isinstance(schema.get("items"), dict):
        for index, value in enumerate(payload):
            validate_action_payload(schema["items"], value, label=f"参数项 {index + 1}")
    return payload


def _action_descriptor(action, authorization: dict[str, Any]) -> dict[str, Any]:
    return {
        "action_code": action.action_code,
        "name": action.name,
        "scene": action.scene,
        "system_code": action.system_code,
        "flow_code": action.flow_code,
        "action_kind": action.action_kind,
        "risk_level": action.risk_level,
        "executor_type": action.executor_type,
        "executor_ref": action.executor_ref,
        "route_code": action.route_code,
        "route_version": action.route_version,
        "confirmation_policy": action.confirmation_policy or {},
        "idempotent": bool(action.idempotent),
        "description": action.description or "",
        "authorization": {
            "allowed": bool(authorization.get("allowed")),
            "reason": authorization.get("reason", ""),
        },
    }


def _bounded_redacted_value(value: Any, *, depth: int = 0) -> Any:
    """Keep action audit/assistant payloads bounded and redact common secrets."""
    if depth > 5:
        return "[value depth truncated]"
    sensitive = {"password", "secret", "token", "authorization", "cookie", "api_key", "apikey"}
    if isinstance(value, dict):
        result = {}
        for key, item in list(value.items())[:100]:
            normalized = str(key).strip().lower().replace("-", "_")
            if normalized in sensitive or any(word in normalized for word in ("password", "secret", "token", "authorization", "cookie")):
                result[str(key)] = "[redacted]"
            else:
                result[str(key)] = _bounded_redacted_value(item, depth=depth + 1)
        if len(value) > 100:
            result["_truncated"] = True
        return result
    if isinstance(value, list):
        result = [_bounded_redacted_value(item, depth=depth + 1) for item in value[:100]]
        if len(value) > 100:
            result.append("[collection truncated]")
        return result
    if isinstance(value, str):
        return value[:6000]
    return value


def _safe_output(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        output = _bounded_redacted_value(value)
    elif isinstance(value, list):
        output = {"items": _bounded_redacted_value(value)}
    else:
        output = {"value": _bounded_redacted_value(value)}
    try:
        json.dumps(output, ensure_ascii=False)
    except (TypeError, ValueError) as exc:
        raise ActionExecutionError("ACTION_OUTPUT_INVALID", "动作返回结果不是可记录的 JSON 数据。") from exc
    return output


def _configured_handlers(setting_name: str) -> dict[str, Callable[..., Any]]:
    configured = getattr(settings, setting_name, {})
    return configured if isinstance(configured, dict) else {}


def _domain_service(action, payload: dict[str, Any], user) -> Any:
    handler = _configured_handlers("AGENT_ACTION_DOMAIN_HANDLERS").get(action.executor_ref)
    if callable(handler):
        return handler(payload, user)

    if action.executor_ref == "agent_runtime.assistant.flow_start":
        return {
            "status": "collecting_form",
            "action_code": action.action_code,
            "message": "已进入受控流程填报阶段，尚未创建草稿或提交业务数据。",
        }
    if action.executor_ref == "agent_runtime.assistant.draft_save":
        from .assistant import _save_draft

        preview = payload.get("draft_preview") if isinstance(payload, dict) else None
        if not isinstance(preview, dict):
            raise ActionExecutionError("ACTION_INPUT_INVALID", "创建草稿需要提供 draft_preview。")
        return _save_draft(user, preview)
    if action.executor_ref == "business_flow.modules.office_supplies.services.submit_requisition_for_agent":
        from business_flow.modules.office_supplies.services import submit_requisition_for_agent

        requisition_id = payload.get("requisition_id") if isinstance(payload, dict) else None
        if not isinstance(requisition_id, int) or isinstance(requisition_id, bool):
            raise ActionExecutionError("ACTION_INPUT_INVALID", "提交耗材申请需要提供整数 requisition_id。")
        return submit_requisition_for_agent(requisition_id, user)
    raise ActionExecutionError("ACTION_ADAPTER_NOT_REGISTERED", "当前领域服务动作尚未登记执行适配器。")


def _rest_route_config(action) -> tuple[dict[str, Any], str, str, float]:
    route = _configured_handlers("AGENT_ACTION_REST_ROUTES").get(action.executor_ref)
    if not isinstance(route, dict):
        raise ActionExecutionError("ACTION_ROUTE_NOT_CONFIGURED", "当前 REST 动作没有配置受控路由。")
    route_url = str(route.get("url") or "").strip()
    if not route_url:
        raise ActionExecutionError("ACTION_ROUTE_NOT_CONFIGURED", "当前 REST 动作没有配置目标地址。")
    if route_url.startswith("/"):
        base_url = str(getattr(settings, "AGENT_ACTION_REST_BASE_URL", "") or "").rstrip("/")
        route_url = urljoin(f"{base_url}/", route_url.lstrip("/")) if base_url else ""
    parsed = urlparse(route_url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ActionExecutionError("ACTION_ROUTE_INVALID", "REST 动作地址必须是 HTTP/HTTPS 地址。")
    if parsed.username or parsed.password:
        raise ActionExecutionError("ACTION_ROUTE_INVALID", "REST 动作地址不能内嵌用户名或密码。")
    query_keys = {key.lower() for key in parse_qs(parsed.query).keys()}
    if query_keys.intersection({"token", "access_token", "api_key", "apikey", "secret"}):
        raise ActionExecutionError("ACTION_ROUTE_SECRET", "REST 动作凭据不能通过 URL 查询参数传递。")
    allowed_hosts = getattr(settings, "AGENT_ACTION_REST_ALLOWED_HOSTS", ())
    if isinstance(allowed_hosts, str):
        allowed_hosts = tuple(item.strip().lower() for item in allowed_hosts.split(",") if item.strip())
    allowed_hosts = tuple(str(item).lower() for item in (allowed_hosts or ()))
    if not allowed_hosts:
        raise ActionExecutionError("ACTION_ROUTE_HOST_DENIED", "REST 动作出站连接未配置允许的服务主机。")
    if parsed.hostname.lower() not in allowed_hosts:
        raise ActionExecutionError("ACTION_ROUTE_HOST_DENIED", "REST 动作目标主机不在允许范围内。")
    method = str(route.get("method") or "POST").upper()
    if method not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
        raise ActionExecutionError("ACTION_ROUTE_INVALID", "REST 动作只允许 GET、POST、PUT、PATCH 或 DELETE。")
    try:
        configured_timeout = max(float(getattr(settings, "AGENT_ACTION_REST_TIMEOUT_SECONDS", 20)), 1)
        route_timeout = max(float(route.get("timeout_seconds") or configured_timeout), 1)
    except (TypeError, ValueError) as exc:
        raise ActionExecutionError("ACTION_ROUTE_INVALID", "REST 动作超时配置不是有效数字。") from exc
    return route, route_url, method, min(route_timeout, configured_timeout)


def _validate_action_adapter(action) -> None:
    """Validate adapter registration without invoking a remote or business target."""
    if action.executor_type == "domain_service":
        builtins = {
            "agent_runtime.assistant.flow_start",
            "agent_runtime.assistant.draft_save",
            "business_flow.modules.office_supplies.services.submit_requisition_for_agent",
        }
        if action.executor_ref not in builtins and not callable(_configured_handlers("AGENT_ACTION_DOMAIN_HANDLERS").get(action.executor_ref)):
            raise ActionExecutionError("ACTION_ADAPTER_NOT_REGISTERED", "当前领域服务动作尚未登记执行适配器。")
        return
    if action.executor_type == "rest_api":
        _rest_route_config(action)
        return
    if action.executor_type == "mcp_tool":
        if not action.mcp_tool_id or not action.mcp_tool:
            raise ActionExecutionError("ACTION_MCP_NOT_BOUND", "当前动作没有绑定 MCP 工具。")
        if action.mcp_tool.status != "enabled":
            raise ActionExecutionError("ACTION_MCP_DISABLED", "绑定的 MCP 工具尚未启用。")
        server = getattr(action.mcp_tool, "server", None)
        if server is None or server.status != "active":
            raise ActionExecutionError("ACTION_MCP_SERVER_INACTIVE", "绑定的 MCP 服务尚未启用。")
        return
    if action.executor_type == "agent_route":
        handler = _configured_handlers("AGENT_ACTION_ROUTE_HANDLERS").get(action.executor_ref or action.route_code)
        if not callable(handler):
            raise ActionExecutionError("ACTION_ROUTE_NOT_REGISTERED", "当前 Agent 路由尚未登记执行适配器。")
        return
    raise ActionExecutionError("ACTION_EXECUTOR_UNSUPPORTED", "当前动作执行方式暂不支持。")


def _rest_route(action, payload: dict[str, Any], user, execution_id: str) -> Any:
    route, route_url, method, timeout = _rest_route_config(action)
    headers = {"Content-Type": "application/json", "X-DMS-Agent-User-ID": str(user.id), "X-DMS-Action-Code": action.action_code, "X-DMS-Execution-ID": execution_id}
    configured_headers = route.get("headers")
    if isinstance(configured_headers, dict):
        headers.update({str(key): str(value) for key, value in configured_headers.items()})
    try:
        response = requests.request(
            method,
            route_url,
            params=payload if method == "GET" else None,
            json=payload if method != "GET" else None,
            headers=headers,
            allow_redirects=False,
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise ActionExecutionError("ACTION_ROUTE_UNAVAILABLE", "REST 动作目标暂时不可用。") from exc
    if response.status_code >= 400:
        raise ActionExecutionError("ACTION_ROUTE_FAILED", f"REST 动作返回 HTTP {response.status_code}。")
    if not response.content:
        return {"status_code": response.status_code}
    try:
        return response.json()
    except ValueError:
        return {"status_code": response.status_code, "text": response.text[:4000]}


def _dispatch(action, payload: dict[str, Any], user, execution_id: str, run: AgentRun | None = None, trace_id: str = "") -> Any:
    if action.executor_type == "domain_service":
        return _domain_service(action, payload, user)
    if action.executor_type == "rest_api":
        return _rest_route(action, payload, user, execution_id)
    if action.executor_type == "mcp_tool":
        if not action.mcp_tool_id or not action.mcp_tool:
            raise ActionExecutionError("ACTION_MCP_NOT_BOUND", "当前动作没有绑定 MCP 工具。")
        try:
            return call_registered_mcp_tool(
                action.mcp_tool,
                payload,
                user=user,
                action_code=action.action_code,
                run_id=str(run.run_id) if run is not None else "",
                request_id=execution_id,
                trace_id=str(trace_id or (run.trace_id if run is not None else execution_id)),
            )
        except McpClientError as exc:
            raise ActionExecutionError(exc.code, exc.message) from exc
    if action.executor_type == "agent_route":
        handler = _configured_handlers("AGENT_ACTION_ROUTE_HANDLERS").get(action.executor_ref or action.route_code)
        if callable(handler):
            return handler(payload, user)
        raise ActionExecutionError("ACTION_ROUTE_NOT_REGISTERED", "当前 Agent 路由尚未登记执行适配器。")
    raise ActionExecutionError("ACTION_EXECUTOR_UNSUPPORTED", "当前动作执行方式暂不支持。")


def _emit_action_event(run: AgentRun | None, event_type: str, payload: dict[str, Any]) -> None:
    if run is None:
        return
    try:
        append_event(run, event_type, payload)
    except RunTransitionError:
        # A cancelled/finished stream must not prevent the persisted action
        # record from being completed.
        return


def serialize_action_execution(execution: AgentActionExecution, *, reused: bool = False) -> dict[str, Any]:
    return {
        "execution_id": str(execution.execution_id),
        "action_code": execution.action_code,
        "owner": {
            "id": execution.owner_id,
            "name": getattr(execution.owner, "name", "") or getattr(execution.owner, "username", ""),
        } if getattr(execution, "owner_id", None) else None,
        "executor_type": execution.executor_type,
        "risk_level": execution.risk_level,
        "status": execution.status,
        "idempotency_key": execution.idempotency_key,
        "input": execution.input_payload or {},
        "output": execution.output_payload or {},
        "error_code": execution.error_code,
        "error_message": execution.error_message,
        "dry_run": bool(execution.dry_run),
        "trace_id": execution.trace_id,
        "run_id": str(execution.run.run_id) if getattr(execution, "run_id", None) and execution.run else "",
        "reused": reused,
        "started_at": execution.started_at.isoformat() if execution.started_at else None,
        "completed_at": execution.completed_at.isoformat() if execution.completed_at else None,
    }


def execute_process_action(
    user,
    action_code: str,
    input_payload: dict[str, Any] | None = None,
    *,
    confirmation_phrase: str = "",
    confirmed: bool = False,
    idempotency_key: str = "",
    run: AgentRun | None = None,
    dry_run: bool = False,
    trace_id: str = "",
) -> dict[str, Any]:
    """Execute one authorized ProcessAction through its registered adapter."""

    action = get_process_action(str(action_code or "").strip())
    if action is None:
        raise ActionExecutionError("ACTION_NOT_FOUND", "动作未登记、未发布、已停用或未允许 Agent 调用。")
    authorization = authorize_process_action(user, action.action_code)
    descriptor = _action_descriptor(action, authorization)
    if not authorization.get("allowed"):
        raise ActionExecutionError("ACTION_NOT_AUTHORIZED", authorization.get("reason") or "当前用户未获得动作授权。", action=descriptor)
    payload = input_payload if isinstance(input_payload, dict) else {}
    safe_payload = _safe_output(payload)
    validate_action_payload(action.input_schema or {}, payload)
    if dry_run:
        _validate_action_adapter(action)
        return {
            "status": "preview",
            "action": descriptor,
            "input": safe_payload,
            "requires_confirmation": action.risk_level != "readonly",
            "confirmation_policy": action.confirmation_policy or {},
            "dry_run": True,
        }

    policy = action.confirmation_policy or {}
    expected_phrase = str(policy.get("phrase") or "").strip()
    supplied_phrase = str(confirmation_phrase or "").strip()
    phrase_confirmed = bool(expected_phrase and supplied_phrase == expected_phrase)
    autonomous_allowed = is_experimental_execution() and action_policy_allows_auto_execute(authorization)
    if action.risk_level != "readonly" and not (phrase_confirmed or confirmed or autonomous_allowed):
        message = f"请明确输入“{expected_phrase}”后再执行此动作。" if expected_phrase else "该动作需要明确确认后才能执行。"
        raise ActionExecutionError("ACTION_CONFIRMATION_REQUIRED", message, action=descriptor)

    raw_key = str(idempotency_key or "").strip()
    if action.risk_level == "write" and not raw_key and run is None:
        raise ActionExecutionError("ACTION_IDEMPOTENCY_REQUIRED", "业务写入动作必须提供幂等键。", action=descriptor)
    key = raw_key[:128]
    if not key:
        key = f"run:{run.run_id}" if run is not None else f"request:{uuid.uuid4()}"
    effective_trace_id = str(trace_id or (run.trace_id if run is not None else uuid.uuid4().hex))[:96]
    existing = (
        AgentActionExecution.objects.filter(owner=user, action_code=action.action_code, idempotency_key=key)
        .order_by("-id")
        .first()
    )
    if existing is not None:
        return {"status": existing.status, "action": descriptor, "execution": serialize_action_execution(existing, reused=True)}

    now = timezone.now()
    with transaction.atomic():
        execution = AgentActionExecution.objects.create(
            owner=user,
            creator=user,
            run=run,
            action_code=action.action_code,
            executor_type=action.executor_type,
            risk_level=action.risk_level,
            status=AgentActionExecutionStatus.RUNNING,
            idempotency_key=key,
            input_payload=safe_payload,
            started_at=now,
            trace_id=effective_trace_id,
        )
    _emit_action_event(run, "action.execution.started", {"execution_id": str(execution.execution_id), "action_code": action.action_code, "executor_type": action.executor_type})
    try:
        result = _safe_output(_dispatch(action, payload, user, str(execution.execution_id), run, effective_trace_id))
        validate_action_payload(action.output_schema or {}, result, label="动作输出")
    except ActionExecutionError as exc:
        execution.status = AgentActionExecutionStatus.FAILED
        execution.error_code = exc.code
        execution.error_message = exc.message[:512]
        execution.completed_at = timezone.now()
        execution.save(update_fields=["status", "error_code", "error_message", "completed_at", "update_datetime"])
        _emit_action_event(run, "action.execution.failed", {"execution_id": str(execution.execution_id), "action_code": action.action_code, "error_code": exc.code})
        raise
    except Exception as exc:
        execution.status = AgentActionExecutionStatus.FAILED
        execution.error_code = "ACTION_EXECUTION_FAILED"
        execution.error_message = str(exc)[:512]
        execution.completed_at = timezone.now()
        execution.save(update_fields=["status", "error_code", "error_message", "completed_at", "update_datetime"])
        _emit_action_event(run, "action.execution.failed", {"execution_id": str(execution.execution_id), "action_code": action.action_code, "error_code": "ACTION_EXECUTION_FAILED"})
        raise ActionExecutionError("ACTION_EXECUTION_FAILED", "动作执行失败，未进行自动重试。") from exc

    execution.status = AgentActionExecutionStatus.COMPLETED
    execution.output_payload = result
    execution.completed_at = timezone.now()
    execution.save(update_fields=["status", "output_payload", "completed_at", "update_datetime"])
    _emit_action_event(run, "action.execution.completed", {"execution_id": str(execution.execution_id), "action_code": action.action_code, "output": result})
    return {"status": "completed", "action": descriptor, "execution": serialize_action_execution(execution)}
