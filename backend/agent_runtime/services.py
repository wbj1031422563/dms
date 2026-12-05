from __future__ import annotations

from datetime import timedelta
import uuid

from django.conf import settings
from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone

from .models import AgentEvent, AgentRun, AgentRunStatus, AgentSession, AgentSessionStatus


TERMINAL_STATUSES = {
    AgentRunStatus.COMPLETED,
    AgentRunStatus.INTERRUPTED,
    AgentRunStatus.FAILED,
}


def runtime_stale_seconds() -> int:
    """Return the shared heartbeat age threshold used by runtime monitoring.

    The MCP audit timeout is the existing deployment-level default.  Keeping
    the fallback here means older environments get the same behavior without
    requiring a new setting, while deployments can opt into a dedicated
    ``DMS_AGENT_RUNTIME_STALE_SECONDS`` value later.
    """
    value = getattr(settings, "AGENT_RUNTIME_STALE_SECONDS", None)
    if value is None:
        value = getattr(settings, "MCP_INVOCATION_STALE_SECONDS", 900)
    try:
        return max(int(value), 1)
    except (TypeError, ValueError):
        return 900


def run_is_stale(run: AgentRun, *, now=None, stale_seconds: int | None = None) -> bool:
    """Whether an active run has lost its lease or heartbeat."""
    if run.status not in (AgentRunStatus.QUEUED, AgentRunStatus.RUNNING):
        return False
    now = now or _now()
    if run.lease_expires_at and run.lease_expires_at <= now:
        return True
    heartbeat = run.last_heartbeat_at
    if heartbeat and heartbeat <= now - timedelta(seconds=stale_seconds or runtime_stale_seconds()):
        return True
    return False
ALLOWED_TRANSITIONS = {
    AgentRunStatus.QUEUED: {AgentRunStatus.RUNNING, AgentRunStatus.INTERRUPTED, AgentRunStatus.FAILED},
    AgentRunStatus.RUNNING: {AgentRunStatus.COMPLETED, AgentRunStatus.INTERRUPTED, AgentRunStatus.FAILED},
    AgentRunStatus.COMPLETED: set(),
    AgentRunStatus.INTERRUPTED: set(),
    AgentRunStatus.FAILED: set(),
}


class RunTransitionError(ValueError):
    """状态迁移不符合运行时契约。"""


def _now():
    return timezone.now()


def _event_payload(payload) -> dict:
    return payload if isinstance(payload, dict) else {"value": payload}


def _append_event_locked(run: AgentRun, event_type: str, payload=None) -> AgentEvent:
    current = AgentEvent.objects.filter(run_id=run.id).aggregate(max_seq=Max("seq"))["max_seq"] or 0
    return AgentEvent.objects.create(
        run=run,
        seq=current + 1,
        event_type=event_type,
        run_status=run.status,
        payload=_event_payload(payload),
    )


def _touch_session(session: AgentSession, now):
    session.last_activity_at = now
    session.save(update_fields=["last_activity_at", "update_datetime"])


def create_run(
    *,
    owner,
    scene: str,
    title: str = "",
    session_id=None,
    route_code: str = "",
    route_version: str = "",
    provider: str = "",
    request_id: str = "",
    trace_id: str = "",
    deadline_seconds: int = 120,
) -> AgentRun:
    now = _now()
    effective_trace_id = str(trace_id or uuid.uuid4().hex)[:96]
    with transaction.atomic():
        session = None
        if session_id:
            session = AgentSession.objects.select_for_update().filter(session_id=session_id, owner=owner).first()
            if session is None:
                raise RunTransitionError("会话不存在或无权访问")
            if session.status != AgentSessionStatus.ACTIVE:
                raise RunTransitionError("会话已归档")
            _touch_session(session, now)
        else:
            session = AgentSession.objects.create(
                owner=owner,
                creator=owner,
                scene=scene,
                title=title[:128],
                last_activity_at=now,
            )
        run = AgentRun.objects.create(
            owner=owner,
            creator=owner,
            session=session,
            scene=scene,
            title=title[:128],
            route_code=route_code[:96],
            route_version=route_version[:32],
            provider=provider[:64],
            request_id=request_id[:96],
            trace_id=effective_trace_id,
            deadline_at=now + timedelta(seconds=deadline_seconds),
            last_heartbeat_at=now,
        )
        _append_event_locked(run, "run.created", {"scene": run.scene, "route_code": run.route_code})
        return run


