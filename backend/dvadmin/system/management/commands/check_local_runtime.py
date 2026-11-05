"""本地开发启动前检查数据库、缓存、迁移和门户种子状态。"""

import json

from django.conf import settings
from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


class Command(BaseCommand):
    help = "检查 DMS 本地运行依赖，不修改数据库和业务数据"

    def add_arguments(self, parser):
        parser.add_argument(
            "--strict",
            action="store_true",
            help="缓存不可用、存在未应用迁移或门户种子缺失时返回失败",
        )
        parser.add_argument(
            "--require-internal-sso",
            action="store_true",
            help="要求 INTERNAL_SSO_TARGETS 至少登记一个目标系统",
        )
        parser.add_argument(
            "--json",
            action="store_true",
            dest="as_json",
            help="输出单行 JSON，便于脚本或 CI 解析",
        )

    def handle(self, *args, **options):
        strict = bool(options.get("strict"))
        require_internal_sso = bool(options.get("require_internal_sso"))
        report = {
            "database": {"status": "unknown"},
            "cache": {"status": "unknown"},
            "migrations": {"status": "unknown", "pending": []},
            "portal": {"status": "unknown"},
            "internal_sso": {"status": "unknown", "targets": 0},
        }
        errors = []
        warnings = []

        try:
            connection.ensure_connection()
            report["database"] = {"status": "ok", "vendor": connection.vendor}
        except Exception as exc:
            report["database"] = {"status": "error", "reason": str(exc)}
            errors.append("数据库不可连接")

        cache_key = "dms:local-runtime-check"
        try:
            cache.set(cache_key, "ok", timeout=10)
            cache_ok = cache.get(cache_key) == "ok"
            cache.delete(cache_key)
            if not cache_ok:
                raise RuntimeError("缓存读回结果不一致")
            report["cache"] = {"status": "ok", "backend": settings.CACHES["default"]["BACKEND"]}
        except Exception as exc:
            report["cache"] = {"status": "error", "reason": str(exc)}
            errors.append("缓存不可用（登录、验证码和内部 SSO 会受影响）")

        try:
            executor = MigrationExecutor(connection)
            plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
            pending = [f"{migration.app_label}.{migration.name}" for migration, _ in plan]
            report["migrations"] = {
                "status": "ok" if not pending else "pending",
                "pending": pending,
            }
            if pending:
                message = f"存在 {len(pending)} 个未应用迁移"
                (errors if strict else warnings).append(message)
        except Exception as exc:
            report["migrations"] = {"status": "error", "pending": [], "reason": str(exc)}
            errors.append("迁移状态无法读取")

        try:
            from portal.models import PortalPage, PortalWidgetInstance, PortalWidgetType

            page_count = PortalPage.objects.count()
            type_count = PortalWidgetType.objects.count()
            instance_count = PortalWidgetInstance.objects.count()
            has_home = PortalPage.objects.filter(code="home", status=1).exists()
            report["portal"] = {
                "status": "ok" if has_home else "missing_seed",
                "home": has_home,
                "pages": page_count,
                "widget_types": type_count,
                "widget_instances": instance_count,
            }
            if not has_home:
                (errors if strict else warnings).append(
                    "门户 home 页面不存在，请执行 python manage.py seed_portal_home"
                )
        except Exception as exc:
            report["portal"] = {"status": "error", "reason": str(exc)}
            errors.append("门户数据状态无法读取")

        targets = getattr(settings, "INTERNAL_SSO_TARGETS", {}) or {}
        target_count = len(targets) if isinstance(targets, dict) else 0
        report["internal_sso"] = {
            "status": "configured" if target_count else "not_configured",
            "targets": target_count,
        }
        if require_internal_sso and not target_count:
            errors.append("未登记 INTERNAL_SSO_TARGETS")
        elif not target_count:
            warnings.append("未登记 INTERNAL_SSO_TARGETS；内部 SSO 尚不能进行真实联调")

        report["status"] = "error" if errors else ("warning" if warnings else "ok")
        if options.get("as_json"):
            self.stdout.write(json.dumps(report, ensure_ascii=False, default=str))
        else:
            self._write_human_report(report, warnings, errors)

        if errors:
            raise CommandError("本地运行检查失败：" + "；".join(errors))

    def _write_human_report(self, report, warnings, errors):
        self.stdout.write("DMS 本地运行检查")
        for name, item in report.items():
            if name == "status":
                continue
            self.stdout.write(f"  [{str(item.get('status', 'unknown')).upper()}] {name}: {item}")
        for message in warnings:
            self.stdout.write(self.style.WARNING(f"  WARN: {message}"))
        for message in errors:
            self.stdout.write(self.style.ERROR(f"  ERROR: {message}"))
        if not errors:
            self.stdout.write(self.style.SUCCESS(f"检查完成：{report['status']}"))
