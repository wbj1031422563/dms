"""SSO 管理中心的低敏运行状态检查。"""

import uuid
import re

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


INTERNAL_TARGET_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,63}$")


def _cache_check():
    backend = str(settings.CACHES.get("default", {}).get("BACKEND") or "").rsplit(".", 1)[-1]
    key = f"dms:sso-runtime-check:{uuid.uuid4().hex}"
    try:
        cache.set(key, "ok", timeout=10)
        healthy = cache.get(key) == "ok"
        cache.delete(key)
        return {"label": "缓存", "status": "ok" if healthy else "error", "backend": backend}
    except Exception:
        return {"label": "缓存", "status": "error", "backend": backend}


def _database_check():
    try:
        connection.ensure_connection()
        return {"label": "数据库", "status": "ok", "vendor": connection.vendor}
    except Exception:
        return {"label": "数据库", "status": "error"}


def _migration_check():
    try:
        executor = MigrationExecutor(connection)
        plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
        pending = [f"{migration.app_label}.{migration.name}" for migration, _ in plan]
        return {
            "label": "迁移",
            "status": "ok" if not pending else "pending",
            "pending_count": len(pending),
            "pending": pending,
        }
    except Exception:
        return {"label": "迁移", "status": "error", "pending_count": 0, "pending": []}


def _portal_check():
    try:
        from portal.models import PortalPage, PortalWidgetInstance, PortalWidgetType

        has_home = PortalPage.objects.filter(code="home", status=1).exists()
        return {
            "label": "门户",
            "status": "ok" if has_home else "missing_seed",
            "home": has_home,
            "pages": PortalPage.objects.count(),
            "widget_types": PortalWidgetType.objects.count(),
            "widget_instances": PortalWidgetInstance.objects.count(),
        }
    except Exception:
        return {"label": "门户", "status": "error", "home": False}


def _internal_sso_check():
    from sso_apps.models import SsoAppLink

    raw_targets = getattr(settings, "INTERNAL_SSO_TARGETS", {}) or {}
    targets = {
        str(target or "").strip()
        for target in raw_targets
    } if isinstance(raw_targets, dict) else set()
    targets.discard("")
    app_targets = set()
    invalid_apps = 0
    missing_apps = 0
    matched_apps = 0
    registered_apps = SsoAppLink.objects.filter(access_mode="internal").count()
    for target_id in SsoAppLink.objects.filter(access_mode="internal").values_list(
        "iam_target_system_id", flat=True
    ):
        target_id = str(target_id or "").strip()
        target = target_id[len("internal:"):].strip() if target_id.startswith("internal:") else ""
        if not target or not INTERNAL_TARGET_PATTERN.fullmatch(target):
            invalid_apps += 1
            continue
        app_targets.add(target)
        if target in targets:
            matched_apps += 1
        else:
            missing_apps += 1
    if not registered_apps:
        status = "not_configured"
    elif invalid_apps or missing_apps:
        status = "mismatch"
    else:
        status = "configured"
    return {
        "label": "内部 SSO 目标",
        "status": status,
        "targets": len(targets),
        "registered_apps": registered_apps,
        "matched_apps": matched_apps,
        "missing_apps": missing_apps,
        "invalid_apps": invalid_apps,
        "unused_targets": len(targets - app_targets),
    }


def build_sso_runtime_status() -> dict:
    """返回管理中心可展示的低敏状态，不返回 URL、密码、ticket 或异常详情。"""
    checks = {
        "database": _database_check(),
        "cache": _cache_check(),
        "migrations": _migration_check(),
        "portal": _portal_check(),
        "internal_sso": _internal_sso_check(),
    }
    hard_failures = {"error", "pending", "missing_seed"}
    if any(item["status"] in hard_failures for key, item in checks.items() if key != "internal_sso"):
        overall = "blocked"
    elif checks["internal_sso"]["status"] == "mismatch":
        overall = "blocked"
    elif checks["internal_sso"]["status"] == "not_configured":
        overall = "waiting_target"
    else:
        overall = "ready"
    return {
        "overall": overall,
        "checks": checks,
        "warnings": (
            ["尚未登记内部 SSO 目标系统，真实子系统接入仍需完成登记和 L0-L3 验证"]
            if checks["internal_sso"]["status"] == "not_configured"
            else ["应用登记册与 INTERNAL_SSO_TARGETS 不一致，请先完成 target 对齐"]
            if checks["internal_sso"]["status"] == "mismatch"
            else []
        ),
        "sensitive_values_included": False,
    }
