"""把应用目录投影为低敏的统一来源能力目录。"""

from django.utils import timezone

from integration_core.adapters import registered_task_adapter_codes
from sso_apps.models import SsoAppLink
from sso_apps.visibility import visible_sso_apps


CAPABILITY_STATUS_LABELS = {
    "ready": "已就绪",
    "testing": "验证中",
    "planned": "规划中",
    "unavailable": "暂不可用",
    "degraded": "需关注",
    "unknown": "待确认",
}


def _capability(code: str, status: str, detail: str = "", adapter: str = "") -> dict:
    return {
        "code": code,
        "status": status,
        "status_label": CAPABILITY_STATUS_LABELS.get(status, CAPABILITY_STATUS_LABELS["unknown"]),
        "detail": detail,
        "adapter": adapter,
    }


def _sso_status(app: SsoAppLink) -> tuple[str, str]:
    if app.access_mode not in {"iam", "internal"}:
        return "unavailable", "当前入口未登记为统一认证模式"
    if app.verification_status == "verified":
        return "ready", "已登记并通过验证"
    if app.verification_status == "testing":
        return "testing", "已登记，仍需完成链路验收"
    return "planned", "已登记入口，尚未完成统一认证验收"


def _health_status(app: SsoAppLink) -> tuple[str, str]:
    if app.health_status == "healthy":
        return "ready", "最近一次健康检查正常"
    if app.health_status == "unhealthy":
        return "degraded", "最近一次健康检查异常"
    return "unknown", "尚未完成健康检查"


def source_profile(app: SsoAppLink) -> dict:
    source_code = str(app.system_code or f"sso-app:{app.id}").strip()
    adapter_codes = registered_task_adapter_codes()
    sso_status, sso_detail = _sso_status(app)
    health_status, health_detail = _health_status(app)
    task_read_status = "ready" if source_code in adapter_codes else "unavailable"
    task_read_detail = "已绑定只读待办适配器" if task_read_status == "ready" else "尚未绑定只读待办适配器"
    runtime_capabilities = app.capabilities.filter(
        review_status="approved", is_enabled=True
    )
    registered_capabilities = app.capabilities.count()
    api_read_count = runtime_capabilities.filter(operation="read").count()
    api_action_count = runtime_capabilities.filter(operation="action").count()
    capabilities = [
        _capability("launch", "ready" if app.is_enabled else "unavailable", "入口已启用" if app.is_enabled else "入口已停用"),
        _capability("sso", sso_status, sso_detail),
        _capability("task_read", task_read_status, task_read_detail, source_code if task_read_status == "ready" else ""),
        _capability("task_write", "unavailable", "需要业务 API、幂等策略和人工确认后单独接入"),
        _capability("health", health_status, health_detail),
        _capability(
            "api_read",
            "ready" if api_read_count else "planned" if registered_capabilities else "unavailable",
            f"已登记 {api_read_count} 项已启用的只读 API" if api_read_count else "尚未启用已审核的只读 API",
            source_code if api_read_count else "",
        ),
        _capability(
            "api_action",
            "ready" if api_action_count else "planned" if registered_capabilities else "unavailable",
            f"已登记 {api_action_count} 项需受控执行的业务 API" if api_action_count else "业务动作仍需登记、审核、确认和幂等治理",
            source_code if api_action_count else "",
        ),
    ]
    return {
        "source_code": source_code,
        "name": app.name,
        "kind": "external_application",
        "enabled": bool(app.is_enabled),
        "owner": {"name": app.owner_name or "", "department": app.owner_department or ""},
        "capabilities": capabilities,
        "sync": {
            "status": "ready" if task_read_status == "ready" else "not_configured",
            "adapter": source_code if task_read_status == "ready" else "",
            "last_synced_at": None,
        },
        "verification": {
            "status": app.verification_status,
            "last_verified_at": app.last_verified_at,
        },
        "health": {
            "status": app.health_status,
            "last_checked_at": app.last_health_checked_at,
        },
        "api_capabilities": {
            "registered": registered_capabilities,
            "runtime_ready": runtime_capabilities.count(),
            "read": api_read_count,
            "actions": api_action_count,
        },
    }


def build_source_registry(user) -> dict:
    return {
        "generated_at": timezone.now(),
        "capability_statuses": CAPABILITY_STATUS_LABELS,
        "sources": [source_profile(app) for app in visible_sso_apps(user)],
    }
