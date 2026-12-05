"""Preview and execute administrator-controlled Agent Runtime recovery."""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from agent_registry.mcp_client import cleanup_stale_mcp_invocations, stale_mcp_invocations
from sso_apps.capability_executor import cleanup_stale_subsystem_api_invocations, stale_subsystem_api_invocations

from .models import AgentRun, AgentRunStatus, AgentRuntimeMaintenanceAudit, AgentRuntimeMaintenanceStatus
from .services import reclaim_expired_runs, runtime_stale_seconds


def invocation_stale_seconds() -> int:
    value = getattr(settings, "MCP_INVOCATION_STALE_SECONDS", 900)
    try:
        return max(int(value), 1)
    except (TypeError, ValueError):
        return 900


def runtime_recovery_preview(*, now=None) -> dict:
    now = now or timezone.now()
    heartbeat_cutoff = now - timedelta(seconds=runtime_stale_seconds())
    run_candidates = AgentRun.objects.filter(status__in=(AgentRunStatus.QUEUED, AgentRunStatus.RUNNING)).filter(
        Q(deadline_at__lte=now) | Q(lease_expires_at__lte=now) | Q(last_heartbeat_at__lte=heartbeat_cutoff)
    ).count()
    mcp_candidates = stale_mcp_invocations(now=now).count()
    subsystem_candidates = stale_subsystem_api_invocations(now=now).count()
    candidates = {
        "agent_runs": run_candidates,
        "mcp_invocations": mcp_candidates,
        "subsystem_api_invocations": subsystem_candidates,
    }
    return {
        "checked_at": now.isoformat(),
        "thresholds": {
            "agent_runtime_stale_seconds": runtime_stale_seconds(),
            "invocation_stale_seconds": invocation_stale_seconds(),
        },
        "candidates": candidates,
        "total": sum(candidates.values()),
    }


def serialize_maintenance_audit(audit: AgentRuntimeMaintenanceAudit) -> dict:
    creator = audit.creator
    return {
        "id": audit.id,
        "operation": audit.operation,
        "status": audit.status,
        "dry_run": audit.dry_run,
        "summary": audit.summary or {},
        "error_code": audit.error_code,
        "error_message": audit.error_message,
        "started_at": audit.started_at.isoformat() if audit.started_at else None,
        "completed_at": audit.completed_at.isoformat() if audit.completed_at else None,
        "created_at": audit.create_datetime.isoformat() if audit.create_datetime else None,
        "operator": {
            "id": audit.creator_id,
            "name": str(getattr(creator, "name", "") or getattr(creator, "username", "") or audit.creator_id or "系统"),
            "username": str(getattr(creator, "username", "") or ""),
        },
    }


def recent_maintenance_audits(*, limit: int = 20) -> list[dict]:
    audits = AgentRuntimeMaintenanceAudit.objects.select_related("creator").order_by("-create_datetime", "-id")[: max(1, min(limit, 100))]
    return [serialize_maintenance_audit(audit) for audit in audits]


def execute_runtime_recovery(*, operator) -> AgentRuntimeMaintenanceAudit:
    started_at = timezone.now()
    audit = AgentRuntimeMaintenanceAudit.objects.create(
        creator=operator,
        operation="cleanup",
        status=AgentRuntimeMaintenanceStatus.RUNNING,
        dry_run=False,
        started_at=started_at,
    )
    try:
        now = timezone.now()
        result = {
            "reclaimed_runs": reclaim_expired_runs(now=now),
            "cleaned_mcp_invocations": cleanup_stale_mcp_invocations(now=now),
            "cleaned_subsystem_api_invocations": cleanup_stale_subsystem_api_invocations(now=now),
        }
        audit.status = AgentRuntimeMaintenanceStatus.COMPLETED
        audit.summary = result
        audit.completed_at = timezone.now()
        audit.save(update_fields=("status", "summary", "completed_at", "update_datetime"))
        return audit
    except Exception as exc:
        audit.status = AgentRuntimeMaintenanceStatus.FAILED
        audit.error_code = "RUNTIME_RECOVERY_FAILED"
        audit.error_message = str(exc)[:512]
        audit.completed_at = timezone.now()
        audit.save(update_fields=("status", "error_code", "error_message", "completed_at", "update_datetime"))
        raise
