"""Compare a redacted control-plane manifest with the current database.

This command is deliberately read-only.  It is intended for a new device or
deployment pipeline to answer "is the control plane present and configured?"
without importing users, credentials, endpoints or business data.
"""

from __future__ import annotations

import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from .export_control_plane_manifest import build_manifest


COLLECTIONS = (
    "mcp_servers",
    "mcp_tools",
    "agents",
    "process_actions",
    "authorization_summary",
)

CONFIGURATION_COUNTS = (
    "agent_definition",
    "mcp_server",
    "mcp_tool",
    "process_action",
    "process_action_grant",
)


def _identity(collection: str, item: object) -> tuple:
    if isinstance(item, str):
        return (item,)
    if not isinstance(item, dict):
        return (repr(item),)
    if collection == "mcp_tools":
        if item.get("server_code"):
            return (item.get("server_code"), item.get("tool_code"))
        return (item.get("tool_code"),)
    field = {
        "mcp_servers": "server_code",
        "agents": "code",
        "process_actions": "action_code",
        "authorization_summary": "action_code",
    }.get(collection, "code")
    return (item.get(field),)


def _find_actual(collection: str, expected_item: object, actual_items: list) -> object | None:
    expected_key = _identity(collection, expected_item)
    for item in actual_items:
        actual_key = _identity(collection, item)
        if actual_key == expected_key:
            return item
        # Older manifests stored MCP tool names without the owning server.
        if collection == "mcp_tools" and len(expected_key) == 1 and actual_key[-1:] == expected_key:
            return item
    return None


def _differences(collection: str, expected_item: object, actual_item: object) -> list[str]:
    if not isinstance(expected_item, dict) or not isinstance(actual_item, dict):
        return []
    ignored = {"health_status"}
    differences = []
    for field, expected_value in expected_item.items():
        if field in ignored or field not in actual_item:
            continue
        if actual_item[field] != expected_value:
            differences.append(f"{field}: expected={expected_value!r}, actual={actual_item[field]!r}")
    return differences


def compare_manifest(expected: dict, actual: dict, *, strict: bool = False) -> dict:
    issues = []
    missing = []
    drift = []
    extra = []

    for table in actual.get("missing_tables", []):
        issues.append({"type": "missing_table", "value": table})

    for collection in COLLECTIONS:
        expected_items = expected.get(collection) or []
        actual_items = actual.get(collection) or []
        for expected_item in expected_items:
            actual_item = _find_actual(collection, expected_item, actual_items)
            label = "/".join(str(value) for value in _identity(collection, expected_item))
            if actual_item is None:
                missing.append({"collection": collection, "item": label})
                continue
            differences = _differences(collection, expected_item, actual_item)
            if differences:
                drift.append({"collection": collection, "item": label, "fields": differences})

        if strict:
            for actual_item in actual_items:
                if not any(_find_actual(collection, expected_item, [actual_item]) is not None for expected_item in expected_items):
                    actual_key = _identity(collection, actual_item)
                    extra.append({"collection": collection, "item": "/".join(str(value) for value in actual_key)})

    expected_counts = expected.get("counts") or {}
    actual_counts = actual.get("counts") or {}
    for field in CONFIGURATION_COUNTS:
        expected_count = expected_counts.get(field)
        actual_count = actual_counts.get(field)
        if expected_count is not None and actual_count != expected_count:
            drift.append(
                {
                    "collection": "counts",
                    "item": field,
                    "fields": [f"expected={expected_count!r}, actual={actual_count!r}"],
                }
            )

    issues.extend({"type": "missing", **item} for item in missing)
    issues.extend({"type": "drift", **item} for item in drift)
    issues.extend({"type": "extra", **item} for item in extra)
    return {
        "ok": not issues,
        "missing": missing,
        "drift": drift,
        "extra": extra,
        "issues": issues,
        "expected_generated_at": expected.get("generated_at", ""),
    }


