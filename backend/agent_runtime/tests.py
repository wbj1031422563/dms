from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from dvadmin.system.models import Users

from .models import AgentEvent, AgentRunStatus
from .services import (
    RunTransitionError,
    append_event,
    cancel_run,
    create_run,
    heartbeat_run,
    reclaim_expired_runs,
    serialize_event,
    start_run,
    transition_run,
)


class AgentRuntimeServiceTests(TestCase):
    def setUp(self):
        self.user = Users.objects.create(username="agent-runtime-user", name="运行时用户", is_active=True)

    def test_run_lifecycle_has_monotonic_events(self):
        run = create_run(owner=self.user, scene="portal.search", route_code="portal.search.v1")
        start_run(run)
        append_event(run, "output.delta", {"text": "第一段"})
        run = transition_run(run, AgentRunStatus.COMPLETED, result={"answer": "完成"})

        events = list(AgentEvent.objects.filter(run=run).order_by("seq"))
        self.assertEqual([event.seq for event in events], [1, 2, 3, 4])
        self.assertEqual([event.event_type for event in events], ["run.created", "run.running", "output.delta", "run.completed"])
        self.assertEqual(serialize_event(events[-1])["status"], "completed")
        self.assertEqual(run.result, {"answer": "完成"})

    def test_invalid_transition_and_terminal_write_are_rejected(self):
        run = create_run(owner=self.user, scene="portal.search")
        with self.assertRaises(RunTransitionError):
            transition_run(run, AgentRunStatus.COMPLETED)
        run = transition_run(run, AgentRunStatus.FAILED, error_code="PROVIDER_ERROR")
        with self.assertRaises(RunTransitionError):
            append_event(run, "output.delta", {"text": "late"})

    def test_heartbeat_and_reclaim_release_running_work(self):
        run = create_run(owner=self.user, scene="portal.search", deadline_seconds=1)
        run = start_run(run)
        run = heartbeat_run(run, lease_seconds=30)
        self.assertEqual(run.status, AgentRunStatus.RUNNING)
        run.deadline_at = timezone.now() - timedelta(seconds=1)
        run.lease_expires_at = None
        run.save(update_fields=["deadline_at", "lease_expires_at", "update_datetime"])

        self.assertEqual(reclaim_expired_runs(), 1)
        run.refresh_from_db()
        self.assertEqual(run.status, AgentRunStatus.INTERRUPTED)
        self.assertEqual(run.termination_reason, "timeout")

    def test_cancel_is_terminal_and_recorded(self):
        run = create_run(owner=self.user, scene="portal.form")
        run = cancel_run(run)
        self.assertEqual(run.status, AgentRunStatus.INTERRUPTED)
        self.assertEqual(run.termination_reason, "user_cancelled")
        self.assertEqual(AgentEvent.objects.filter(run=run, event_type="run.interrupted").count(), 1)


class AgentRuntimeApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = Users.objects.create(username="agent-runtime-api-user", name="API用户", is_active=True)
        self.other = Users.objects.create(username="agent-runtime-other", name="其他用户", is_active=True)

    def test_create_read_events_and_cancel_are_scoped(self):
        self.client.force_authenticate(user=self.user)
        created = self.client.post(
            "/api/agent-runtime/runs/",
            {"scene": "portal.search", "route_code": "portal.search.v1"},
            format="json",
        )
        self.assertEqual(created.status_code, 200, created.data)
        run_id = created.data["data"]["run_id"]
        events = self.client.get(f"/api/agent-runtime/runs/{run_id}/events/")
        self.assertEqual(events.status_code, 200)
        self.assertEqual(events.data["data"]["events"][0]["event_type"], "run.created")
        stream = self.client.get(
            f"/api/agent-runtime/runs/{run_id}/events/?stream=1",
        )
        self.assertEqual(stream.status_code, 200)
        self.assertIn("text/event-stream", stream["Content-Type"])
        self.assertIn("event: run.created", b"".join(stream.streaming_content).decode("utf-8"))
        self.assertEqual(self.client.post(f"/api/agent-runtime/runs/{run_id}/start/").status_code, 200)
        cancelled = self.client.post(f"/api/agent-runtime/runs/{run_id}/cancel/", {"reason": "用户取消"}, format="json")
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.data["data"]["status"], "interrupted")

        self.client.force_authenticate(user=self.other)
        self.assertEqual(self.client.get(f"/api/agent-runtime/runs/{run_id}/").status_code, 404)

    def test_run_api_requires_authentication(self):
        response = self.client.post("/api/agent-runtime/runs/", {"scene": "portal.search"}, format="json")
        self.assertIn(response.status_code, (401, 403))
