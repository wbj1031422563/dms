"""Export a reproducible, redacted inventory of the DMS control plane.

The output is intentionally a review artifact, not an import dump.  It keeps
the identifiers and policy state needed to compare environments while
excluding credentials, endpoints, people, request payloads and conversation
content.
"""

from __future__ import annotations

import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import connection
from django.db.models import Count
from django.utils import timezone

from agent_registry.models import AgentDefinition, McpInvocation, McpServer, McpTool, ProcessAction, ProcessActionGrant
from agent_runtime.models import (
    AgentActionExecution,
    AgentEvent,
    AgentRun,
    AgentSession,
)


REDACTED_FIELDS = (
    "credentials, API keys, bearer tokens and passwords",
    "MCP endpoint URLs and private host information",
    "users, owners, roles, departments and grant subject identifiers",
    "Agent session messages, runtime results and MCP request/response payloads",
    "input/output schemas, executor references and confirmation phrases",
    "uploaded files, logs and business records",
)


CONTROL_PLANE_MODELS = {
    "agent_definition": AgentDefinition,
    "mcp_server": McpServer,
    "mcp_tool": McpTool,
    "mcp_invocation": McpInvocation,
    "process_action": ProcessAction,
    "process_action_grant": ProcessActionGrant,
    "agent_runtime_session": AgentSession,
    "agent_runtime_run": AgentRun,
    "agent_runtime_event": AgentEvent,
    "agent_action_execution": AgentActionExecution,
}


def _available_tables() -> set[str]:
    return set(connection.introspection.table_names())


def _is_available(model, tables: set[str]) -> bool:
    return model._meta.db_table in tables


def _count(model, tables: set[str]) -> int | None:
    if not _is_available(model, tables):
        return None
    return model.objects.count()


def _server_manifest(tables: set[str]) -> list[dict]:
    if not _is_available(McpServer, tables):
        return []
    return [
        {
            "server_code": server.server_code,
            "name": server.name,
            "transport": server.transport,
            "auth_mode": server.auth_mode,
            "status": server.status,
            "health_status": server.health_status,
        }
        for server in McpServer.objects.order_by("server_code", "id")
    ]


def _tool_manifest(tables: set[str]) -> list[dict]:
    if not _is_available(McpTool, tables):
        return []
    return [
        {
            "server_code": tool.server.server_code,
            "tool_code": tool.tool_code,
            "name": tool.name,
            "risk_level": tool.risk_level,
            "status": tool.status,
            "allow_agent": tool.allow_agent,
        }
        for tool in McpTool.objects.select_related("server").order_by("server__server_code", "tool_code", "id")
    ]


def _agent_manifest(tables: set[str]) -> list[dict]:
    if not _is_available(AgentDefinition, tables):
        return []
    return [
        {
            "code": agent.code,
            "name": agent.name,
            "scene": agent.scene,
            "status": agent.status,
            "route_code": agent.route_code,
            "route_version": agent.route_version,
            "provider": agent.provider,
            "stream_protocol": agent.stream_protocol,
            "default_timeout_seconds": agent.default_timeout_seconds,
            "is_enabled": agent.is_enabled,
        }
        for agent in AgentDefinition.objects.order_by("code", "id")
    ]


def _action_manifest(tables: set[str]) -> list[dict]:
    if not _is_available(ProcessAction, tables):
        return []
    return [
        {
            "action_code": action.action_code,
            "name": action.name,
            "scene": action.scene,
            "system_code": action.system_code,
            "flow_code": action.flow_code,
            "action_kind": action.action_kind,
            "status": action.status,
            "risk_level": action.risk_level,
            "executor_type": action.executor_type,
            "route_code": action.route_code,
            "route_version": action.route_version,
            "allow_agent": action.allow_agent,
            "idempotent": action.idempotent,
            "is_enabled": action.is_enabled,
        }
        for action in ProcessAction.objects.order_by("action_code", "id")
    ]


def _authorization_summary(tables: set[str]) -> list[dict]:
    """Summarize grants without exporting subjects or scope values."""

    if not _is_available(ProcessActionGrant, tables) or not _is_available(ProcessAction, tables):
        return []

    action_codes = dict(ProcessAction.objects.values_list("id", "action_code"))
    grouped = ProcessActionGrant.objects.values("action_id", "subject_type", "effect").annotate(total=Count("id"))
    summaries: dict[int, dict] = {}
    for item in grouped:
        action_id = item["action_id"]
        entry = summaries.setdefault(
            action_id,
            {"action_code": action_codes.get(action_id, ""), "grant_count": 0, "by_subject_type": {}, "by_effect": {}},
        )
        total = int(item["total"])
        entry["grant_count"] += total
        entry["by_subject_type"][item["subject_type"]] = entry["by_subject_type"].get(item["subject_type"], 0) + total
        entry["by_effect"][item["effect"]] = entry["by_effect"].get(item["effect"], 0) + total

    return [summaries[action_id] for action_id in sorted(summaries, key=lambda value: action_codes.get(value, ""))]


def build_manifest() -> dict:
    tables = _available_tables()
    counts = {name: _count(model, tables) for name, model in CONTROL_PLANE_MODELS.items()}
    return {
        "schema_version": "1.0",
        "generated_at": timezone.now().isoformat(),
        "source": "Django database, read-only and redacted",
        "purpose": "DMS control-plane inventory for deployment review; not an import dump",
        "mcp_servers": _server_manifest(tables),
        "mcp_tools": _tool_manifest(tables),
        "agents": _agent_manifest(tables),
        "process_actions": _action_manifest(tables),
        "authorization_summary": _authorization_summary(tables),
        "counts": counts,
        "missing_tables": sorted(
            model._meta.db_table
            for model in CONTROL_PLANE_MODELS.values()
            if not _is_available(model, tables)
        ),
        "redaction": list(REDACTED_FIELDS),
    }


class Command(BaseCommand):
    help = "导出脱敏的 Agent、MCP、流程动作和运行控制面清单（只读，不是导入备份）"

    def add_arguments(self, parser):
        parser.add_argument(
            "--output",
            default="",
            help="输出 JSON 文件路径；未指定时写入标准输出",
        )

    def handle(self, *args, **options):
        manifest = build_manifest()
        payload = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
        output = str(options.get("output") or "").strip()
        if output:
            path = Path(output).expanduser()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(payload, encoding="utf-8")
            self.stdout.write(self.style.SUCCESS(f"已导出脱敏控制面清单：{path}"))
            if manifest["missing_tables"]:
                self.stdout.write(self.style.WARNING(f"未发现的表：{', '.join(manifest['missing_tables'])}"))
            return
        self.stdout.write(payload, ending="")
