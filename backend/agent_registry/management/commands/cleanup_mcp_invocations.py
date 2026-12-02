from django.conf import settings
from django.core.management.base import BaseCommand

from agent_registry.mcp_client import cleanup_stale_mcp_invocations, stale_mcp_invocations


class Command(BaseCommand):
    help = "回收进程异常退出后遗留为 running 的 MCP 调用审计记录"

    def add_arguments(self, parser):
        parser.add_argument(
            "--stale-seconds",
            type=int,
            default=int(getattr(settings, "MCP_INVOCATION_STALE_SECONDS", 900)),
            help="超过多少秒没有完成状态就标记为超时，默认读取 MCP_INVOCATION_STALE_SECONDS",
        )
        parser.add_argument("--dry-run", action="store_true", help="只统计，不修改记录")

    def handle(self, *args, **options):
        stale_seconds = max(int(options["stale_seconds"]), 1)
        if options.get("dry_run"):
            count = stale_mcp_invocations(stale_seconds=stale_seconds).count()
            self.stdout.write(f"待回收 MCP 调用审计：{count} 条（dry-run，未修改）")
            return
        count = cleanup_stale_mcp_invocations(stale_seconds=stale_seconds)
        self.stdout.write(self.style.SUCCESS(f"已回收 MCP 调用审计：{count} 条"))
