from datetime import timedelta
import json
from io import StringIO
from unittest.mock import ANY, patch

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from business_flow.modules.office_supplies.models import OfficeSupply, OfficeSupplyRequisition
from agent_registry.models import McpServer, McpTool, ProcessAction, ProcessActionGrant
from dvadmin.gallery.models import GalleryAlbum, GalleryImage
from dvadmin.system.models import Dept, Menu, Role, RoleMenuPermission, Users
from sso_apps.models import SsoAppCapability, SsoAppLink

from .models import AgentEvent, AgentRun, AgentRunStatus, AgentRuntimeMaintenanceAudit
from .assistant import _classify, plan_assistant_request
from .action_executor import ActionExecutionError, execute_process_action
from .planner import _planner_context
from .route_registry import build_assistant_route_catalog, find_readonly_mcp_route, suggest_navigation_routes
from .services import (
    RunTransitionError,
    append_event,
    append_normalized_provider_event,
    cancel_run,
    create_run,
    heartbeat_run,
    reclaim_expired_runs,
    run_is_stale,
    runtime_stale_seconds,
    serialize_event,
    start_run,
    transition_run,
)
from .tasks import cleanup_runtime_state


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

    def test_unknown_mcp_health_is_not_model_discoverable(self):
        server = McpServer.objects.create(
            server_code="unknown-health-tools",
            name="待检查工具",
            status="active",
            health_status="unknown",
        )
        tool = McpTool.objects.create(
            server=server,
            tool_code="read_workspace",
            name="读取工作区",
            status="enabled",
            risk_level="readonly",
            allow_agent=True,
        )

        routes = build_assistant_route_catalog(self.user)["routes"]
        route = next(item for item in routes if item.get("tool_code") == tool.tool_code)
        self.assertFalse(route["model_discoverable"])
        self.assertIsNone(find_readonly_mcp_route(self.user, route["code"]))

    def test_provider_event_is_normalized_before_persisting(self):
        run = create_run(owner=self.user, scene="provider.stream")
        start_run(run)

        event = append_normalized_provider_event(
            run,
            "sse",
            '{"content":"上游回答"}',
            event_name="delta",
            event_id="provider-1",
        )

        self.assertEqual(event.event_type, "output.delta")
        self.assertEqual(event.payload["text"], "上游回答")
        self.assertEqual(event.payload["_upstream"], {"protocol": "sse", "event_id": "provider-1"})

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

    def test_run_stale_detection_uses_lease_or_heartbeat(self):
        now = timezone.now()
        run = create_run(owner=self.user, scene="portal.search")
        self.assertFalse(run_is_stale(run, now=now, stale_seconds=60))

        run.last_heartbeat_at = now - timedelta(seconds=61)
        run.save(update_fields=["last_heartbeat_at", "update_datetime"])
        self.assertTrue(run_is_stale(run, now=now, stale_seconds=60))

        run.last_heartbeat_at = now
        run.lease_expires_at = now - timedelta(seconds=1)
        run.save(update_fields=["last_heartbeat_at", "lease_expires_at", "update_datetime"])
        self.assertTrue(run_is_stale(run, now=now, stale_seconds=60))

    def test_cleanup_agent_runtime_command_reclaims_expired_runs(self):
        run = create_run(owner=self.user, scene="portal.search", deadline_seconds=1)
        run.deadline_at = timezone.now() - timedelta(seconds=1)
        run.save(update_fields=["deadline_at", "update_datetime"])
        output = StringIO()

        call_command("cleanup_agent_runtime", stdout=output)

        run.refresh_from_db()
        self.assertEqual(run.status, AgentRunStatus.INTERRUPTED)
        self.assertEqual(json.loads(output.getvalue())["reclaimed_runs"], 1)

    def test_cleanup_agent_runtime_command_reclaims_stale_heartbeat(self):
        run = create_run(owner=self.user, scene="portal.search")
        run.last_heartbeat_at = timezone.now() - timedelta(seconds=runtime_stale_seconds() + 1)
        run.save(update_fields=["last_heartbeat_at", "update_datetime"])

        call_command("cleanup_agent_runtime", stdout=StringIO())

        run.refresh_from_db()
        self.assertEqual(run.status, AgentRunStatus.INTERRUPTED)
        self.assertEqual(run.termination_reason, "timeout")

    def test_periodic_cleanup_task_reclaims_expired_runtime_state(self):
        run = create_run(owner=self.user, scene="portal.search", deadline_seconds=1)
        run.deadline_at = timezone.now() - timedelta(seconds=1)
        run.save(update_fields=["deadline_at", "update_datetime"])

        result = cleanup_runtime_state.run()

        run.refresh_from_db()
        self.assertEqual(run.status, AgentRunStatus.INTERRUPTED)
        self.assertEqual(result["reclaimed_runs"], 1)

    def test_cancel_is_terminal_and_recorded(self):
        run = create_run(owner=self.user, scene="portal.form")
        run = cancel_run(run)
        self.assertEqual(run.status, AgentRunStatus.INTERRUPTED)
        self.assertEqual(run.termination_reason, "user_cancelled")
        self.assertEqual(AgentEvent.objects.filter(run=run, event_type="run.interrupted").count(), 1)


