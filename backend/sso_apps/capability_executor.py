"""受控的子系统只读 API 执行器。

能力登记表只保存相对路径；目标根地址、允许主机和可选 Bearer Token 均来自
服务端配置。模型不能提交 URL、请求头或 HTTP 方法，也不能通过该执行器执行
写入动作。
"""

from __future__ import annotations

from datetime import timedelta
import json
import logging
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import requests
from django.conf import settings
from django.utils import timezone

from sso_apps.models import SsoAppCapability, SsoAppCapabilityInvocation
from sso_apps.visibility import visible_sso_capabilities


logger = logging.getLogger(__name__)


class SubsystemApiError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _allowed_hosts() -> tuple[str, ...]:
    configured = getattr(settings, "SUBSYSTEM_API_ALLOWED_HOSTS", ())
    if isinstance(configured, str):
        configured = configured.split(",")
    return tuple(str(item).strip().lower() for item in (configured or ()) if str(item).strip())


def _safe_output(value: Any, *, depth: int = 0) -> Any:
    """限制响应体大小并剔除常见凭证字段，避免助手回显敏感数据。"""
    if depth > 5:
        return "[response depth truncated]"
    sensitive = {"password", "secret", "token", "authorization", "cookie", "api_key", "apikey"}
    if isinstance(value, dict):
        result = {}
        for key, item in list(value.items())[:100]:
            normalized = str(key).strip().lower().replace("-", "_")
            if normalized in sensitive or any(word in normalized for word in ("password", "secret", "token", "authorization", "cookie")):
                result[str(key)] = "[redacted]"
            else:
                result[str(key)] = _safe_output(item, depth=depth + 1)
        if len(value) > 100:
            result["_truncated"] = True
        return result
    if isinstance(value, list):
        result = [_safe_output(item, depth=depth + 1) for item in value[:100]]
        if len(value) > 100:
            result.append("[response collection truncated]")
        return result
    if isinstance(value, str):
        return value[:6000]
    return value


def _validate_payload(schema: Any, payload: dict[str, Any]) -> None:
    """支持完整 JSON Schema 和登记页使用的扁平字段定义。"""
    if not isinstance(schema, dict):
        return
    properties = schema.get("properties") if isinstance(schema.get("properties"), dict) else None
    flat_field_schema = properties is None
    if properties is None:
        properties = {key: value for key, value in schema.items() if isinstance(value, dict)}
    required = schema.get("required") if isinstance(schema.get("required"), list) else []
    for field in required:
        if str(field) not in payload:
            raise SubsystemApiError("SUBSYSTEM_API_INPUT_INVALID", f"缺少必填参数：{field}")
    if flat_field_schema or schema.get("additionalProperties") is False:
        unknown = [str(key) for key in payload if str(key) not in properties]
        if unknown:
            raise SubsystemApiError("SUBSYSTEM_API_INPUT_INVALID", f"包含未登记参数：{'、'.join(unknown)}")
    for key, value in payload.items():
        rule = properties.get(key)
        if not isinstance(rule, dict):
            continue
        expected = str(rule.get("type") or "")
        valid = {
            "string": isinstance(value, str),
            "integer": isinstance(value, int) and not isinstance(value, bool),
            "number": isinstance(value, (int, float)) and not isinstance(value, bool),
            "boolean": isinstance(value, bool),
            "object": isinstance(value, dict),
            "array": isinstance(value, list),
        }.get(expected, True)
        if not valid:
            raise SubsystemApiError("SUBSYSTEM_API_INPUT_INVALID", f"参数 {key} 类型不符合能力定义")
        if isinstance(rule.get("enum"), list) and value not in rule["enum"]:
            raise SubsystemApiError("SUBSYSTEM_API_INPUT_INVALID", f"参数 {key} 不在允许范围内")


def _begin_invocation_audit(capability, arguments: dict[str, Any], user, *, source: str, run_id: str, request_id: str, trace_id: str):
    try:
        return SsoAppCapabilityInvocation.objects.create(
            capability=capability,
            actor=user if getattr(user, "is_authenticated", False) else None,
            creator=user if getattr(user, "is_authenticated", False) else None,
            source=source if source in {item[0] for item in SsoAppCapabilityInvocation.SOURCE_CHOICES} else "agent_runtime",
            run_id=str(run_id or "")[:64],
            request_id=str(request_id or "")[:96],
            trace_id=str(trace_id or "")[:96],
            status="running",
            arguments=_safe_output(arguments or {}),
            started_at=timezone.now(),
        )
    except Exception:
        logger.exception("subsystem API audit start failed for capability=%s", getattr(capability, "code", ""))
        return None