def transition_run(
    run: AgentRun,
    target: str,
    *,
    reason: str = "",
    error_code: str = "",
    result=None,
) -> AgentRun:
    if target not in AgentRunStatus.values:
        raise RunTransitionError("未知运行状态")
    now = _now()
    with transaction.atomic():
        locked = AgentRun.objects.select_for_update().get(pk=run.pk)
        if locked.status == target:
            return locked
        if target not in ALLOWED_TRANSITIONS.get(locked.status, set()):
            raise RunTransitionError(f"不允许从 {locked.status} 迁移到 {target}")
        locked.status = target
        if target == AgentRunStatus.RUNNING:
            locked.started_at = locked.started_at or now
            locked.last_heartbeat_at = now
        if target in TERMINAL_STATUSES:
            locked.completed_at = now
            locked.lease_expires_at = None
            locked.termination_reason = str(reason or "")[:64]
            locked.error_code = str(error_code or "")[:64]
            if result is not None:
                locked.result = result if isinstance(result, dict) else {"value": result}
        locked.save(
            update_fields=[
                "status",
                "started_at",
                "completed_at",
                "last_heartbeat_at",
                "lease_expires_at",
                "termination_reason",
                "error_code",
                "result",
                "update_datetime",
            ]
        )
        _append_event_locked(
            locked,
            f"run.{target}",
            {"reason": locked.termination_reason, "error_code": locked.error_code},
        )
        if locked.session_id:
            _touch_session(locked.session, now)
        return locked


def start_run(run: AgentRun) -> AgentRun:
    return transition_run(run, AgentRunStatus.RUNNING)


def append_event(run: AgentRun, event_type: str, payload=None) -> AgentEvent:
    now = _now()
    with transaction.atomic():
        locked = AgentRun.objects.select_for_update().get(pk=run.pk)
        if locked.status in TERMINAL_STATUSES:
            raise RunTransitionError("终态运行不能继续写入事件")
        event = _append_event_locked(locked, event_type, payload)
        locked.last_heartbeat_at = now
        locked.save(update_fields=["last_heartbeat_at", "update_datetime"])
        if locked.session_id:
            _touch_session(locked.session, now)
        return event


def append_normalized_provider_event(
    run: AgentRun,
    protocol: str,
    value,
    *,
    event_name: str = "",
    event_id: str = "",
) -> AgentEvent | None:
    """Normalize one upstream message and append it to the durable event chain."""
    from .stream_protocol import normalize_provider_event

    normalized = normalize_provider_event(protocol, value, event_name=event_name, event_id=event_id)
    if normalized is None:
        return None
    payload = dict(normalized.get("payload") or {})
    upstream = normalized.get("upstream")
    if upstream:
        payload["_upstream"] = upstream
    return append_event(run, normalized["event_type"], payload)


def heartbeat_run(run: AgentRun, *, lease_seconds: int = 60) -> AgentRun:
    now = _now()
    with transaction.atomic():
        locked = AgentRun.objects.select_for_update().get(pk=run.pk)
        if locked.status != AgentRunStatus.RUNNING:
            raise RunTransitionError("只有运行中的任务可以发送心跳")
        locked.last_heartbeat_at = now
        locked.lease_expires_at = now + timedelta(seconds=lease_seconds)
        locked.save(update_fields=["last_heartbeat_at", "lease_expires_at", "update_datetime"])
        _append_event_locked(locked, "run.heartbeat", {"lease_expires_at": locked.lease_expires_at.isoformat()})
        return locked


def cancel_run(run: AgentRun, *, reason: str = "user_cancelled") -> AgentRun:
    return transition_run(run, AgentRunStatus.INTERRUPTED, reason=reason or "user_cancelled")


def reclaim_expired_runs(*, now=None) -> int:
    now = now or _now()
    heartbeat_cutoff = now - timedelta(seconds=runtime_stale_seconds())
    candidates = AgentRun.objects.filter(status__in=(AgentRunStatus.QUEUED, AgentRunStatus.RUNNING)).filter(
        Q(deadline_at__lte=now) | Q(lease_expires_at__lte=now) | Q(last_heartbeat_at__lte=heartbeat_cutoff)
    )
    reclaimed = 0
    for run in candidates.only("id"):
        try:
            cancel_run(run, reason="timeout")
            reclaimed += 1
        except RunTransitionError:
            # 并发 worker 已完成终态时，以数据库里的终态为准。
            continue
    return reclaimed


def serialize_run(run: AgentRun) -> dict:
    now = _now()
    return {
        "run_id": str(run.run_id),
        "session_id": str(run.session.session_id) if run.session else None,
        "scene": run.scene,
        "title": run.title,
        "status": run.status,
        "route": {"code": run.route_code, "version": run.route_version},
        "provider": run.provider,
        "request_id": run.request_id,
        "trace_id": run.trace_id,
        "attempt": run.attempt,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        "deadline_at": run.deadline_at.isoformat() if run.deadline_at else None,
        "last_heartbeat_at": run.last_heartbeat_at.isoformat() if run.last_heartbeat_at else None,
        "termination_reason": run.termination_reason,
        "error_code": run.error_code,
        "result": run.result or {},
        "is_stale": run_is_stale(run, now=now),
    }


def serialize_event(event: AgentEvent) -> dict:
    return {
        "schema_version": event.schema_version,
        "event_id": str(event.event_id),
        "run_id": str(event.run.run_id),
        "seq": event.seq,
        "event_type": event.event_type,
        "status": event.run_status,
        "occurred_at": event.occurred_at.isoformat() if event.occurred_at else None,
        "payload": event.payload or {},
    }
