"""Register and optionally probe a generic Streamable HTTP MCP service.

This command is intentionally small and provider-neutral. It lets an offline
deployment register a local MCP such as the scoped filesystem server without
putting its credentials in the database or writing another one-off command.
"""

from __future__ import annotations

import os
import re
from urllib.parse import urlparse

from django.core.management.base import BaseCommand
from django.utils import timezone

from agent_registry.mcp_client import McpClientError, probe_mcp_server
from agent_registry.models import McpServer, McpTool


TOOL_CODE_PATTERN = re.compile(r"^[a-z][a-z0-9._-]{2,95}$")


def tool_policy(remote_tool: dict) -> tuple[str, bool]:
    annotations = remote_tool.get("annotations") if isinstance(remote_tool.get("annotations"), dict) else {}
    if annotations.get("destructiveHint") is True:
        return "write", False
    if annotations.get("readOnlyHint") is True:
        return "readonly", True
    return "confirm", False


def sync_tools(server: McpServer, remote_tools: list[dict], *, reset_policy: bool) -> list[dict]:
    synced: list[dict] = []
    for remote_tool in remote_tools:
        tool_code = str(remote_tool.get("name") or "").strip()
        if not TOOL_CODE_PATTERN.fullmatch(tool_code):
            synced.append({"name": tool_code or "unknown", "status": "skipped", "reason": "工具名不符合 DMS 标识规范"})
            continue
        inferred_risk, inferred_allow_agent = tool_policy(remote_tool)
        tool, created = McpTool.objects.update_or_create(
            server=server,
            tool_code=tool_code,
            defaults={
                "name": str(remote_tool.get("title") or remote_tool.get("name") or tool_code)[:128],
                "description": str(remote_tool.get("description") or "")[:255],
                "input_schema": remote_tool.get("inputSchema") if isinstance(remote_tool.get("inputSchema"), dict) else {},
                "remote_annotations": remote_tool.get("annotations") if isinstance(remote_tool.get("annotations"), dict) else {},
                "last_synced_at": timezone.now(),
            },
        )
        if created or reset_policy:
            tool.risk_level = inferred_risk
            tool.allow_agent = inferred_allow_agent
            tool.status = "enabled"
            tool.save(update_fields=("risk_level", "allow_agent", "status", "update_datetime"))
        synced.append({
            "name": tool_code,
            "status": "synced",
            "created": created,
            "risk_level": tool.risk_level,
            "allow_agent": tool.allow_agent,
        })
    return synced


class Command(BaseCommand):
    help = "登记、探测并同步通用 Streamable HTTP MCP 服务"

    def add_arguments(self, parser):
        parser.add_argument("--server-code", required=True, help="稳定的 MCP 标识，例如 offline.filesystem.readonly")
        parser.add_argument("--name", required=True, help="MCP 显示名称")
        parser.add_argument("--endpoint", required=True, help="Streamable HTTP MCP 地址")
        parser.add_argument("--description", default="", help="MCP 用途说明")
        parser.add_argument("--auth-mode", choices=("none", "token", "api_key"), default="api_key")
        parser.add_argument("--activate", action="store_true", help="登记后启用；默认保持 testing")
        parser.add_argument("--probe", action="store_true", help="连接服务并同步远端工具目录")
        parser.add_argument("--reset-policy", action="store_true", help="按远端注解重置已有工具的风险和 Agent 开关")

    def handle(self, *args, **options):
        server_code = str(options["server_code"] or "").strip()
        endpoint = str(options["endpoint"] or "").strip()
        parsed = urlparse(endpoint)
        if not re.fullmatch(r"[a-z][a-z0-9._-]{2,63}", server_code):
            raise SystemExit("--server-code must be lowercase letters, digits, dot, underscore or hyphen")
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise SystemExit("--endpoint must be an HTTP or HTTPS URL")
        server, created = McpServer.objects.update_or_create(
            server_code=server_code,
            defaults={
                "name": str(options["name"] or server_code)[:128],
                "transport": "streamable_http",
                "endpoint_url": endpoint,
                "auth_mode": options["auth_mode"],
                "status": "active" if options.get("activate") else "testing",
                "description": str(options.get("description") or "")[:255],
            },
        )
        prefix = f"{server_code}: {'创建' if created else '更新'}，endpoint_host={parsed.hostname}"
        if not options.get("probe"):
            self.stdout.write(self.style.SUCCESS(prefix + f"，状态={server.status}（未探测）"))
            self._print_token_hint(server_code, options["auth_mode"])
            return
        try:
            probe = probe_mcp_server(server)
        except McpClientError as exc:
            server.health_status = "unhealthy"
            server.last_health_checked_at = timezone.now()
            server.save(update_fields=("health_status", "last_health_checked_at", "update_datetime"))
            raise SystemExit(f"{prefix}，探测失败：{exc.code}: {exc.message}") from exc
        synced = sync_tools(server, probe.get("tools", []), reset_policy=bool(options.get("reset_policy")))
        server.health_status = "healthy"
        server.last_health_checked_at = timezone.now()
        server.save(update_fields=("health_status", "last_health_checked_at", "update_datetime"))
        self.stdout.write(self.style.SUCCESS(prefix + f"，状态={server.status}，健康=healthy，工具={len(synced)}"))
        for item in synced:
            if item.get("status") == "synced":
                self.stdout.write(f"  - {item['name']}: risk={item['risk_level']}, allow_agent={item['allow_agent']}")
            else:
                self.stdout.write(f"  - {item['name']}: skipped ({item['reason']})")
        self._print_token_hint(server_code, options["auth_mode"])

    def _print_token_hint(self, server_code: str, auth_mode: str):
        if auth_mode != "none":
            env_key = "DMS_MCP_TOKEN_" + re.sub(r"[^A-Z0-9]+", "_", server_code.upper()).strip("_")
            self.stdout.write(f"Token 环境变量：{env_key}")
