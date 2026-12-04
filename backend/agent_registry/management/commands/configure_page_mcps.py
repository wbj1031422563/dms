"""Register the local page-understanding MCP adapters in DMS.

The upstream browser MCPs are intentionally kept outside the Django process.
``scripts/start_page_mcps.ps1`` exposes each stdio server through a local
Streamable HTTP proxy, and this command imports the remote tool catalog into
the existing MCP governance tables.
"""

from __future__ import annotations

import os
import re
from urllib.parse import urlparse

from django.core.management.base import BaseCommand
from django.utils import timezone

from agent_registry.mcp_client import McpClientError, probe_mcp_server
from agent_registry.models import McpServer, McpTool


PAGE_MCP_SERVERS = (
    {
        "server_code": "page.playwright",
        "name": "Playwright 页面识别 MCP",
        "endpoint_env": "DMS_PAGE_MCP_PLAYWRIGHT_ENDPOINT",
        "default_endpoint": "http://127.0.0.1:8931/mcp",
        "description": "通过 Playwright 可访问性快照理解 DMS 页面并执行受控浏览器操作。",
    },
    {
        "server_code": "page.chrome_devtools",
        "name": "Chrome DevTools 页面诊断 MCP",
        "endpoint_env": "DMS_PAGE_MCP_CHROME_DEVTOOLS_ENDPOINT",
        "default_endpoint": "http://127.0.0.1:8932/mcp",
        "description": "通过 Chrome DevTools 读取页面、控制台、网络和样式诊断信息。",
    },
    {
        "server_code": "page.browser_use",
        "name": "Browser Use 页面兜底 MCP",
        "endpoint_env": "DMS_PAGE_MCP_BROWSER_USE_ENDPOINT",
        "default_endpoint": "http://127.0.0.1:8933/mcp",
        "description": "在结构化页面能力不足时提供隔离的视觉/复杂页面操作兜底。",
    },
)


_TOOL_CODE_PATTERN = re.compile(r"^[a-z][a-z0-9._-]{2,95}$")

# These names return page state or diagnostics and are safe to expose to the
# model as read-only dynamic routes.  Any other tool remains confirmation-only
# unless its remote annotation explicitly marks it read-only.
READONLY_TOOL_NAMES = {
    "browser_snapshot",
    "browser_get_state",
    "browser_extract_content",
    "browser_list_tabs",
    "browser_list_sessions",
    "browser_list_pages",
    "take_snapshot",
    "take_screenshot",
    "list_pages",
    "get_page_info",
    "get_network_request",
    "list_network_requests",
    "list_console_messages",
    "get_console_message",
    "get_computed_styles",
    "get_box_model",
    "get_accessibility_snapshot",
    "browser_scroll",
    "browser_wait",
    "wait_for",
}


def _tool_policy(remote_tool: dict) -> tuple[str, bool]:
    annotations = remote_tool.get("annotations") if isinstance(remote_tool.get("annotations"), dict) else {}
    name = str(remote_tool.get("name") or "").strip().lower()
    if annotations.get("destructiveHint") is True:
        return "write", False
    if annotations.get("readOnlyHint") is True or name in READONLY_TOOL_NAMES:
        return "readonly", True
    return "confirm", False


def _sync_tool(server: McpServer, remote_tool: dict, *, reset_policy: bool, creator) -> dict:
    tool_code = str(remote_tool.get("name") or "").strip()
    if not _TOOL_CODE_PATTERN.fullmatch(tool_code):
        return {"name": tool_code, "status": "skipped", "reason": "工具名不符合 DMS 标识规范"}

    inferred_risk, inferred_allow_agent = _tool_policy(remote_tool)
    tool, created = McpTool.objects.update_or_create(
        server=server,
        tool_code=tool_code,
        defaults={
            "name": str(remote_tool.get("title") or remote_tool.get("name") or tool_code)[:128],
            "input_schema": remote_tool.get("inputSchema") if isinstance(remote_tool.get("inputSchema"), dict) else {},
            "remote_annotations": remote_tool.get("annotations") if isinstance(remote_tool.get("annotations"), dict) else {},
            "last_synced_at": timezone.now(),
            "description": str(remote_tool.get("description") or "")[:255],
        },
    )
    if created or reset_policy:
        tool.risk_level = inferred_risk
        tool.allow_agent = inferred_allow_agent
        tool.status = "enabled"
        if created:
            tool.creator = creator
        tool.save(update_fields=("risk_level", "allow_agent", "status", "creator", "update_datetime"))
    return {
        "id": tool.id,
        "name": tool_code,
        "status": "synced",
        "created": created,
        "risk_level": tool.risk_level,
        "allow_agent": tool.allow_agent,
    }


