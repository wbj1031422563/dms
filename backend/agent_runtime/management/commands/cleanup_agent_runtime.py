import json
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from agent_registry.mcp_client import cleanup_stale_mcp_invocations, stale_mcp_invocations
from sso_apps.capability_executor import cleanup_stale_subsystem_api_invocations, stale_subsystem_api_invocations

from ...models import AgentRun, AgentRunStatus
from ...services import reclaim_expired_runs, runtime_stale_seconds


class Command(BaseCommand):
    help = "回收过期 Agent Run、MCP 和子系统 API 调用审计记录"

    def add_arguments(self, parser):
        parser.add_argument("--stale-seconds", type=int, default=None, help="MCP 或子系统 API running 审计记录超过该秒数后标记为 timeout")
        parser.add_argument("--dry-run", action="store_true", help="只统计待回收数量，不修改数据库")

    def handle(self, *args, **options):
        now = timezone.now()
        stale_seconds = options.get("stale_seconds")
        heartbeat_cutoff = now - timedelta(seconds=runtime_stale_seconds())
        run_queryset = AgentRun.objects.filter(status__in=(AgentRunStatus.QUEUED, AgentRunStatus.RUNNING)).filter(
            Q(deadline_at__lte=now) | Q(lease_expires_at__lte=now) | Q(last_heartbeat_at__lte=heartbeat_cutoff)
        )
        if options.get("dry_run"):
            payload = {
                "dry_run": True,
                "expired_runs": run_queryset.count(),
                "stale_mcp_invocations": stale_mcp_invocations(stale_seconds=stale_seconds, now=now).count(),
                "stale_subsystem_api_invocations": stale_subsystem_api_invocations(stale_seconds=stale_seconds, now=now).count(),
            }
        else:
            payload = {
                "dry_run": False,
                "reclaimed_runs": reclaim_expired_runs(now=now),
                "cleaned_mcp_invocations": cleanup_stale_mcp_invocations(stale_seconds=stale_seconds, now=now),
                "cleaned_subsystem_api_invocations": cleanup_stale_subsystem_api_invocations(stale_seconds=stale_seconds, now=now),
            }
        self.stdout.write(json.dumps(payload, ensure_ascii=False))
