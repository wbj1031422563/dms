"""面向 Agent/MCP 的已审核 API 能力目录。

这里是“能力投影”，不是执行器：目录只返回已经审核并启用的能力元数据，
不携带 API 根地址、凭证或目标系统响应。后续统一执行器应继续在服务端根据
app_id/system_code 解析目标，并经过权限、确认、幂等和审计策略。
"""

from sso_apps.models import SsoAppCapability


def build_capability_catalog(*, queryset=None):
    if queryset is None:
        queryset = SsoAppCapability.objects.all()
    queryset = queryset.select_related("app").filter(
        is_enabled=True,
        review_status="approved",
        app__is_deleted=False,
        app__is_enabled=True,
    ).order_by("app__sort", "sort", "id")
    return [
        {
            "id": capability.id,
            "app_id": capability.app_id,
            "app_name": capability.app.name,
            "system_code": capability.app.system_code,
            "code": capability.code,
            "name": capability.name,
            "description": capability.description,
            "method": capability.method,
            "path": capability.path,
            "operation": capability.operation,
            "risk_level": capability.risk_level,
            "access_scope": capability.access_scope,
            "access_scope_label": capability.get_access_scope_display(),
            "requires_confirmation": capability.requires_confirmation,
            "permission_code": capability.permission_code,
            "timeout_seconds": capability.timeout_seconds,
            "idempotency_required": capability.idempotency_required,
            "audit_required": capability.audit_required,
            "input_schema": capability.input_schema or {},
            "output_schema": capability.output_schema or {},
            "version": capability.version,
        }
        for capability in queryset
    ]


def build_capability_catalog_summary(*, queryset=None):
    if queryset is None:
        queryset = SsoAppCapability.objects.all()
    enabled = queryset.filter(
        is_enabled=True,
        review_status="approved",
        app__is_deleted=False,
        app__is_enabled=True,
    )
    return {
        "registered": queryset.count(),
        "pending_review": queryset.filter(review_status="pending").count(),
        "approved": queryset.filter(review_status="approved").count(),
        "runtime_ready": enabled.count(),
        "read": enabled.filter(operation="read").count(),
        "actions": enabled.filter(operation="action").count(),
        "confirmation_required": enabled.filter(requires_confirmation=True).count(),
    }
