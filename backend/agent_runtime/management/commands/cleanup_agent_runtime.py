import json

from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from agent_registry.mcp_client import cleanup_stale_mcp_invocations, stale_mcp_invocations

from ...models import AgentRun, AgentRunStatus
from ...services import reclaim_expired_runs


class Command(BaseCommand):
    help = "回收过期 Agent Run 和僵死 MCP 调用审计记录"

    def add_arguments(self, parser):
        parser.add_argument("--stale-seconds", type=int, default=None, help="MCP running 审计记录超过该秒数后标记为 timeout")
        parser.add_argument("--dry-run", action="store_true", help="只统计待回收数量，不修改数据库")

    def handle(self, *args, **options):
        now = timezone.now()
        stale_seconds = options.get("stale_seconds")
        run_queryset = AgentRun.objects.filter(status__in=(AgentRunStatus.QUEUED, AgentRunStatus.RUNNING)).filter(
            Q(deadline_at__lte=now) | Q(lease_expires_at__lte=now)
        )
        if options.get("dry_run"):
            payload = {
                "dry_run": True,
                "expired_runs": run_queryset.count(),
                "stale_mcp_invocations": stale_mcp_invocations(stale_seconds=stale_seconds, now=now).count(),
            }
        else:
            payload = {
                "dry_run": False,
                "reclaimed_runs": reclaim_expired_runs(now=now),
                "cleaned_mcp_invocations": cleanup_stale_mcp_invocations(stale_seconds=stale_seconds, now=now),
            }
        self.stdout.write(json.dumps(payload, ensure_ascii=False))
