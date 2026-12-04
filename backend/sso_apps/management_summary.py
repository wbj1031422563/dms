"""SSO 管理中心的低敏汇总数据。"""

from datetime import timedelta

from django.utils import timezone

from dvadmin.system.models import AuthAuditLog
from sso_apps.models import SsoAppLink
from sso_apps.organization_governance import build_organization_governance_summary


def _choice_counts(queryset, field, choices):
    return [
        {
            "code": code,
            "label": label,
            "count": queryset.filter(**{field: code}).count(),
        }
        for code, label in choices
    ]


def build_sso_management_summary(*, now=None):
    """构造管理中心概览，不返回 URL 密钥、审计 detail 或 IP。"""

    now = now or timezone.now()
    apps = SsoAppLink.objects.all()
    audit_since = now - timedelta(hours=24)
    audits = AuthAuditLog.objects.filter(create_datetime__gte=audit_since)
    provider_labels = dict(AuthAuditLog.PROVIDER_CHOICES)
    action_labels = dict(AuthAuditLog.ACTION_CHOICES)
    result_labels = dict(AuthAuditLog.RESULT_CHOICES)

    verification_pending = apps.filter(verification_status__in=("unverified", "testing")).count()
    health_unhealthy = apps.filter(health_status="unhealthy").count()
    expired = apps.filter(verification_status="expired").count()
    no_owner = apps.filter(owner_name="").count()
    building = apps.filter(release_state="building").count()

    recent_audits = []
    for audit in audits.order_by("-create_datetime", "-id")[:12]:
        recent_audits.append({
            "id": audit.id,
            "provider": audit.provider,
            "provider_label": provider_labels.get(audit.provider, audit.provider),
            "action": audit.action,
            "action_label": action_labels.get(audit.action, audit.action),
            "result": audit.result,
            "result_label": result_labels.get(audit.result, audit.result),
            "error_code": audit.error_code,
            "username": audit.username,
            "source_system": audit.source_system,
            "target_system": audit.target_system,
            "created_at": audit.create_datetime.isoformat() if audit.create_datetime else "",
        })

    return {
        "generated_at": now.isoformat(),
        "overview": {
            "total": apps.count(),
            "enabled": apps.filter(is_enabled=True).count(),
            "ready_for_sso": apps.filter(
                is_enabled=True,
                release_state="sso",
                verification_status="verified",
            ).count(),
            "building": building,
            "health_unhealthy": health_unhealthy,
        },
        "channels": _choice_counts(apps, "access_mode", SsoAppLink.ACCESS_MODE_CHOICES),
        "verification": _choice_counts(
            apps, "verification_status", SsoAppLink.VERIFICATION_STATUS_CHOICES
        ),
        "health": _choice_counts(apps, "health_status", SsoAppLink.HEALTH_STATUS_CHOICES),
        "attention": [
            {"code": "verification_pending", "label": "待完成真实验证", "count": verification_pending, "level": "warning"},
            {"code": "health_unhealthy", "label": "健康检查异常", "count": health_unhealthy, "level": "danger"},
            {"code": "expired", "label": "验证已失效", "count": expired, "level": "danger"},
            {"code": "no_owner", "label": "未登记负责人", "count": no_owner, "level": "warning"},
            {"code": "building", "label": "建设中入口", "count": building, "level": "info"},
        ],
        "audit_24h": {
            "total": audits.count(),
            "success": audits.filter(result="success").count(),
            "failure": audits.filter(result="failure").count(),
            "providers": [
                {"code": code, "label": label, "count": audits.filter(provider=code).count()}
                for code, label in AuthAuditLog.PROVIDER_CHOICES
            ],
        },
        "recent_audits": recent_audits,
        "organization_governance": build_organization_governance_summary(now=now),
    }
