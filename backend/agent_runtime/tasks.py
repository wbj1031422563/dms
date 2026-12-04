"""Durable Celery entry points for Agent Runtime work."""

from application.celery import app


@app.task(bind=True, acks_late=True, name="agent_runtime.execute_assistant_run")
def execute_assistant_run(self, run_id: str, owner_id: int, message: str):
    """Execute one already-created assistant run in a worker.

    The run row is the source of truth.  A duplicated delivery cannot execute
    a terminal run again, and the assistant adapter itself records the terminal
    state and event chain.
    """
    from .models import AgentRun, AgentRunStatus
    from .assistant import execute_portal_assistant
    from .services import start_run

    run = AgentRun.objects.select_related("session").filter(run_id=run_id, owner_id=owner_id).first()
    if run is None:
        return {"status": "missing", "run_id": str(run_id)}
    if run.status in {AgentRunStatus.COMPLETED, AgentRunStatus.INTERRUPTED, AgentRunStatus.FAILED}:
        return {"status": run.status, "run_id": str(run.run_id)}
    if run.status == AgentRunStatus.QUEUED:
        run = start_run(run)
    run = execute_portal_assistant(run, run.owner, str(message or "")[:2000])
    return {"status": run.status, "run_id": str(run.run_id)}


@app.task(name="agent_runtime.cleanup_runtime_state")
def cleanup_runtime_state():
    """Reclaim expired streams and close abandoned external capability audit rows."""
    from django.utils import timezone

    from agent_registry.mcp_client import cleanup_stale_mcp_invocations
    from sso_apps.capability_executor import cleanup_stale_subsystem_api_invocations
    from .services import reclaim_expired_runs

    now = timezone.now()
    return {
        "reclaimed_runs": reclaim_expired_runs(now=now),
        "cleaned_mcp_invocations": cleanup_stale_mcp_invocations(now=now),
        "cleaned_subsystem_api_invocations": cleanup_stale_subsystem_api_invocations(now=now),
    }