@override_settings(AGENT_PLANNER_ENABLED=False)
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
        self.assertEqual(stream["X-Agent-Event-Schema"], "1.0")
        self.assertEqual(stream["X-Agent-Run-Status"], "queued")
        stream_body = b"".join(stream.streaming_content).decode("utf-8")
        self.assertIn("retry: 1000", stream_body)
        self.assertIn("event: run.created", stream_body)
        resumed = self.client.get(
            f"/api/agent-runtime/runs/{run_id}/events/?stream=1",
            HTTP_LAST_EVENT_ID="1",
        )
        self.assertNotIn("event: run.created", b"".join(resumed.streaming_content).decode("utf-8"))
        self.assertEqual(self.client.post(f"/api/agent-runtime/runs/{run_id}/start/").status_code, 200)
        cancelled = self.client.post(f"/api/agent-runtime/runs/{run_id}/cancel/", {"reason": "用户取消"}, format="json")
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.data["data"]["status"], "interrupted")

        self.client.force_authenticate(user=self.other)
        self.assertEqual(self.client.get(f"/api/agent-runtime/runs/{run_id}/").status_code, 404)

    def test_agent_run_monitor_is_admin_scoped_and_can_cancel_stuck_run(self):
        admin = Users.objects.create(username="agent-runtime-admin", name="能力管理员", is_staff=True, is_active=True)
        run = create_run(owner=self.user, scene="portal.assistant", title="监控测试")

        self.client.force_authenticate(user=self.user)
        denied = self.client.get("/api/agent-runtime/runs/monitor/")
        self.assertEqual(denied.data["code"], 4000, denied.data)
        self.assertIn("管理员", str(denied.data["msg"]))

        self.client.force_authenticate(user=admin)
        monitor = self.client.get("/api/agent-runtime/runs/monitor/", {"status": "queued", "scene": "portal.assistant"})
        self.assertEqual(monitor.status_code, 200, monitor.data)
        self.assertEqual(monitor.data["data"]["items"][0]["run_id"], str(run.run_id))
        self.assertEqual(monitor.data["data"]["items"][0]["owner"]["username"], self.user.username)
        self.assertEqual(monitor.data["data"]["summary"]["active"], 1)
        self.assertEqual(monitor.data["data"]["summary"]["overdue"], 0)

        run.last_heartbeat_at = timezone.now() - timedelta(seconds=runtime_stale_seconds() + 1)
        run.save(update_fields=["last_heartbeat_at", "update_datetime"])
        stale_monitor = self.client.get("/api/agent-runtime/runs/monitor/", {"status": "queued", "scene": "portal.assistant"})
        self.assertEqual(stale_monitor.data["data"]["summary"]["stale"], 1)
        self.assertTrue(stale_monitor.data["data"]["items"][0]["is_stale"])

        cancelled = self.client.post(
            f"/api/agent-runtime/runs/{run.run_id}/admin-cancel/",
            {"reason": "admin_timeout_review"},
            format="json",
        )
        self.assertEqual(cancelled.status_code, 200, cancelled.data)
        self.assertEqual(cancelled.data["data"]["status"], AgentRunStatus.INTERRUPTED)
        self.assertEqual(cancelled.data["data"]["termination_reason"], "admin_timeout_review")

    def test_runtime_diagnostics_is_admin_only_and_does_not_probe_remote_services(self):
        admin = Users.objects.create(username="agent-runtime-diagnostics-admin", name="诊断管理员", is_staff=True, is_active=True)

        self.client.force_authenticate(user=self.user)
        denied = self.client.get("/api/agent-runtime/diagnostics/")
        self.assertEqual(denied.data["code"], 4000, denied.data)

        self.client.force_authenticate(user=admin)
        response = self.client.get("/api/agent-runtime/diagnostics/")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertIn(response.data["data"]["status"], ("healthy", "warning", "error"))
        self.assertFalse(response.data["data"]["policy"]["remote_probe_on_load"])
        self.assertFalse(response.data["data"]["policy"]["write_actions_in_diagnostics"])
        self.assertEqual(
            {item["key"] for item in response.data["data"]["checks"]},
            {"database", "runtime", "routes", "mcp", "execution-policy", "ollama"},
        )

    def test_runtime_recovery_requires_explicit_phrase_and_writes_audit(self):
        admin = Users.objects.create(username="agent-runtime-recovery-admin", name="回收管理员", is_staff=True, is_active=True)
        run = create_run(owner=self.user, scene="portal.assistant")
        run.last_heartbeat_at = timezone.now() - timedelta(seconds=runtime_stale_seconds() + 1)
        run.save(update_fields=["last_heartbeat_at", "update_datetime"])

        self.client.force_authenticate(user=self.user)
        denied = self.client.get("/api/agent-runtime/recovery/")
        self.assertEqual(denied.data["code"], 4000, denied.data)

        self.client.force_authenticate(user=admin)
        preview = self.client.get("/api/agent-runtime/recovery/")
        self.assertEqual(preview.status_code, 200, preview.data)
        self.assertEqual(preview.data["data"]["preview"]["candidates"]["agent_runs"], 1)
        self.assertTrue(preview.data["data"]["policy"]["requires_confirmation"])

        rejected = self.client.post("/api/agent-runtime/recovery/", {"confirmed": True, "confirmation_phrase": "确认"}, format="json")
        self.assertEqual(rejected.status_code, 200, rejected.data)
        self.assertEqual(rejected.data["code"], 4000, rejected.data)

        recovered = self.client.post("/api/agent-runtime/recovery/", {"confirmed": True, "confirmation_phrase": "确认回收"}, format="json")
        self.assertEqual(recovered.status_code, 200, recovered.data)
        run.refresh_from_db()
        self.assertEqual(run.status, AgentRunStatus.INTERRUPTED)
        self.assertEqual(AgentRuntimeMaintenanceAudit.objects.filter(creator=admin, status="completed").count(), 1)

    def test_agent_run_admin_events_returns_full_diagnostic_chain(self):
        admin = Users.objects.create(username="agent-runtime-events-admin", name="事件管理员", is_staff=True, is_active=True)
        run = create_run(owner=self.user, scene="portal.assistant", title="事件诊断")
        run = start_run(run)
        append_event(run, "tool.call", {"tool": "dms_task_center_list"})
        transition_run(run, AgentRunStatus.COMPLETED, result={"answer": "已完成"})

        self.client.force_authenticate(user=admin)
        response = self.client.get(f"/api/agent-runtime/runs/{run.run_id}/admin-events/")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"]["run"]["status"], AgentRunStatus.COMPLETED)
        self.assertEqual([item["event_type"] for item in response.data["data"]["events"]], ["run.created", "run.running", "tool.call", "run.completed"])
        self.assertTrue(response.data["data"]["terminal"])

    def test_trace_audit_aggregates_agent_run_by_trace_id(self):
        admin = Users.objects.create(username="agent-runtime-trace-admin", name="链路管理员", is_staff=True, is_active=True)
        run = create_run(owner=self.user, scene="portal.assistant", title="链路查询", trace_id="trace-api-test")

        self.client.force_authenticate(user=admin)
        response = self.client.get("/api/agent-runtime/audit-traces/trace-api-test/")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"]["trace_id"], "trace-api-test")
        self.assertEqual(response.data["data"]["summary"]["total"], 1)
        self.assertEqual(response.data["data"]["items"][0]["kind"], "agent_run")
        self.assertEqual(response.data["data"]["items"][0]["run_id"], str(run.run_id))

    def test_run_api_requires_authentication(self):
        response = self.client.post("/api/agent-runtime/runs/", {"scene": "portal.search"}, format="json")
        self.assertIn(response.status_code, (401, 403))

    def test_portal_assistant_creates_completed_run_and_stream_events(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "我有哪些待办"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        run_id = response.data["data"]["run_id"]
        self.assertEqual(response.data["data"]["status"], AgentRunStatus.COMPLETED)
        event_types = list(
            AgentEvent.objects.filter(run__run_id=run_id).order_by("seq").values_list("event_type", flat=True)
        )
        self.assertIn("tool.call", event_types)
        self.assertIn("output.delta", event_types)
        self.assertIn("run.completed", event_types)

    def test_portal_assistant_can_enqueue_background_run(self):
        self.client.force_authenticate(user=self.user)
        with patch("agent_runtime.tasks.execute_assistant_run.delay") as enqueue:
            response = self.client.post(
                "/api/agent-runtime/assistant/",
                {"message": "查询我的待办", "background": True},
                format="json",
            )
        self.assertEqual(response.status_code, 202, response.data)
        run_id = response.data["data"]["run_id"]
        self.assertEqual(response.data["data"]["status"], AgentRunStatus.RUNNING)
        enqueue.assert_called_once_with(run_id, self.user.id, "查询我的待办")
        self.assertFalse(AgentEvent.objects.filter(run__run_id=run_id, event_type="run.completed").exists())

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_portal_assistant_background_run_completes_in_local_eager_mode(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "你是谁", "background": True},
            format="json",
        )
        self.assertEqual(response.status_code, 202, response.data)
        run_id = response.data["data"]["run_id"]
        self.assertEqual(response.data["data"]["status"], AgentRunStatus.COMPLETED)
        self.assertTrue(AgentEvent.objects.filter(run__run_id=run_id, event_type="run.completed").exists())

    def test_portal_assistant_marks_run_failed_when_background_queue_is_unavailable(self):
        self.client.force_authenticate(user=self.user)
        with patch("agent_runtime.tasks.execute_assistant_run.delay", side_effect=RuntimeError("broker down")):
            response = self.client.post(
                "/api/agent-runtime/assistant/",
                {"message": "查询我的待办", "background": True},
                format="json",
            )
        self.assertEqual(response.status_code, 503, response.data)
        run_id = response.data["data"]["run_id"]
        self.assertEqual(response.data["data"]["status"], AgentRunStatus.FAILED)
        self.assertEqual(response.data["data"]["error_code"], "AGENT_QUEUE_UNAVAILABLE")
        self.assertTrue(AgentEvent.objects.filter(run__run_id=run_id, event_type="run.failed").exists())

    def test_portal_assistant_executes_compound_readonly_request(self):
        self.client.force_authenticate(user=self.user)
        with patch(
            "agent_runtime.assistant.build_task_center",
            return_value={"items": [{"id": 1, "title": "耗材审批", "status": "pending", "status_label": "待处理"}], "counts": {"pending": 1}},
        ) as build_tasks, patch(
            "agent_runtime.assistant._office_supply_catalog",
            return_value={
                "query": "",
                "total": 1,
                "items": [{"id": 2, "name": "中性笔", "category_label": "办公用品", "spec": "0.5", "quantity": 10, "unit": "支", "stock_status": "available", "stock_status_label": "有库存", "target": {}}],
            },
        ) as supply_catalog:
            response = self.client.post(
                "/api/agent-runtime/assistant/",
                {"message": "我有哪些待办？整理一下耗材内容"},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "compound_readonly")
        self.assertEqual([card["kind"] for card in result["cards"]], ["task", "supply"])
        build_tasks.assert_called_once_with(self.user, "pending")
        supply_catalog.assert_called_once_with(self.user, "我有哪些待办？整理一下耗材内容")
        event_types = list(AgentEvent.objects.filter(run__run_id=response.data["data"]["run_id"]).values_list("event_type", flat=True))
        self.assertEqual(event_types.count("tool.call"), 2)
        self.assertEqual(event_types.count("tool.result"), 2)

    def test_inventory_question_does_not_use_response_words_as_search_keyword(self):
        self.client.force_authenticate(user=self.user)
        with patch(
            "agent_runtime.assistant._office_supply_catalog",
            return_value={
                "query": "",
                "total": 2,
                "items": [
                    {"id": 1, "name": "中性笔", "category_label": "办公用品", "spec": "0.5", "quantity": 10, "unit": "支", "stock_status": "available", "stock_status_label": "有库存", "target": {}},
                    {"id": 2, "name": "订书钉", "category_label": "办公用品", "spec": "", "quantity": 0, "unit": "盒", "stock_status": "out_of_stock", "stock_status_label": "无库存", "target": {}},
                ],
            },
        ) as catalog:
            response = self.client.post(
                "/api/agent-runtime/assistant/",
                {"message": "查询耗材库存并告诉我哪些有库存"},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "office_supply_catalog")
        self.assertEqual(result["plan"]["parameters"]["query"], "")
        self.assertIn("有库存", result["answer"])
        catalog.assert_called_once_with(self.user, "查询耗材库存并告诉我哪些有库存")

    def test_identity_question_has_a_real_assistant_introduction(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post("/api/agent-runtime/assistant/", {"message": "你是谁"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "assistant_identity")
        self.assertIn("DMS 智能助手", result["answer"])

    def test_portal_assistant_routes_knowledge_query_to_ragflow_with_sources(self):
        self.client.force_authenticate(user=self.user)
        server = McpServer.objects.create(
            server_code="ragflow.knowledge.readonly",
            name="RAGFlow知识检索",
            transport="streamable_http",
            endpoint_url="http://ragflow.example/mcp",
            auth_mode="token",
            status="active",
            health_status="healthy",
        )
        tool = McpTool.objects.create(
            server=server,
            tool_code="ragflow_retrieval",
            name="RAGFlow知识检索",
            risk_level="readonly",
            status="enabled",
        )
        payload = {
            "chunks": [
                {
                    "chunk_id": "chunk-1",
                    "content": "耗材领用应先提交申请，并按照部门审批规则完成审批。",
                    "dataset_name": "制度库",
                    "document_name": "耗材管理制度",
                    "similarity": 0.91,
                }
            ],
            "pagination": {"total_chunks": 1},
        }
        with patch(
            "agent_runtime.assistant.call_registered_mcp_tool",
            return_value={"isError": False, "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}]},
        ) as call_tool:
            response = self.client.post(
                "/api/agent-runtime/assistant/",
                {"message": "查询知识库里的耗材领用制度"},
                format="json",
            )

        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "knowledge_query")
        self.assertEqual(result["plan"]["policy"]["decision"], "allow")
        self.assertEqual(result["cards"][0]["kind"], "knowledge_source")
        self.assertEqual(result["cards"][0]["title"], "耗材管理制度")
        self.assertEqual(result["cards"][0]["content"], "耗材领用应先提交申请，并按照部门审批规则完成审批。")
        self.assertEqual(result["cards"][0]["citation"]["rank"], 1)
        self.assertEqual(result["cards"][0]["citation"]["chunk_id"], "chunk-1")
        self.assertEqual(result["execution"]["knowledge"]["provider"], "ragflow")
        call_tool.assert_called_once_with(
            tool,
            {"question": "知识库里的耗材领用制度", "page": 1, "page_size": 6, "top_k": 64},
            user=self.user,
            from_agent=True,
            source="agent_runtime",
            run_id=ANY,
            request_id=ANY,
            trace_id=ANY,
        )
        run = AgentRun.objects.get(run_id=response.data["data"]["run_id"])
        self.assertTrue(run.trace_id)
        self.assertEqual(call_tool.call_args.kwargs["run_id"], str(run.run_id))
        self.assertEqual(call_tool.call_args.kwargs["trace_id"], run.trace_id)

    def test_portal_assistant_auto_scopes_unbounded_knowledge_query_to_visible_datasets(self):
        self.client.force_authenticate(user=self.user)
        server = McpServer.objects.create(
            server_code="ragflow.knowledge.readonly",
            name="RAGFlow知识检索",
            transport="streamable_http",
            endpoint_url="http://ragflow.example/mcp",
            auth_mode="token",
            status="active",
            health_status="healthy",
        )
        McpTool.objects.create(
            server=server,
            tool_code="ragflow_list_datasets",
            name="RAGFlow知识库目录",
            risk_level="readonly",
            status="enabled",
            allow_agent=True,
        )
        retrieval_tool = McpTool.objects.create(
            server=server,
            tool_code="ragflow_retrieval",
            name="RAGFlow知识检索",
            risk_level="readonly",
            status="enabled",
            allow_agent=True,
        )
        responses = [
            {
                "isError": False,
                "content": [{"type": "text", "text": json.dumps({"items": [{"id": "kb-1", "name": "制度库"}, {"id": "kb-2", "name": "规范库"}]}, ensure_ascii=False)}],
            },
            {
                "isError": False,
                "content": [{"type": "text", "text": json.dumps({"chunks": [{"id": "chunk-1", "content": "耗材领用需要先提交申请。"}]}, ensure_ascii=False)}],
            },
        ]
        with patch("agent_runtime.assistant.call_registered_mcp_tool", side_effect=responses) as call_tool:
            response = self.client.post(
                "/api/agent-runtime/assistant/",
                {"message": "查询知识库里的耗材领用制度"},
                format="json",
            )

        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "knowledge_query")
        self.assertEqual(result["cards"][0]["content"], "耗材领用需要先提交申请。")
        self.assertEqual(len(call_tool.call_args_list), 2)
        self.assertEqual(call_tool.call_args_list[0].args[1], {"page": 1, "page_size": 100})
        self.assertEqual(call_tool.call_args_list[1].args[0].tool_code, retrieval_tool.tool_code)
        self.assertEqual(call_tool.call_args_list[1].args[1]["dataset_ids"], ["kb-1", "kb-2"])

    def test_portal_assistant_discovers_ragflow_dataset_catalog(self):
        self.client.force_authenticate(user=self.user)
        server = McpServer.objects.create(
            server_code="ragflow.knowledge.readonly",
            name="RAGFlow知识检索",
            transport="streamable_http",
            endpoint_url="http://ragflow.example/mcp",
            auth_mode="token",
            status="active",
            health_status="healthy",
        )
        tool = McpTool.objects.create(
            server=server,
            tool_code="ragflow_list_datasets",
            name="RAGFlow知识库目录",
            risk_level="readonly",
            status="enabled",
            allow_agent=True,
        )
        with patch(
            "agent_runtime.assistant.call_registered_mcp_tool",
            return_value={
                "isError": False,
                "content": [{"type": "text", "text": json.dumps({"items": [{"id": "kb-1", "description": "耗材制度库"}, {"id": "kb-2", "description": "办公规范库"}]}, ensure_ascii=False)}],
            },
        ) as call_tool:
            response = self.client.post("/api/agent-runtime/assistant/", {"message": "查询有哪些知识库"}, format="json")

        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "knowledge_datasets")
        self.assertEqual(len(result["cards"]), 2)
        self.assertEqual(result["cards"][0]["kind"], "knowledge_dataset")
        self.assertEqual(result["cards"][0]["title"], "耗材制度库")
        call_tool.assert_called_once_with(
            tool,
            {"page": 1, "page_size": 100},
            user=self.user,
            from_agent=True,
            source="agent_runtime",
            run_id=ANY,
            request_id=ANY,
            trace_id=ANY,
        )

    def test_portal_assistant_can_scope_ragflow_retrieval_to_selected_dataset(self):
        self.client.force_authenticate(user=self.user)
        server = McpServer.objects.create(
            server_code="ragflow.knowledge.readonly",
            name="RAGFlow知识检索",
            transport="streamable_http",
            endpoint_url="http://ragflow.example/mcp",
            auth_mode="token",
            status="active",
            health_status="healthy",
        )
        tool = McpTool.objects.create(
            server=server,
            tool_code="ragflow_retrieval",
            name="RAGFlow知识检索",
            risk_level="readonly",
            status="enabled",
        )
        with patch(
            "agent_runtime.assistant.call_registered_mcp_tool",
            return_value={"isError": False, "content": [{"type": "text", "text": json.dumps({"chunks": []}, ensure_ascii=False)}]},
        ) as call_tool:
            response = self.client.post(
                "/api/agent-runtime/assistant/",
                {
                    "message": "耗材领用需要哪些规定？",
                    "knowledge_scope": {"dataset_id": "kb-1", "dataset_name": "制度库"},
                },
                format="json",
            )

        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "knowledge_query")
        self.assertEqual(result["execution"]["knowledge"]["scope"]["dataset_id"], "kb-1")
        call_tool.assert_called_once_with(
            tool,
            {"question": "耗材领用需要哪些规定？", "page": 1, "page_size": 6, "top_k": 64, "dataset_ids": ["kb-1"]},
            user=self.user,
            from_agent=True,
            source="agent_runtime",
            run_id=ANY,
            request_id=ANY,
            trace_id=ANY,
        )
        tool_results = list(
            AgentEvent.objects.filter(run__run_id=response.data["data"]["run_id"], event_type="tool.result")
            .values_list("payload", flat=True)
        )
        self.assertEqual(tool_results[0]["status"], "completed")
        self.assertIn("duration_ms", tool_results[0])

    def test_portal_assistant_lists_documents_in_selected_ragflow_dataset(self):
        self.client.force_authenticate(user=self.user)
        server = McpServer.objects.create(
            server_code="ragflow.knowledge.readonly",
            name="RAGFlow知识检索",
            transport="streamable_http",
            endpoint_url="http://ragflow.example/mcp",
            auth_mode="token",
            status="active",
            health_status="healthy",
        )
        tool = McpTool.objects.create(
            server=server,
            tool_code="ragflow_list_documents",
            name="RAGFlow文档目录",
            risk_level="readonly",
            status="enabled",
            allow_agent=True,
        )
        with patch(
            "agent_runtime.assistant.call_registered_mcp_tool",
            return_value={
                "isError": False,
                "content": [{"type": "text", "text": '{"id":"doc-1","name":"耗材管理制度.pdf","type":"pdf","run":"3","progress":100,"chunk_count":12}'}],
            },
        ) as call_tool:
            response = self.client.post(
                "/api/agent-runtime/assistant/",
                {
                    "message": "查看有哪些文档",
                    "knowledge_scope": {"dataset_id": "kb-1", "dataset_name": "制度库"},
                },
                format="json",
            )

        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "knowledge_documents")
        self.assertEqual(result["cards"][0]["kind"], "knowledge_document")
        self.assertEqual(result["cards"][0]["metadata"]["chunk_count"], 12)
        call_tool.assert_called_once_with(
            tool,
            {"dataset_id": "kb-1", "page": 1, "page_size": 100},
            user=self.user,
            from_agent=True,
            source="agent_runtime",
            run_id=ANY,
            request_id=ANY,
            trace_id=ANY,
        )

    def test_portal_assistant_previews_selected_ragflow_document_chunks(self):
        self.client.force_authenticate(user=self.user)
        server = McpServer.objects.create(
            server_code="ragflow.knowledge.readonly",
            name="RAGFlow知识检索",
            transport="streamable_http",
            endpoint_url="http://ragflow.example/mcp",
            auth_mode="token",
            status="active",
            health_status="healthy",
        )
        tool = McpTool.objects.create(
            server=server,
            tool_code="ragflow_list_document_chunks",
            name="RAGFlow文档片段预览",
            risk_level="readonly",
            status="enabled",
            allow_agent=True,
        )
        payload = {
            "document": {"id": "doc-1", "name": "耗材管理制度.pdf", "type": "pdf", "progress": 100},
            "chunks": [
                {
                    "id": "chunk-1",
                    "content": "耗材领用应先提交申请。",
                    "document_name": "耗材管理制度.pdf",
                    "positions": [1, 2],
                }
            ],
            "pagination": {"total_chunks": 12},
        }
        with patch(
            "agent_runtime.assistant.call_registered_mcp_tool",
            return_value={"isError": False, "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}]},
        ) as call_tool:
            response = self.client.post(
                "/api/agent-runtime/assistant/",
                {
                    "message": "在当前文档中搜索运营管理",
                    "knowledge_scope": {
                        "dataset_id": "kb-1",
                        "dataset_name": "制度库",
                        "document_id": "doc-1",
                        "document_name": "耗材管理制度.pdf",
                    },
                },
                format="json",
            )

        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "knowledge_document_preview")
        self.assertEqual(result["cards"][0]["kind"], "knowledge_source")
        self.assertEqual(result["cards"][0]["citation"]["document_id"], "doc-1")
        self.assertEqual(result["cards"][0]["citation"]["position"], [1, 2])
        self.assertEqual(result["execution"]["knowledge_document_preview"]["chunk_count"], 12)
        call_tool.assert_called_once_with(
            tool,
            {"dataset_id": "kb-1", "document_id": "doc-1", "page": 1, "page_size": 20, "keywords": "运营管理"},
            user=self.user,
            from_agent=True,
            source="agent_runtime",
            run_id=ANY,
            request_id=ANY,
            trace_id=ANY,
        )

    def test_portal_assistant_queries_selected_ragflow_chat_without_history_write(self):
        self.client.force_authenticate(user=self.user)
        server = McpServer.objects.create(
            server_code="ragflow.knowledge.readonly",
            name="RAGFlow知识检索",
            transport="streamable_http",
            endpoint_url="http://ragflow.example/mcp",
            auth_mode="token",
            status="active",
            health_status="healthy",
        )
        tool = McpTool.objects.create(
            server=server,
            tool_code="ragflow_chat_completion",
            name="RAGFlow对话助手问答",
            risk_level="readonly",
            status="enabled",
            allow_agent=True,
        )
        payload = {
            "chat_id": "chat-1",
            "session_id": "session-1",
            "answer": "耗材领用需要先提交申请，并完成部门审批。",
            "reference": {
                "chunks": [
                    {
                        "id": "chunk-1",
                        "content": "耗材领用需要先提交申请，并完成部门审批。",
                        "docnm_kwd": "耗材管理制度.pdf",
                        "kb_name": "制度库",
                        "positions": [[2, 1, 1, 1, 1]],
                    }
                ]
            },
        }
        with patch(
            "agent_runtime.assistant.call_registered_mcp_tool",
            return_value={"isError": False, "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}]},
        ) as call_tool:
            response = self.client.post(
                "/api/agent-runtime/assistant/",
                {
                    "message": "耗材领用需要哪些规定？",
                    "knowledge_scope": {"chat_id": "chat-1", "chat_name": "制度助手"},
                },
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "knowledge_chat_query")
        self.assertIn("耗材领用需要先提交申请", result["answer"])
        self.assertEqual(result["cards"][0]["kind"], "knowledge_source")
        self.assertEqual(result["cards"][0]["title"], "耗材管理制度.pdf")
        self.assertEqual(result["execution"]["knowledge_chat"]["chat_id"], "chat-1")
        self.assertEqual(result["execution"]["knowledge_chat"]["source_count"], 1)
        call_tool.assert_called_once_with(
            tool,
            {"chat_id": "chat-1", "question": "耗材领用需要哪些规定？", "quote": True},
            user=self.user,
            from_agent=True,
            source="agent_runtime",
            run_id=ANY,
            request_id=ANY,
            trace_id=ANY,
        )

    def test_read_only_follow_up_reuses_previous_query_context(self):
        context = {
            "last_request": {
                "message": "查询知识库里的耗材领用制度",
                "intent": "knowledge_query",
            }
        }
        plan = plan_assistant_request("详细一点", context, user=self.user)
        self.assertEqual(plan["intent"], "knowledge_query")
        self.assertEqual(plan["parameters"]["query"], "知识库里的耗材领用制度")

        replacement = plan_assistant_request("换个关键词：耗材库存", context, user=self.user)
        self.assertEqual(replacement["intent"], "knowledge_query")
        self.assertEqual(replacement["parameters"]["query"], "耗材库存")

    def test_action_catalog_exposes_only_authorized_process_actions(self):
        self.client.force_authenticate(user=self.user)
        with patch(
            "agent_runtime.assistant.build_agent_action_catalog",
            return_value={
                "query": "",
                "total": 1,
                "actions": [{
                    "action_code": "office_supply.requisition.start",
                    "name": "发起耗材领用",
                    "system_code": "office_supply",
                    "flow_code": "requisition",
                    "action_kind": "start",
                    "risk_level": "confirm",
                    "executor_type": "domain_service",
                    "description": "进入耗材领用填报",
                }],
            },
        ) as catalog:
            response = self.client.post("/api/agent-runtime/assistant/", {"message": "我能发起哪些流程"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "action_catalog")
        self.assertEqual(result["cards"][0]["action_code"], "office_supply.requisition.start")
        self.assertIn("office_supply.requisition.start", result["cards"][0]["prompt"])
        catalog.assert_called_once_with(self.user, query="")

    @override_settings(AGENT_PLANNER_ENABLED=False)
    def test_registered_action_code_generates_generic_safe_plan(self):
        action = ProcessAction.objects.create(
            action_code="vehicle.request.create",
            name="创建用车申请",
            scene="vehicle",
            system_code="vehicle",
            action_kind="start",
            status="published",
            risk_level="confirm",
            allow_agent=True,
            input_schema={"type": "object", "required": ["vehicle_id"], "properties": {"vehicle_id": {"type": "integer", "title": "车辆 ID"}}},
        )
        ProcessActionGrant.objects.create(action=action, subject_type="all", subject_key="*", effect="allow")
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "生成创建用车申请的安全执行计划（动作编码：vehicle.request.create）"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "safety_plan")
        self.assertEqual(result["action_plan"]["action_code"], "vehicle.request.create")
        self.assertEqual(result["action_plan"]["title"], "创建用车申请")
        self.assertEqual(result["action_plan"]["input_schema"]["required"], ["vehicle_id"])
        self.assertIn("预检已登记的执行适配器", result["answer"])

    def test_portal_assistant_search_uses_permission_scoped_service(self):
        self.client.force_authenticate(user=self.user)
        with patch(
            "agent_runtime.assistant.search_workspace",
            return_value={
                "apps": [{"id": 1, "name": "耗材系统", "system_code": "office_supply", "url": "secret"}],
                "bulletins": [],
            },
        ):
            response = self.client.post(
                "/api/agent-runtime/assistant/",
                {"message": "找耗材相关系统"},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "portal_search")
        self.assertEqual(result["cards"][0]["url"], "secret")

    def test_portal_assistant_resolves_registered_page_navigation(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "打开任务中心"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "navigation")
        self.assertEqual(result["cards"][0]["kind"], "navigation")
        self.assertEqual(result["cards"][0]["target"], {"path": "/task-center", "title": "任务中心"})
        self.assertEqual(result["policy"]["decision"], "allow")
        self.assertIn("dms_internal_navigation", [step["tool"] for step in result["plan"]["steps"]])

    def test_portal_assistant_discovers_new_authorized_menu_navigation(self):
        role = Role.objects.create(name="动态菜单角色", key="dynamic-menu-role")
        self.user.role.add(role)
        menu = Menu.objects.create(name="知识门户", web_path="/knowledge_hub", component="/knowledge/index")
        RoleMenuPermission.objects.create(role=role, menu=menu)
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "打开知识门户"},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "navigation")
        self.assertEqual(result["cards"][0]["target"]["path"], "/knowledge_hub")

    def test_portal_assistant_normalizes_menu_query_and_shortens_navigation_alias(self):
        role = Role.objects.create(name="菜单别名角色", key="menu-alias-role")
        self.user.role.add(role)
        menu = Menu.objects.create(
            name="通知公告管理",
            web_path="notice-center?tab=unread",
            component="/notice/index",
            visible=False,
        )
        RoleMenuPermission.objects.create(role=role, menu=menu)
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "打开通知公告"},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "navigation")
        self.assertEqual(
            result["cards"][0]["target"],
            {
                "path": "/notice-center",
                "query": {"tab": "unread"},
                "title": "通知公告管理",
                "source": "portal_menu",
                "authorized": True,
            },
        )

    def test_model_navigation_proposal_is_resolved_against_user_route_catalog(self):
        role = Role.objects.create(name="模型导航角色", key="model-navigation-role")
        self.user.role.add(role)
        menu = Menu.objects.create(name="知识门户", web_path="/knowledge_hub", component="/knowledge/index")
        RoleMenuPermission.objects.create(role=role, menu=menu)

        proposal = {
            "status": "ok",
            "mode": "hybrid",
            "confidence": 0.94,
            "intent": "navigation",
            "tool_code": "",
            "tool_arguments": {},
            "route_code": f"navigation.menu.{menu.id}",
        }
        with patch("agent_runtime.planner.plan_portal_intent", return_value=proposal):
            plan = plan_assistant_request("带我看看这个入口", {}, self.user)

        self.assertEqual(plan["intent"], "navigation")
        self.assertEqual(plan["parameters"]["target"]["path"], "/knowledge_hub")
        self.assertTrue(plan["parameters"]["target"]["authorized"])

    def test_portal_assistant_resolves_gallery_and_restored_navigation_aliases(self):
        self.client.force_authenticate(user=self.user)
        cases = (
            ("打开图库", "/gallery"),
            ("打开照片库", "/gallery"),
            ("进入图片中心", "/gallery"),
            ("当前页面是‘首页’，路由为 /home。用户问题：打开图库", "/gallery"),
            ("跳转到图库中心", "/gallery"),
            ("打开渲库", "/gallery"),
            ("打开日常提示", "/daily_tips/center"),
            ("进入公告中心", "/inform_notic/informNoticManage"),
            ("打开通知公告管理", "/inform_notic/informNoticManage"),
            ("打开应用列表", "/home"),
        )
        for message, expected_path in cases:
            response = self.client.post(
                "/api/agent-runtime/assistant/",
                {"message": message},
                format="json",
            )
            self.assertEqual(response.status_code, 200, response.data)
            result = response.data["data"]["result"]
            self.assertEqual(result["intent"], "navigation")
            self.assertEqual(result["policy"]["decision"], "allow")
            self.assertEqual(result["cards"][0]["target"]["path"], expected_path)
            self.assertIn("dms_internal_navigation", [step["tool"] for step in result["plan"]["steps"]])

    def test_portal_assistant_resolves_return_home_navigation(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "返回首页"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "navigation")
        self.assertEqual(result["cards"][0]["target"]["path"], "/home")

    def test_portal_assistant_discovers_authorized_catalog_navigation(self):
        role = Role.objects.create(name="日志目录角色", key="log-catalog-role")
        self.user.role.add(role)
        menu = Menu.objects.create(
            name="日志管理",
            web_path="/log",
            component="",
            is_catalog=True,
        )
        RoleMenuPermission.objects.create(role=role, menu=menu)
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "打开日志管理"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "navigation")
        self.assertEqual(result["cards"][0]["target"]["path"], "/log")

    def test_unknown_navigation_returns_explainable_fallback(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "打开不存在的测试页面"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "navigation")
        self.assertIn("没有找到可以打开的内部页面", result["answer"])

    def test_unknown_navigation_returns_authorized_fuzzy_suggestions(self):
        role = Role.objects.create(name="平台协同角色", key="platform-collaboration-role")
        self.user.role.add(role)
        menu = Menu.objects.create(name="平台协同管理", web_path="/platform_collaboration", component="/platform/index")
        RoleMenuPermission.objects.create(role=role, menu=menu)
        suggestions = suggest_navigation_routes(self.user, "打开平台协作")
        self.assertEqual(suggestions[0]["target"]["path"], "/platform_collaboration")
        self.assertTrue(suggestions[0]["target"]["authorized"])

        self.client.force_authenticate(user=self.user)
        response = self.client.post("/api/agent-runtime/assistant/", {"message": "打开平台协作"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "navigation")
        self.assertEqual(result["cards"][0]["kind"], "navigation_suggestion")
        self.assertEqual(result["cards"][0]["target"]["path"], "/platform_collaboration")

    def test_answer_phrase_is_not_misclassified_as_navigation(self):
        self.assertNotEqual(_classify("回答我的问题", user=self.user), "navigation")

    def test_planner_context_exposes_safe_route_semantics_to_model(self):
        context = _planner_context(
            {
                "available_routes": [
                    {
                        "code": "navigation.menu.1",
                        "intent": "navigation",
                        "title": "图片图库",
                        "description": "打开已授权门户页面：图片图库。",
                        "risk_level": "readonly",
                        "executor_type": "navigation",
                        "route_code": "/gallery",
                        "aliases": ["图库", "照片库", "图片中心"],
                        "target": {"path": "/gallery", "authorized": True},
                        "input_schema": {},
                    }
                ]
            }
        )
        route = context["available_routes"][0]
        self.assertEqual(route["route_code"], "/gallery")
        self.assertEqual(route["aliases"], ["图库", "照片库", "图片中心"])
        self.assertEqual(route["target"], {"path": "/gallery", "authorized": True})

    def test_portal_assistant_searches_public_gallery_and_builds_safe_album_target(self):
        self.client.force_authenticate(user=self.user)
        album = GalleryAlbum.objects.create(
            name="小麦机展示",
            slug="wheat-machine-showcase",
            description="小麦机产品图片",
            is_public=True,
            status=True,
        )
        image = GalleryImage.objects.create(
            album=album,
            title="小麦机田间作业",
            caption="小麦机作业照片",
            tags="小麦机,田间",
            machine_type="小麦机",
            scene="田间作业",
        )

        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "找到图库中小麦机照片"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "gallery_search")
        self.assertEqual(result["execution"]["gallery_search"]["query"], "小麦机")
        self.assertTrue(any(card["id"] == str(image.id) and card["kind"] == "gallery_image" for card in result["cards"]))

        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "打开图库里面小麦机相册"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "gallery_search")
        self.assertEqual(result["cards"][0]["kind"], "navigation")
        self.assertEqual(result["cards"][0]["target"]["path"], "/gallery")
        self.assertEqual(result["cards"][0]["target"]["query"]["album_id"], str(album.id))

    def test_portal_assistant_returns_current_department(self):
        self.client.force_authenticate(user=self.user)
        dept = Dept.objects.create(name="研发部", key="agent-runtime-dept")
        self.user.dept = dept
        self.user.save(update_fields=["dept"])
        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "查看我属于哪个部门"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "profile")
        self.assertIn("研发部", result["answer"])
        self.assertEqual(result["cards"][0]["dept_name"], "研发部")

    def test_portal_assistant_routes_flow_phrasing_to_controlled_start(self):
        self.client.force_authenticate(user=self.user)
        for message in ("创建一个耗材流程", "发起耗材领用", "提交耗材申请"):
            response = self.client.post(
                "/api/agent-runtime/assistant/",
                {"message": message},
                format="json",
            )
            self.assertEqual(response.status_code, 200, response.data)
            self.assertEqual(response.data["data"]["result"]["intent"], "flow_start", message)
            self.assertEqual(response.data["data"]["result"]["action_plan"]["action_code"], "office_supply.requisition.start")

    def test_portal_assistant_routes_unified_login_question_to_source_registry(self):
        self.client.force_authenticate(user=self.user)
        with patch(
            "agent_runtime.assistant.build_source_registry",
            return_value={"sources": [{"source_code": "iam", "name": "统一身份", "capabilities": [{"code": "sso", "status": "ready"}]}]},
        ):
            response = self.client.post(
                "/api/agent-runtime/assistant/",
                {"message": "哪些系统支持统一登录？"},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"]["result"]["intent"], "source_registry")

    def test_portal_assistant_reads_initiated_tasks_without_mutation(self):
        self.client.force_authenticate(user=self.user)
        with patch(
            "agent_runtime.assistant.build_task_center",
            return_value={"items": [], "counts": {"pending": 0, "initiated": 2, "completed": 0}},
        ) as build_tasks:
            response = self.client.post(
                "/api/agent-runtime/assistant/",
                {"message": "我发起的流程有哪些？"},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        build_tasks.assert_called_once_with(self.user, "initiated")
        self.assertEqual(response.data["data"]["result"]["tab"], "initiated")

    def test_portal_assistant_plans_broad_bulletin_query(self):
        self.client.force_authenticate(user=self.user)
        with patch(
            "agent_runtime.assistant.browse_workspace",
            return_value={"apps": [], "bulletins": [{"id": 1, "title": "研发公告", "publish_at": timezone.now()}]},
        ) as browse:
            response = self.client.post(
                "/api/agent-runtime/assistant/",
                {"message": "查询门户里面有哪些公告"},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        browse.assert_called_once_with(self.user, "bulletins")
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "portal_search")
        self.assertEqual(result["plan"]["parameters"], {"scope": "bulletins", "query": ""})
        self.assertIsInstance(result["cards"][0]["publish_at"], str)
        self.assertIn("plan.created", AgentEvent.objects.filter(run__run_id=response.data["data"]["run_id"]).values_list("event_type", flat=True))

    def test_portal_assistant_normalizes_application_search_query(self):
        self.client.force_authenticate(user=self.user)
        with patch(
            "agent_runtime.assistant.search_workspace",
            return_value={"apps": [], "bulletins": []},
        ) as search:
            response = self.client.post(
                "/api/agent-runtime/assistant/",
                {"message": "找耗材相关系统"},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        search.assert_called_once_with(self.user, "耗材")

    def test_portal_assistant_explains_capability_scope(self):
        self.client.force_authenticate(user=self.user)
        with patch(
            "agent_runtime.assistant.build_source_registry",
            return_value={"sources": []},
        ):
            response = self.client.post(
                "/api/agent-runtime/assistant/",
                {"message": "查询我的权限能够执行哪些内容"},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"]["result"]["intent"], "capability")
        self.assertIn("确认提交耗材申请", response.data["data"]["result"]["answer"])

    def test_portal_assistant_runs_capability_probe_without_external_side_effects(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "探测当前 Agent 能力"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "capability_probe")
        self.assertEqual(result["policy"]["decision"], "allow")
        self.assertEqual(result["capability_probe"]["mode"], "dry_run")
        self.assertEqual(result["capability_probe"]["simulation"]["writes"], 0)
        self.assertEqual(result["capability_probe"]["simulation"]["external_requests"], 0)
        capability_codes = {item["code"] for item in result["capability_probe"]["capabilities"]}
        self.assertIn("planning.office_supply_submit", capability_codes)
        event_types = list(
            AgentEvent.objects.filter(run__run_id=response.data["data"]["run_id"])
            .order_by("seq")
            .values_list("event_type", flat=True)
        )
        self.assertIn("tool.call", event_types)
        self.assertIn("tool.result", event_types)
        self.assertNotIn("policy.blocked", event_types)

    def test_capability_probe_endpoint_is_read_only(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/agent-runtime/capability-probe/",
            {"query": "四层 Agent 能力"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        data = response.data["data"]
        self.assertEqual(data["mode"], "dry_run")
        self.assertEqual(data["simulation"]["tools_called"], 0)
        self.assertGreaterEqual(len(data["layers"]), 4)

    def test_route_catalog_discovers_authorized_actions_and_readonly_mcp_without_secrets(self):
        server = McpServer.objects.create(
            server_code="route-tools",
            name="路由工具服务",
            endpoint_url="https://secret.example/mcp",
            status="active",
            health_status="healthy",
        )
        tool = McpTool.objects.create(
            server=server,
            tool_code="read_workspace",
            name="读取工作区",
            risk_level="readonly",
            allow_agent=True,
            status="enabled",
            input_schema={"type": "object", "properties": {"query": {"type": "string", "default": "secret-example"}}},
        )
        action = ProcessAction.objects.create(
            action_code="workspace.query",
            name="工作区查询",
            scene="workspace",
            system_code="portal",
            action_kind="query",
            status="published",
            risk_level="readonly",
            allow_agent=True,
        )
        ProcessActionGrant.objects.create(action=action, subject_type="all", subject_key="*", effect="allow")
        self.client.force_authenticate(user=self.user)

        response = self.client.get("/api/agent-runtime/routes/")

        self.assertEqual(response.status_code, 200, response.data)
        routes = response.data["data"]["routes"]
        codes = {item["code"] for item in routes}
        self.assertIn("portal.task_center.read", codes)
        self.assertIn("process_action.workspace.query", codes)
        self.assertIn("mcp.readonly.route-tools.read_workspace", codes)
        self.assertNotIn("endpoint_url", str(response.data))
        self.assertNotIn("secret.example", str(response.data))
        self.assertNotIn("secret-example", str(response.data))

    @override_settings(AGENT_PLANNER_ENABLED=True, AGENT_PLANNER_MODE="hybrid")
    @patch("agent_runtime.assistant.call_registered_mcp_tool")
    @patch("agent_runtime.assistant.select_intent")
    def test_model_can_execute_a_discovered_readonly_mcp_route(self, select_intent, call_tool):
        server = McpServer.objects.create(server_code="dynamic.tools", name="动态工具", status="active", health_status="healthy")
        McpTool.objects.create(
            server=server,
            tool_code="read_status",
            name="读取状态",
            risk_level="readonly",
            allow_agent=True,
            status="enabled",
            input_schema={"type": "object", "properties": {"query": {"type": "string"}}},
        )
        select_intent.return_value = (
            "mcp_readonly_query",
            {
                "status": "ok",
                "intent": "mcp_readonly_query",
                "confidence": 0.94,
                "tool_code": "mcp.readonly.dynamic.tools.read_status",
                "tool_arguments": {"query": "当前状态"},
                "intent_source": "model",
            },
        )
        call_tool.return_value = {"content": [{"type": "text", "text": "状态正常"}]}
        planned = plan_assistant_request("查询当前状态", {}, user=self.user)
        self.assertEqual(planned["intent"], "mcp_readonly_query", planned)
        self.client.force_authenticate(user=self.user)

        response = self.client.post("/api/agent-runtime/assistant/", {"message": "查询当前状态"}, format="json")

        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result.get("intent"), "mcp_readonly_query", response.data)
        self.assertEqual(result["cards"][0]["content"], "状态正常")
        call_tool.assert_called_once()

    @patch("agent_runtime.assistant.call_readonly_capability")
    @patch("agent_runtime.assistant.select_intent")
    def test_assistant_executes_a_discovered_readonly_subsystem_api_route(self, select_intent, call_api):
        app = SsoAppLink.objects.create(
            name="物资系统",
            system_code="material-system",
            url="https://material.example/",
            api_base_url="https://material.example/api",
            api_status="available",
        )
        capability = SsoAppCapability.objects.create(
            app=app,
            code="material.inventory.search",
            name="库存查询",
            description="按名称查询耗材库存",
            path="/api/materials/inventory",
            input_schema={"keyword": {"type": "string"}},
            review_status="approved",
            is_enabled=True,
        )
        route_code = f"subsystem.api.{capability.code}"
        select_intent.return_value = (
            "subsystem_api_query",
            {
                "status": "ok",
                "intent": "subsystem_api_query",
                "confidence": 0.96,
                "route_code": route_code,
                "tool_arguments": {"keyword": "桌面台笔"},
                "intent_source": "model",
            },
        )
        call_api.return_value = {
            "capability_code": capability.code,
            "system_code": app.system_code,
            "status_code": 200,
            "data": {"items": [{"name": "桌面台笔", "quantity": 10}]},
        }
        planned = plan_assistant_request("查询物资系统中的桌面台笔", {}, user=self.user)
        self.assertEqual(planned["intent"], "subsystem_api_query", planned)
        self.assertEqual(planned["parameters"]["route_code"], route_code)

        self.client.force_authenticate(user=self.user)
        response = self.client.post("/api/agent-runtime/assistant/", {"message": "查询物资系统中的桌面台笔"}, format="json")

        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result.get("intent"), "subsystem_api_query", response.data)
        self.assertEqual(result["cards"][0]["data"]["items"][0]["quantity"], 10)
        call_api.assert_called_once_with(
            self.user,
            capability.code,
            {"keyword": "桌面台笔"},
            run_id=ANY,
            request_id=ANY,
            trace_id=ANY,
            source="agent_runtime",
        )

    @override_settings(AGENT_PLANNER_ENABLED=False)
    @patch("agent_runtime.assistant.call_registered_mcp_tool")
    def test_page_structure_request_uses_discovered_playwright_mcp(self, call_tool):
        server = McpServer.objects.create(
            server_code="page.playwright",
            name="Playwright 页面识别 MCP",
            status="active",
            health_status="healthy",
        )
        McpTool.objects.create(
            server=server,
            tool_code="browser_snapshot",
            name="页面结构快照",
            risk_level="readonly",
            allow_agent=True,
            status="enabled",
            input_schema={"type": "object", "properties": {}},
        )
        call_tool.return_value = {"content": [{"type": "text", "text": "页面包含图库入口和工作台模块"}]}

        planned = plan_assistant_request("查看当前页面结构", {}, user=self.user)

        self.assertEqual(planned["intent"], "mcp_readonly_query", planned)
        self.assertEqual(planned["parameters"]["route_code"], "mcp.readonly.page.playwright.browser_snapshot")
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {
                "message": "查看当前页面结构",
                "page_context": {
                    "path": "/home",
                    "title": "首页",
                    "text": "工作台 图库入口 任务中心",
                    "interactive": [{"role": "button", "name": "打开图库"}],
                },
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result.get("intent"), "mcp_readonly_query", response.data)
        self.assertIn("当前门户页面上下文", result["cards"][0]["content"])
        self.assertIn("工作台 图库入口 任务中心", result["cards"][0]["content"])
        self.assertIn("页面包含图库入口和工作台模块", result["cards"][0]["content"])
        call_tool.assert_called_once()

    @override_settings(AGENT_PLANNER_ENABLED=False)
    def test_page_button_command_returns_safe_control_reference(self):
        page_context = {
            "path": "/office_supply_catalog",
            "title": "办公耗材台账",
            "text": "耗材目录 查询 添加",
            "interactive": [
                {"key": "control-0", "index": 0, "role": "button", "name": "查询", "disabled": False},
            ],
        }
        planned = plan_assistant_request("点击查询按钮", {"page_context": page_context}, user=self.user)

        self.assertEqual(planned["intent"], "page_control", planned)
        self.assertEqual(planned["policy"]["decision"], "allow")
        self.assertEqual(planned["parameters"]["page_control"]["key"], "control-0")
        self.assertEqual(planned["steps"][0]["tool"], "dms_page_control")

        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "点击查询按钮", "page_context": page_context},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result.get("intent"), "page_control")
        self.assertEqual(result["cards"][0]["status"], "ready")
        self.assertEqual(result["cards"][0]["control_key"], "control-0")

    @override_settings(AGENT_PLANNER_ENABLED=False)
    def test_page_button_command_blocks_risky_control(self):
        page_context = {
            "path": "/office_supply_requisition",
            "title": "耗材申请",
            "interactive": [{"key": "control-0", "index": 0, "role": "button", "name": "提交", "disabled": False}],
        }
        planned = plan_assistant_request("点击提交按钮", {"page_context": page_context}, user=self.user)

        self.assertEqual(planned["intent"], "page_control", planned)
        self.assertEqual(planned["policy"]["decision"], "preview_only")
        self.assertTrue(planned["policy"]["requires_confirmation"])

    @override_settings(AGENT_PLANNER_ENABLED=False)
    def test_page_capability_request_returns_controls_and_permission_scoped_routes(self):
        page_context = {
            "path": "/office_supply_catalog",
            "title": "办公耗材台账",
            "text": "耗材目录 查询 添加",
            "interactive": [
                {"key": "control-0", "index": 0, "role": "button", "name": "查询", "disabled": False},
                {"key": "control-1", "index": 1, "role": "button", "name": "删除", "disabled": False},
            ],
        }
        planned = plan_assistant_request("当前页面能做什么", {"page_context": page_context}, user=self.user)
        self.assertEqual(planned["intent"], "page_capability", planned)
        self.assertEqual(planned["policy"]["decision"], "allow")
        self.assertEqual(planned["steps"][0]["tool"], "dms_page_capability_catalog")

        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "当前页面能做什么", "page_context": page_context},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "page_capability")
        self.assertEqual(result["cards"][0]["kind"], "page_capability")
        self.assertEqual(result["cards"][0]["controls"][1]["risk_level"], "confirm")
        self.assertTrue(any(item["intent"] == "office_supply_catalog" for item in result["cards"][0]["routes"]))
        self.assertTrue(any(item["prompt"] == "查询当前耗材库存" for item in result["cards"][0]["routes"]))
        self.assertTrue(any(item["prompt"] == "查看当前页面数据" for item in result["cards"][0]["routes"]))

    @override_settings(AGENT_PLANNER_ENABLED=True, AGENT_PLANNER_MODE="hybrid", AGENT_EXECUTION_MODE="strict")
    @patch("agent_runtime.assistant.select_intent")
    def test_model_action_arguments_are_carried_into_the_verified_plan(self, select_intent):
        action = ProcessAction.objects.create(
            action_code="vehicle.request.create",
            name="创建用车申请",
            scene="vehicle",
            system_code="vehicle",
            action_kind="start",
            status="published",
            risk_level="confirm",
            allow_agent=True,
            input_schema={"type": "object", "required": ["vehicle_id"], "properties": {"vehicle_id": {"type": "integer"}}},
        )
        ProcessActionGrant.objects.create(action=action, subject_type="all", subject_key="*", effect="allow")
        select_intent.return_value = (
            "process_action_execute",
            {
                "status": "ok",
                "intent": "process_action_execute",
                "confidence": 0.92,
                "tool_code": "dms_process_action_execute",
                "tool_arguments": {"vehicle_id": 42},
                "action_code": "vehicle.request.create",
                "intent_source": "model_authorized_action",
            },
        )

        plan = plan_assistant_request("帮我创建用车申请", {}, user=self.user)

        self.assertEqual(plan["intent"], "process_action_execute")
        self.assertEqual(plan["parameters"]["action_input"], {"vehicle_id": 42})
        self.assertEqual(plan["policy"]["decision"], "preview_only")

    @override_settings(AGENT_PLANNER_ENABLED=True, AGENT_PLANNER_MODE="hybrid", AGENT_EXECUTION_MODE="assisted")
    @patch("agent_runtime.assistant.select_intent")
    def test_assisted_mode_auto_continues_authorized_low_risk_action(self, select_intent):
        action = ProcessAction.objects.create(
            action_code="vehicle.request.assisted",
            name="创建低风险用车草稿",
            scene="vehicle",
            system_code="vehicle",
            action_kind="start",
            status="published",
            risk_level="confirm",
            allow_agent=True,
            input_schema={"type": "object", "required": ["vehicle_id"], "properties": {"vehicle_id": {"type": "integer"}}},
        )
        ProcessActionGrant.objects.create(action=action, subject_type="all", subject_key="*", effect="allow")
        select_intent.return_value = (
            "process_action_execute",
            {
                "status": "ok",
                "intent": "process_action_execute",
                "confidence": 0.92,
                "tool_code": "dms_process_action_execute",
                "tool_arguments": {"vehicle_id": 42},
                "action_code": action.action_code,
                "intent_source": "model_authorized_action",
            },
        )

        plan = plan_assistant_request("帮我创建用车草稿", {}, user=self.user)

        self.assertEqual(plan["policy"]["decision"], "allow")
        self.assertFalse(plan["policy"]["requires_confirmation"])
        self.assertIn("辅助执行", plan["policy"]["reason"])

    @override_settings(AGENT_PLANNER_ENABLED=True, AGENT_PLANNER_MODE="hybrid", AGENT_EXECUTION_MODE="assisted")
    @patch("agent_runtime.assistant.select_intent")
    def test_action_policy_can_keep_confirmation_in_assisted_mode(self, select_intent):
        action = ProcessAction.objects.create(
            action_code="vehicle.request.confirmed",
            name="创建必须确认的用车申请",
            scene="vehicle",
            system_code="vehicle",
            action_kind="start",
            status="published",
            risk_level="confirm",
            allow_agent=True,
            authorization_policy={"allow_auto_execute": False},
            input_schema={"type": "object", "required": ["vehicle_id"], "properties": {"vehicle_id": {"type": "integer"}}},
        )
        ProcessActionGrant.objects.create(action=action, subject_type="all", subject_key="*", effect="allow")
        select_intent.return_value = (
            "process_action_execute",
            {
                "status": "ok",
                "intent": "process_action_execute",
                "confidence": 0.92,
                "tool_code": "dms_process_action_execute",
                "tool_arguments": {"vehicle_id": 42},
                "action_code": action.action_code,
                "intent_source": "model_authorized_action",
            },
        )

        plan = plan_assistant_request("帮我创建用车申请", {}, user=self.user)

        self.assertEqual(plan["policy"]["decision"], "preview_only")
        self.assertTrue(plan["policy"]["requires_confirmation"])
        self.assertIn("确认", plan["policy"]["reason"])

    @override_settings(AGENT_EXECUTION_MODE="experimental")
    def test_action_policy_blocks_experimental_confirmation_bypass(self):
        action = ProcessAction.objects.create(
            action_code="vehicle.request.no_bypass",
            name="实验模式仍需确认的用车申请",
            scene="vehicle",
            system_code="vehicle",
            action_kind="start",
            status="published",
            risk_level="confirm",
            allow_agent=True,
            executor_ref="agent_runtime.assistant.flow_start",
            authorization_policy={"requires_explicit_confirmation": True},
            input_schema={"type": "object", "required": ["vehicle_id"], "properties": {"vehicle_id": {"type": "integer"}}},
        )
        ProcessActionGrant.objects.create(action=action, subject_type="all", subject_key="*", effect="allow")

        with self.assertRaises(ActionExecutionError) as context:
            execute_process_action(self.user, action.action_code, {"vehicle_id": 42})

        self.assertEqual(context.exception.code, "ACTION_CONFIRMATION_REQUIRED")

    def test_portal_assistant_reads_real_office_supply_catalog_rows(self):
        self.client.force_authenticate(user=self.user)
        OfficeSupply.objects.create(
            category="office",
            name="测试签字笔",
            brand="DMS",
            spec="0.5mm",
            quantity=12,
            safety_stock=5,
            unit="支",
        )
        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "查询耗材库存里的签字笔"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "office_supply_catalog")
        self.assertEqual(result["cards"][0]["title"], "测试签字笔")
        self.assertEqual(result["cards"][0]["quantity"], 12)
        self.assertEqual(result["cards"][0]["stock_status"], "available")

    @override_settings(AGENT_PLANNER_ENABLED=False)
    def test_page_assistant_answers_quantity_from_current_supply_page(self):
        self.client.force_authenticate(user=self.user)
        OfficeSupply.objects.create(category="office", name="桌面台笔", brand="DMS", quantity=10, unit="支")
        message = "当前页面是“办公耗材台账”，路由为 /office_supply_catalog。用户问题：还有多少根桌面台笔"
        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {
                "message": message,
                "page_context": {
                    "path": "/office_supply_catalog",
                    "title": "办公耗材台账",
                    "text": "桌面台笔 当前库存 10 支",
                    "interactive": [],
                },
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "office_supply_catalog")
        self.assertIn("桌面台笔", result["answer"])
        self.assertIn("10 支", result["answer"])
        self.assertEqual(result["cards"][0]["quantity"], 10)

    @override_settings(AGENT_PLANNER_ENABLED=False)
    def test_page_assistant_queries_visible_table_as_generic_fallback(self):
        self.client.force_authenticate(user=self.user)
        message = "当前页面是“测试列表”，路由为 /demo。用户问题：当前表格有几条启用记录"
        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {
                "message": message,
                "page_context": {
                    "path": "/demo",
                    "title": "测试列表",
                    "text": "名称 状态 A 启用 B 停用",
                    "tables": [{"key": "table-0", "headers": ["名称", "状态"], "rows": [["A", "启用"], ["B", "停用"]]}],
                    "interactive": [],
                },
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "page_context_query")
        self.assertIn("1 条匹配记录", result["answer"])
        self.assertIn("A", result["answer"])
        self.assertEqual(result["cards"][0]["kind"], "page_data")

    def test_portal_assistant_reads_only_current_users_requisition_rows(self):
        self.client.force_authenticate(user=self.user)
        OfficeSupply.objects.create(category="office", name="测试便签", quantity=20, unit="本")
        OfficeSupplyRequisition.objects.create(
            requisition_no="TEST-AGENT-OWN",
            applicant=self.user,
            creator=self.user,
            purpose="测试只读查询",
        )
        other = Users.objects.create(username="agent-runtime-requisition-other", name="其他申请人", is_active=True)
        OfficeSupplyRequisition.objects.create(
            requisition_no="TEST-AGENT-OTHER",
            applicant=other,
            creator=other,
            purpose="不应返回",
        )
        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "查看我的耗材申请记录"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "office_supply_requisitions")
        titles = {card["title"] for card in result["cards"]}
        self.assertEqual(titles, {"TEST-AGENT-OWN"})

    @override_settings(AGENT_LOW_RISK_AUTO_EXECUTE=True)
    def test_portal_assistant_enters_authorized_low_risk_flow(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "帮我发起耗材领用申请"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        run_id = response.data["data"]["run_id"]
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "flow_start")
        self.assertEqual(result["policy"]["risk_level"], "confirm")
        self.assertEqual(result["policy"]["decision"], "allow")
        self.assertFalse(result["blocked"])
        self.assertEqual(result["session_state"], "collecting_form")
        event_types = list(AgentEvent.objects.filter(run__run_id=run_id).values_list("event_type", flat=True))
        self.assertIn("policy.evaluated", event_types)
        self.assertIn("tool.call", event_types)
        self.assertNotIn("policy.blocked", event_types)

    def test_portal_assistant_requires_start_action_grant_before_entering_flow(self):
        self.client.force_authenticate(user=self.user)
        ProcessActionGrant.objects.filter(action__action_code="office_supply.requisition.start").update(status="disabled")
        first = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "帮我发起耗材领用申请"},
            format="json",
        )
        self.assertEqual(first.status_code, 200, first.data)
        session_id = first.data["data"]["session_id"]
        self.assertFalse(first.data["data"]["result"]["action_authorization"]["allowed"])

        confirm = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "确认", "session_id": session_id},
            format="json",
        )
        self.assertEqual(confirm.status_code, 200, confirm.data)
        result = confirm.data["data"]["result"]
        self.assertTrue(result["blocked"])
        self.assertFalse(result["action_authorization"]["allowed"])
        self.assertIn("没有创建草稿", result["answer"])

    def test_portal_assistant_requires_draft_action_grant_before_saving(self):
        self.client.force_authenticate(user=self.user)
        OfficeSupply.objects.create(category="office", name="动作授权测试纸", quantity=100, unit="包")
        first = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "帮我发起耗材领用申请"},
            format="json",
        )
        session_id = first.data["data"]["session_id"]
        self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "确认", "session_id": session_id},
            format="json",
        )
        details = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "耗材：动作授权测试纸；数量：1；用途：授权测试", "session_id": session_id},
            format="json",
        )
        self.assertEqual(details.data["data"]["result"]["draft_preview"]["status"], "ready")
        ProcessActionGrant.objects.filter(action__action_code="office_supply.requisition.draft.create").update(status="disabled")
        saved = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "确认保存草稿", "session_id": session_id},
            format="json",
        )
        self.assertEqual(saved.status_code, 200, saved.data)
        result = saved.data["data"]["result"]
        self.assertTrue(result["blocked"])
        self.assertEqual(result["action_authorization"]["action_code"], "office_supply.requisition.draft.create")
        self.assertEqual(OfficeSupplyRequisition.objects.count(), 0)

    def test_portal_assistant_generates_contextual_safety_plan(self):
        self.client.force_authenticate(user=self.user)
        first = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "帮我发起耗材领用申请"},
            format="json",
        )
        self.assertEqual(first.status_code, 200, first.data)
        session_id = first.data["data"]["session_id"]

        second = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "生成对应的安全计划", "session_id": session_id},
            format="json",
        )
        self.assertEqual(second.status_code, 200, second.data)
        result = second.data["data"]["result"]
        self.assertEqual(result["intent"], "safety_plan")
        self.assertEqual(result["action_plan"]["title"], "耗材领用申请")
        self.assertIn("提交前动作预览", result["answer"])
        event_types = list(AgentEvent.objects.filter(run__run_id=second.data["data"]["run_id"]).values_list("event_type", flat=True))
        self.assertIn("policy.blocked", event_types)
        self.assertNotIn("tool.call", event_types)

    def test_portal_assistant_generates_direct_safety_plan(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "生成耗材领用申请对应的安全计划"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "safety_plan")
        self.assertEqual(result["action_plan"]["action_code"], "office_supply.requisition.start")

    def test_portal_assistant_allows_confirmed_reversible_draft_only(self):
        self.client.force_authenticate(user=self.user)
        OfficeSupply.objects.create(category="office", name="A4纸", quantity=100, unit="包")
        first = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "帮我发起耗材领用申请"},
            format="json",
        )
        session_id = first.data["data"]["session_id"]

        confirm = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "确认", "session_id": session_id},
            format="json",
        )
        self.assertEqual(confirm.status_code, 200, confirm.data)
        self.assertEqual(confirm.data["data"]["result"]["intent"], "flow_confirm")
        self.assertIn("表单准备阶段", confirm.data["data"]["result"]["answer"])

        details = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "耗材：A4纸；数量：10；用途：日常办公", "session_id": session_id},
            format="json",
        )
        self.assertEqual(details.status_code, 200, details.data)
        self.assertEqual(details.data["data"]["result"]["intent"], "flow_details")
        self.assertEqual(details.data["data"]["result"]["draft_preview"]["status"], "ready")
        self.assertEqual(OfficeSupplyRequisition.objects.count(), 0)

        saved = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "确认保存草稿", "session_id": session_id},
            format="json",
        )
        self.assertEqual(saved.status_code, 200, saved.data)
        result = saved.data["data"]["result"]
        self.assertEqual(result["intent"], "draft_save")
        self.assertFalse(result["blocked"])
        self.assertEqual(OfficeSupplyRequisition.objects.count(), 1)
        requisition = OfficeSupplyRequisition.objects.first()
        self.assertEqual(requisition.status, 0)
        self.assertIn("草稿", result["answer"])
        event_types = list(AgentEvent.objects.filter(run__run_id=saved.data["data"]["run_id"]).values_list("event_type", flat=True))
        self.assertIn("tool.call", event_types)
        self.assertIn("tool.result", event_types)

    def test_portal_assistant_requires_explicit_submit_confirmation(self):
        self.client.force_authenticate(user=self.user)
        OfficeSupply.objects.create(category="office", name="提交测试纸", quantity=100, unit="包")
        first = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "帮我发起耗材领用申请"},
            format="json",
        )
        session_id = first.data["data"]["session_id"]
        self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "确认", "session_id": session_id},
            format="json",
        )
        details = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "耗材：提交测试纸；数量：2；用途：确认提交测试", "session_id": session_id},
            format="json",
        )
        saved = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "确认保存草稿", "session_id": session_id},
            format="json",
        )
        self.assertEqual(details.data["data"]["result"]["draft_preview"]["status"], "ready")
        draft = saved.data["data"]["result"]["draft"]

        request_submit = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "提交审批", "session_id": session_id},
            format="json",
        )
        request_result = request_submit.data["data"]["result"]
        self.assertEqual(request_result["intent"], "flow_submit_request")
        self.assertEqual(request_result["policy"]["decision"], "preview_only")
        self.assertTrue(request_result["blocked"])
        requisition = OfficeSupplyRequisition.objects.get(pk=draft["id"])
        self.assertEqual(requisition.status, 0)
        self.assertIn("确认提交耗材申请", request_result["answer"])

        with patch(
            "agent_runtime.assistant.submit_requisition_for_agent",
            return_value={
                "id": requisition.id,
                "requisition_no": requisition.requisition_no,
                "status": 1,
                "status_label": "审批中",
                "flow_data_id": 88,
                "stock_deducted": False,
                "target": {"path": "/office_supply_requisition", "query": {"requisition": requisition.id}},
            },
        ) as submit:
            confirmed = self.client.post(
                "/api/agent-runtime/assistant/",
                {"message": "确认提交耗材申请", "session_id": session_id},
                format="json",
            )
        self.assertEqual(confirmed.status_code, 200, confirmed.data)
        confirmed_result = confirmed.data["data"]["result"]
        self.assertEqual(confirmed_result["intent"], "flow_submit_confirm")
        self.assertFalse(confirmed_result["blocked"])
        self.assertEqual(confirmed_result["submission"]["status_label"], "审批中")
        submit.assert_called_once_with(requisition.id, self.user)
        event_types = list(
            AgentEvent.objects.filter(run__run_id=confirmed.data["data"]["run_id"])
            .values_list("event_type", flat=True)
        )
        self.assertIn("tool.call", event_types)
        self.assertIn("tool.result", event_types)

    def test_portal_assistant_does_not_submit_without_a_session_draft(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/agent-runtime/assistant/",
            {"message": "确认提交耗材申请"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["intent"], "flow_submit_request")
        self.assertEqual(result["policy"]["decision"], "preview_only")
        self.assertTrue(result["blocked"])

    def test_portal_assistant_denies_submit_when_action_grant_is_disabled(self):
        self.client.force_authenticate(user=self.user)
        ProcessActionGrant.objects.filter(action__action_code="office_supply.requisition.submit").update(status="disabled")
        with patch("agent_runtime.assistant.submit_requisition_for_agent") as submit:
            response = self.client.post(
                "/api/agent-runtime/assistant/",
                {"message": "确认提交耗材申请"},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        result = response.data["data"]["result"]
        self.assertEqual(result["policy"]["decision"], "deny")
        self.assertTrue(result["blocked"])
        self.assertIn("没有权限", result["answer"])
        submit.assert_not_called()
