"""低敏的组织与角色同步治理摘要。

SSO 管理中心只负责展示身份/组织同步是否具备基础配置，不在读取概览时
访问 IAM，也不把用户清单、原始角色响应或同步明细返回到前端。
"""

from datetime import timedelta

from django.db import OperationalError, ProgrammingError
from django.utils import timezone


STATUS_LABELS = {
    "ready": "已具备基础映射",
    "partial": "部分配置",
    "not_configured": "尚未配置",
    "unavailable": "数据表未就绪",
}


def _empty_summary(status="not_configured", *, reason=""):
    return {
        "status": status,
        "status_label": STATUS_LABELS[status],
        "reason": reason,
        "role_mappings": {"total": 0, "active": 0, "auto_sync": 0, "local_roles": 0},
        "dept_mappings": {"total": 0, "active": 0, "auto_sync": 0, "local_depts": 0},
        "sync_24h": {"total": 0, "success": 0, "partial": 0, "failed": 0, "skipped": 0},
        "next_actions": ["配置 IAM 角色或部门映射"] if status == "not_configured" else [],
    }


def build_organization_governance_summary(*, now=None):
    """返回角色/组织映射的统计摘要，失败时安全降级。"""

    now = now or timezone.now()
    try:
        from iam_role_integration.models import IAMDeptMapping, IAMRoleMapping, RoleSyncLog

        role_mappings = IAMRoleMapping.objects.all()
        dept_mappings = IAMDeptMapping.objects.all()
        sync_logs = RoleSyncLog.objects.filter(create_datetime__gte=now - timedelta(hours=24))
        role_summary = {
            "total": role_mappings.count(),
            "active": role_mappings.filter(is_active=True).count(),
            "auto_sync": role_mappings.filter(is_active=True, auto_sync=True).count(),
            "local_roles": role_mappings.filter(is_active=True).values("local_role_id").distinct().count(),
        }
        dept_summary = {
            "total": dept_mappings.count(),
            "active": dept_mappings.filter(is_active=True).count(),
            "auto_sync": dept_mappings.filter(is_active=True, auto_sync=True).count(),
            "local_depts": dept_mappings.filter(is_active=True).values("local_dept_id").distinct().count(),
        }
        sync_summary = {
            "total": sync_logs.count(),
            "success": sync_logs.filter(sync_result="success").count(),
            "partial": sync_logs.filter(sync_result="partial").count(),
            "failed": sync_logs.filter(sync_result="failed").count(),
            "skipped": sync_logs.filter(sync_result="skipped").count(),
        }
    except (OperationalError, ProgrammingError):
        return _empty_summary("unavailable", reason="组织角色同步表尚未完成迁移。")

    has_roles = role_summary["active"] > 0
    has_depts = dept_summary["active"] > 0
    status = "ready" if has_roles and has_depts else "partial" if has_roles or has_depts else "not_configured"
    next_actions = []
    if not has_roles:
        next_actions.append("补充至少一条启用的 IAM 角色映射")
    if not has_depts:
        next_actions.append("补充至少一条启用的 IAM 部门映射")
    if has_roles and role_summary["auto_sync"] == 0:
        next_actions.append("确认角色映射是否需要登录时自动同步")
    if has_depts and dept_summary["auto_sync"] == 0:
        next_actions.append("确认部门映射是否需要登录时自动同步")
    if sync_summary["failed"]:
        next_actions.append("复核近 24 小时失败的角色同步记录")

    return {
        "status": status,
        "status_label": STATUS_LABELS[status],
        "reason": "只统计本地映射和同步日志，不代表 IAM 当前网络可达。",
        "role_mappings": role_summary,
        "dept_mappings": dept_summary,
        "sync_24h": sync_summary,
        "next_actions": next_actions,
    }