def build_sync_plan(result: dict) -> dict:
    """Turn validation findings into a reviewable, non-writing plan."""

    operations = []
    for item in result.get("issues", []):
        issue_type = item.get("type")
        if issue_type == "missing_table":
            operations.append(
                {
                    "operation": "migrate_or_repair",
                    "resource": "database_table",
                    "identity": str(item.get("value") or ""),
                    "reason": "目标环境缺少控制面表，先执行迁移并复核版本",
                }
            )
        elif issue_type == "missing":
            operations.append(
                {
                    "operation": "register_or_restore",
                    "resource": item.get("collection"),
                    "identity": item.get("item"),
                    "reason": "目标环境缺少清单中的控制面记录",
                }
            )
        elif issue_type == "drift":
            operations.append(
                {
                    "operation": "review_update",
                    "resource": item.get("collection"),
                    "identity": item.get("item"),
                    "changes": item.get("fields") or [],
                    "reason": "安全清单与目标环境配置不一致",
                }
            )
        elif issue_type == "extra":
            operations.append(
                {
                    "operation": "review_extra",
                    "resource": item.get("collection"),
                    "identity": item.get("item"),
                    "reason": "目标环境存在清单之外的控制面记录，不自动删除",
                }
            )
    return {
        "schema_version": "1.0",
        "mode": "dry_run",
        "write_enabled": False,
        "requires_admin_confirmation": True,
        "credentials_source": "target_environment_only",
        "source_manifest_generated_at": result.get("expected_generated_at", ""),
        "operations": operations,
        "next_steps": [
            "先执行数据库迁移并确认版本",
            "为目标环境重新注入 MCP、RAGFlow 和数据库密钥",
            "由管理员复核后，再使用登记命令或管理页面完成变更",
            "变更后重新导出清单并执行校验",
        ],
    }


class Command(BaseCommand):
    help = "只读校验脱敏控制面清单与当前 Agent/MCP 数据库状态"

    def add_arguments(self, parser):
        parser.add_argument("--manifest", required=True, help="此前导出的脱敏 JSON 清单路径")
        parser.add_argument(
            "--strict",
            action="store_true",
            help="同时检查当前数据库是否存在清单之外的 Agent、MCP、工具或流程动作",
        )
        parser.add_argument(
            "--fail-on-drift",
            action="store_true",
            help="发现缺失、配置漂移或表缺失时以非零状态退出，适合部署流水线",
        )
        parser.add_argument(
            "--format",
            choices=("text", "json"),
            default="text",
            help="输出格式，json 便于 CI 或后续同步工具消费",
        )
        parser.add_argument(
            "--plan-output",
            default="",
            help="额外写出脱敏、非写入的同步计划 JSON 文件",
        )

    def handle(self, *args, **options):
        path = Path(str(options["manifest"])).expanduser()
        if not path.is_file():
            raise CommandError(f"控制面清单不存在：{path}")
        try:
            expected = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise CommandError(f"无法读取控制面清单：{path} ({exc})") from exc
        if not isinstance(expected, dict):
            raise CommandError("控制面清单必须是 JSON 对象")

        actual = build_manifest()
        result = compare_manifest(expected, actual, strict=bool(options.get("strict")))
        plan = build_sync_plan(result)
        plan_output = str(options.get("plan_output") or "").strip()
        if plan_output:
            plan_path = Path(plan_output).expanduser()
            plan_path.parent.mkdir(parents=True, exist_ok=True)
            plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if options.get("format") == "json":
            result["sync_plan"] = plan
            self.stdout.write(json.dumps(result, ensure_ascii=False, indent=2))
            if not result["ok"] and options.get("fail_on_drift"):
                raise CommandError("控制面校验未通过（已启用 --fail-on-drift）")
            return
        self.stdout.write(f"校验清单：{path}")
        self.stdout.write(f"基线生成时间：{result['expected_generated_at'] or '未记录'}")
        for issue in result["issues"]:
            label = issue.get("item") or issue.get("value") or "unknown"
            self.stdout.write(self.style.WARNING(f"[{issue['type']}] {issue.get('collection', 'schema')}: {label}"))
            if issue.get("fields"):
                for field in issue["fields"]:
                    self.stdout.write(f"  - {field}")
        if result["ok"]:
            self.stdout.write(self.style.SUCCESS("控制面校验通过：未发现缺失、漂移或表结构缺失"))
            return

        self.stdout.write(
            self.style.WARNING(
                "控制面存在差异："
                f"missing={len(result['missing'])}, drift={len(result['drift'])}, extra={len(result['extra'])}"
            )
        )
        if options.get("fail_on_drift"):
            raise CommandError("控制面校验未通过（已启用 --fail-on-drift）")