def _finish_invocation_audit(invocation, *, status: str, result: Any = None, error_code: str = "", error_message: str = "") -> None:
    if invocation is None:
        return
    completed_at = timezone.now()
    started_at = invocation.started_at or completed_at
    invocation.status = status
    invocation.result = result if isinstance(result, dict) else {"value": str(result or "")[:512]}
    invocation.error_code = str(error_code or "")[:64]
    invocation.error_message = str(error_message or "")[:512]
    invocation.completed_at = completed_at
    invocation.duration_ms = max(0, int((completed_at - started_at).total_seconds() * 1000))
    try:
        invocation.save(update_fields=("status", "result", "error_code", "error_message", "completed_at", "duration_ms", "update_datetime"))
    except Exception:
        logger.exception("subsystem API audit completion failed for invocation=%s", getattr(invocation, "pk", None))


def _audit_result(result: dict[str, Any]) -> dict[str, Any]:
    data = result.get("data") if isinstance(result, dict) else None
    summary = {
        "status_code": result.get("status_code") if isinstance(result, dict) else None,
        "data_type": type(data).__name__,
    }
    if isinstance(data, dict):
        summary["top_level_keys"] = [str(key)[:80] for key in list(data.keys())[:50]]
        if isinstance(data.get("items"), list):
            summary["items_count"] = len(data["items"])
    elif isinstance(data, list):
        summary["items_count"] = len(data)
    return summary


def stale_subsystem_api_invocations(*, stale_seconds: int | None = None, now=None):
    seconds = stale_seconds if stale_seconds is not None else getattr(settings, "MCP_INVOCATION_STALE_SECONDS", 900)
    try:
        seconds = max(int(seconds), 1)
    except (TypeError, ValueError):
        seconds = 900
    now = now or timezone.now()
    return SsoAppCapabilityInvocation.objects.filter(
        status="running",
        started_at__isnull=False,
        started_at__lt=now - timedelta(seconds=seconds),
    ).order_by("id")


def cleanup_stale_subsystem_api_invocations(*, stale_seconds: int | None = None, now=None) -> int:
    """Close audit rows left running after a worker or process disappears."""
    now = now or timezone.now()
    stale = list(stale_subsystem_api_invocations(stale_seconds=stale_seconds, now=now))
    for invocation in stale:
        invocation.status = "timeout"
        invocation.error_code = "SUBSYSTEM_API_AUDIT_STALE"
        invocation.error_message = "调用进程未回传完成状态，已由回收任务标记为超时。"
        invocation.result = {"_cleanup": "stale_invocation"}
        invocation.completed_at = now
        invocation.duration_ms = max(0, int((now - (invocation.started_at or now)).total_seconds() * 1000))
        invocation.update_datetime = now
    if stale:
        SsoAppCapabilityInvocation.objects.bulk_update(
            stale,
            fields=("status", "error_code", "error_message", "result", "completed_at", "duration_ms", "update_datetime"),
        )
    return len(stale)


def _resolve_capability(user, capability_code: str) -> SsoAppCapability:
    queryset = SsoAppCapability.objects.select_related("app").filter(
        code=str(capability_code or "").strip(),
        operation="read",
        method="GET",
        review_status="approved",
        is_enabled=True,
        app__is_enabled=True,
        app__is_deleted=False,
    )
    queryset = visible_sso_capabilities(queryset, user)
    capability = queryset.first()
    if capability is None:
        raise SubsystemApiError("SUBSYSTEM_API_NOT_AUTHORIZED", "当前用户没有可用的已审核只读 API 能力")
    return capability