class Command(BaseCommand):
    help = "登记、探测并同步 Playwright、Chrome DevTools、Browser Use 页面 MCP"

    def add_arguments(self, parser):
        parser.add_argument("--playwright-endpoint", default="", help="覆盖 Playwright MCP 地址")
        parser.add_argument("--chrome-devtools-endpoint", default="", help="覆盖 Chrome DevTools MCP 地址")
        parser.add_argument("--browser-use-endpoint", default="", help="覆盖 Browser Use MCP 地址")
        parser.add_argument("--activate", action="store_true", help="探测成功后启用服务；默认保持 testing")
        parser.add_argument("--probe", action="store_true", help="连接服务并同步远端工具目录")
        parser.add_argument("--reset-policy", action="store_true", help="按远端注解重置已存在工具的风险和 Agent 开关")

    def handle(self, *args, **options):
        endpoint_overrides = {
            "page.playwright": str(options.get("playwright_endpoint") or "").strip(),
            "page.chrome_devtools": str(options.get("chrome_devtools_endpoint") or "").strip(),
            "page.browser_use": str(options.get("browser_use_endpoint") or "").strip(),
        }
        for definition in PAGE_MCP_SERVERS:
            endpoint = endpoint_overrides[definition["server_code"]]
            endpoint = endpoint or os.getenv(definition["endpoint_env"], definition["default_endpoint"])
            endpoint = str(endpoint or "").strip()
            parsed = urlparse(endpoint)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                raise SystemExit(f"{definition['server_code']} endpoint must be an HTTP or HTTPS URL")
            server, created = McpServer.objects.update_or_create(
                server_code=definition["server_code"],
                defaults={
                    "name": definition["name"],
                    "transport": "streamable_http",
                    "endpoint_url": endpoint,
                    "auth_mode": "api_key",
                    "status": "active" if options.get("activate") else "testing",
                    "description": definition["description"],
                },
            )
            prefix = f"{server.server_code}: {'创建' if created else '更新'}，endpoint_host={parsed.hostname}"
            if not options.get("probe"):
                self.stdout.write(self.style.SUCCESS(prefix + f"，状态={server.status}（未探测）"))
                continue
            try:
                probe = probe_mcp_server(server)
            except McpClientError as exc:
                server.health_status = "unhealthy"
                server.last_health_checked_at = timezone.now()
                server.save(update_fields=("health_status", "last_health_checked_at", "update_datetime"))
                self.stdout.write(self.style.ERROR(f"{prefix}，探测失败：{exc.code}: {exc.message}"))
                continue
            synced = [_sync_tool(server, item, reset_policy=bool(options.get("reset_policy")), creator=None) for item in probe.get("tools", [])]
            server.health_status = "healthy"
            server.last_health_checked_at = timezone.now()
            server.save(update_fields=("health_status", "last_health_checked_at", "update_datetime"))
            self.stdout.write(
                self.style.SUCCESS(
                    prefix + f"，状态={server.status}，健康=healthy，工具={len(synced)}"
                )
            )
            for item in synced:
                if item.get("status") == "synced":
                    self.stdout.write(
                        f"  - {item['name']}: risk={item['risk_level']}, allow_agent={item['allow_agent']}"
                    )
                else:
                    self.stdout.write(f"  - {item.get('name') or 'unknown'}: skipped ({item.get('reason')})")
        self.stdout.write("Token 环境变量：DMS_MCP_TOKEN_PAGE_PLAYWRIGHT、DMS_MCP_TOKEN_PAGE_CHROME_DEVTOOLS、DMS_MCP_TOKEN_PAGE_BROWSER_USE")