def _perform_readonly_capability(
    user,
    capability_code: str,
    payload: dict[str, Any] | None = None,
    *,
    request_id: str = "",
    trace_id: str = "",
) -> dict[str, Any]:
    capability = _resolve_capability(user, capability_code)
    if str(capability.app.api_status or "unknown") == "unavailable":
        raise SubsystemApiError("SUBSYSTEM_API_UNAVAILABLE", "所属系统最近一次 API 检查不可用")
    arguments = payload if isinstance(payload, dict) else {}
    _validate_payload(capability.input_schema, arguments)
    base_url = str(capability.app.api_base_url or "").strip().rstrip("/")
    parsed_base = urlsplit(base_url)
    if parsed_base.scheme not in {"http", "https"} or not parsed_base.hostname:
        raise SubsystemApiError("SUBSYSTEM_API_NOT_CONFIGURED", "所属系统尚未登记有效的业务 API 地址")
    if parsed_base.username or parsed_base.password or parsed_base.query or parsed_base.fragment:
        raise SubsystemApiError("SUBSYSTEM_API_URL_INVALID", "业务 API 地址不能包含账号、查询参数或片段")
    if bool(getattr(settings, "SUBSYSTEM_API_REQUIRE_HTTPS", False)) and parsed_base.scheme != "https":
        raise SubsystemApiError("SUBSYSTEM_API_HTTPS_REQUIRED", "当前环境只允许通过 HTTPS 调用子系统 API")
    allowed_hosts = _allowed_hosts()
    if not allowed_hosts or parsed_base.hostname.lower() not in allowed_hosts:
        raise SubsystemApiError("SUBSYSTEM_API_HOST_DENIED", "子系统 API 主机不在服务端允许范围内")

    capability_path = str(capability.path or "").strip()
    if (
        not capability_path.startswith("/")
        or "\\" in capability_path
        or "?" in capability_path
        or "#" in capability_path
        or any(segment == ".." for segment in capability_path.split("/"))
    ):
        raise SubsystemApiError("SUBSYSTEM_API_URL_INVALID", "能力相对路径不是安全的 API 路径")
    base_path = parsed_base.path.rstrip("/")
    # 兼容两种常见登记方式：api_base_url 可以是域名根地址，也可以已经
    # 包含 /api 前缀；能力路径如果已包含该前缀，不再重复拼接。
    if base_path and (capability_path == base_path or capability_path.startswith(f"{base_path}/")):
        target_path = capability_path
    else:
        target_path = f"{base_path}/{capability_path.lstrip('/')}" if base_path else capability_path
    url = urlunsplit((parsed_base.scheme, parsed_base.netloc, target_path, "", ""))
    parsed_url = urlsplit(url)
    if parsed_url.hostname != parsed_base.hostname or parsed_url.scheme != parsed_base.scheme:
        raise SubsystemApiError("SUBSYSTEM_API_URL_INVALID", "能力相对路径解析后超出登记的 API 根地址")
    headers = {
        "Accept": "application/json",
        "X-DMS-Subsystem": str(capability.app.system_code or capability.app.id),
        "X-DMS-Capability": capability.code,
        "X-DMS-User-ID": str(getattr(user, "id", "")),
    }
    if request_id:
        headers["X-Request-ID"] = str(request_id)[:96]
    if trace_id:
        headers["X-Trace-ID"] = str(trace_id)[:96]
    token_map = getattr(settings, "SUBSYSTEM_API_TOKENS", {})
    token = token_map.get(capability.app.system_code) if isinstance(token_map, dict) else ""
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        configured_timeout = max(float(getattr(settings, "SUBSYSTEM_API_TIMEOUT_SECONDS", 15)), 1)
        response = requests.get(
            url,
            params=arguments,
            headers=headers,
            allow_redirects=False,
            timeout=min(max(float(capability.timeout_seconds), 1), configured_timeout),
        )
    except requests.Timeout as exc:
        raise SubsystemApiError("SUBSYSTEM_API_TIMEOUT", "子系统 API 响应超时") from exc
    except requests.RequestException as exc:
        raise SubsystemApiError("SUBSYSTEM_API_UNAVAILABLE", "子系统 API 暂时不可达") from exc
    if response.status_code in {401, 403}:
        raise SubsystemApiError("SUBSYSTEM_API_UNAUTHORIZED", f"子系统 API 需要授权（HTTP {response.status_code}）")
    if response.status_code >= 400:
        raise SubsystemApiError("SUBSYSTEM_API_FAILED", f"子系统 API 返回 HTTP {response.status_code}")
    try:
        raw = response.json() if response.content else {}
    except (TypeError, ValueError):
        raw = {"text": response.text[:6000]}
    data = _safe_output(raw)
    try:
        json.dumps(data, ensure_ascii=False)
    except (TypeError, ValueError) as exc:
        raise SubsystemApiError("SUBSYSTEM_API_OUTPUT_INVALID", "子系统 API 返回内容无法整理为 JSON") from exc
    return {
        "capability_code": capability.code,
        "system_code": capability.app.system_code,
        "status_code": response.status_code,
        "data": data,
    }


def call_readonly_capability(
    user,
    capability_code: str,
    payload: dict[str, Any] | None = None,
    *,
    run_id: str = "",
    request_id: str = "",
    trace_id: str = "",
    source: str = "agent_runtime",
) -> dict[str, Any]:
    """Execute one approved GET capability and persist its lifecycle audit."""
    capability = _resolve_capability(user, capability_code)
    arguments = payload if isinstance(payload, dict) else {}
    invocation = _begin_invocation_audit(
        capability,
        arguments,
        user,
        source=source,
        run_id=run_id,
        request_id=request_id,
        trace_id=trace_id,
    )
    try:
        result = _perform_readonly_capability(
            user,
            capability_code,
            arguments,
            request_id=request_id,
            trace_id=trace_id,
        )
    except SubsystemApiError as exc:
        status = "timeout" if exc.code == "SUBSYSTEM_API_TIMEOUT" else "failed"
        _finish_invocation_audit(invocation, status=status, error_code=exc.code, error_message=exc.message)
        if invocation is not None:
            exc.invocation_id = str(invocation.invocation_id)
        raise
    except Exception:
        _finish_invocation_audit(
            invocation,
            status="failed",
            error_code="SUBSYSTEM_API_FAILED",
            error_message="子系统 API 调用失败",
        )
        raise
    result["invocation_id"] = str(invocation.invocation_id) if invocation is not None else ""
    _finish_invocation_audit(invocation, status="completed", result=_audit_result(result))
    return result
