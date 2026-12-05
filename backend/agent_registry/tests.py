import json
from datetime import timedelta
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.management import call_command
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.db import IntegrityError
from django.utils import timezone
from rest_framework.test import APIClient

from dvadmin.system.models import Dept, Role, Users

from .action_services import authorize_process_action
from .mcp_client import (
    McpClientError,
    McpClientSettings,
    StreamableHttpMcpClient,
    _validate_endpoint,
    call_registered_mcp_tool,
    clear_mcp_circuit,
    mcp_circuit_status,
    probe_mcp_server,
)
from .models import AgentDefinition, McpInvocation, McpServer, McpTool, ProcessAction, ProcessActionGrant, ProcessActionGrantAudit


class AgentRegistryApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = Users.objects.create_user(
            username="agent-registry-admin", password="test-pass", is_superuser=True, is_staff=True
        )
        self.user = Users.objects.create_user(username="agent-registry-user", password="test-pass")
        self.catalog_url = "/api/agent-registry/catalog/"

    def test_catalog_requires_admin(self):
        self.assertEqual(self.client.get(self.catalog_url).data["code"], 4000)
        self.client.force_authenticate(user=self.user)
        forbidden = self.client.get(self.catalog_url)
        self.assertEqual(forbidden.data["code"], 4000)
        self.assertIn("智能能力管理员", str(forbidden.data["msg"]))

    @override_settings(
        MCP_CLIENT_ALLOWED_HOSTS=(),
        AGENT_ACTION_REST_ALLOWED_HOSTS=(),
        MCP_CLIENT_REQUIRE_HTTPS=True,
        MCP_AUDIT_FAIL_CLOSED=True,
    )
    def test_catalog_reports_outbound_and_mcp_health_policy(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(self.catalog_url)

        self.assertEqual(response.status_code, 200, response.data)
        policy = response.data["data"]["policy"]
        self.assertFalse(policy["mcp_allowed_hosts_configured"])
        self.assertFalse(policy["rest_allowed_hosts_configured"])
        self.assertTrue(policy["mcp_require_https"])
        self.assertTrue(policy["mcp_audit_fail_closed"])
        self.assertEqual(policy["health_summary"]["active"], 0)

    def test_control_plane_endpoint_reports_readonly_drift_and_sync_plan(self):
        agent = AgentDefinition.objects.create(
            code="control-plane-ui-test",
            name="控制面 UI 测试 Agent",
            scene="portal.assistant",
            status="published",
            route_code="portal.assistant.v1",
            stream_protocol="internal",
        )
        from .management.commands.export_control_plane_manifest import build_manifest

        with TemporaryDirectory() as directory:
            path = Path(directory) / "control-plane.json"
            path.write_text(json.dumps(build_manifest(), ensure_ascii=False), encoding="utf-8")
            agent.status = "disabled"
            agent.save(update_fields=["status", "update_datetime"])
            self.client.force_authenticate(user=self.admin)
            with patch("agent_registry.views._control_plane_manifest_path", return_value=path):
                response = self.client.get("/api/agent-registry/control-plane/")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"]["status"], "drift")
        self.assertFalse(response.data["data"]["sync_plan"]["write_enabled"])
        self.assertTrue(response.data["data"]["sync_plan"]["requires_admin_confirmation"])
        self.assertTrue(any(item["type"] == "drift" for item in response.data["data"]["comparison"]["issues"]))

    @patch("agent_registry.views.probe_mcp_server")
    def test_bulk_probe_keeps_one_mcp_failure_isolated(self, probe):
        healthy = McpServer.objects.create(
            server_code="bulk-healthy",
            name="批量正常服务",
            endpoint_url="http://mcp.example.test/healthy",
            status="active",
        )
        failing = McpServer.objects.create(
            server_code="bulk-failing",
            name="批量异常服务",
            endpoint_url="http://mcp.example.test/failing",
            status="testing",
        )
        probe.side_effect = [
            {
                "tools": [
                    {
                        "name": "read_data",
                        "description": "只读测试工具",
                        "inputSchema": {"type": "object"},
                        "annotations": {"readOnlyHint": True},
                    }
                ],
                "protocol_version": "2025-06-18",
            },
            McpClientError("MCP_TIMEOUT", "upstream timeout"),
        ]
        self.client.force_authenticate(user=self.admin)

        response = self.client.post(
            "/api/agent-registry/mcp-servers/probe-all/",
            {"server_ids": [healthy.id, failing.id]},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        summary = response.data["data"]["summary"]
        self.assertEqual(summary["total"], 2)
        self.assertEqual(summary["healthy"], 1)
        self.assertEqual(summary["failed"], 1)
        self.assertEqual(McpTool.objects.filter(server=healthy, tool_code="read_data", allow_agent=True).count(), 1)
        failing.refresh_from_db()
        self.assertEqual(failing.health_status, "unhealthy")

    def test_active_governance_role_grants_access_and_disabled_role_is_revoked(self):
        role = Role.objects.create(name="能力管理员", key="administrator", status=True)
        self.user.role.add(role)
        self.client.force_authenticate(user=self.user)

        allowed = self.client.get(self.catalog_url)
        self.assertEqual(allowed.status_code, 200, allowed.data)

        role.status = False
        role.save(update_fields=["status"])
        denied = self.client.get(self.catalog_url)
        self.assertEqual(denied.data["code"], 4000, denied.data)

    @override_settings(MCP_CLIENT_ALLOWED_HOSTS=())
    def test_mcp_outbound_requires_an_explicit_host_allowlist(self):
        with self.assertRaises(McpClientError) as raised:
            _validate_endpoint("https://mcp.example.test/mcp", McpClientSettings.from_django())
        self.assertEqual(raised.exception.code, "MCP_HOST_NOT_ALLOWED")

    @override_settings(MCP_CLIENT_ALLOWED_HOSTS=("mcp.example.test",), MCP_SERVER_TOKENS={"page.playwright": "page-secret"})
    def test_api_key_mcp_uses_x_api_key_without_changing_bearer_mode(self):
        api_key_server = McpServer.objects.create(
            server_code="page.playwright",
            name="Playwright 页面 MCP",
            endpoint_url="http://mcp.example.test/mcp",
            auth_mode="api_key",
        )
        headers = StreamableHttpMcpClient(api_key_server, request_id="request-1", trace_id="trace-1")._headers()
        self.assertEqual(headers.get("X-API-Key"), "page-secret")
        self.assertEqual(headers.get("X-Request-ID"), "request-1")
        self.assertEqual(headers.get("X-Trace-ID"), "trace-1")
        self.assertNotIn("Authorization", headers)

        bearer_server = McpServer.objects.create(
            server_code="bearer-service",
            name="Bearer MCP",
            endpoint_url="http://mcp.example.test/bearer",
            auth_mode="token",
        )
        with patch.dict("os.environ", {"DMS_MCP_TOKEN_BEARER_SERVICE": "bearer-secret"}, clear=False):
            bearer_headers = StreamableHttpMcpClient(bearer_server)._headers()
        self.assertEqual(bearer_headers.get("Authorization"), "Bearer bearer-secret")
        self.assertNotIn("X-API-Key", bearer_headers)

    @override_settings(MCP_AUDIT_FAIL_CLOSED=True, MCP_CLIENT_ALLOWED_HOSTS=("mcp.example.test",))
    @patch("agent_registry.mcp_client._begin_mcp_audit", return_value=None)
    @patch("agent_registry.mcp_client.StreamableHttpMcpClient.call_tool")
    def test_agent_call_fails_closed_when_audit_is_unavailable(self, call_tool, begin_audit):
        server = McpServer.objects.create(
            server_code="audit-unavailable",
            name="审计不可用服务",
            endpoint_url="http://mcp.example.test/mcp",
            status="active",
            health_status="healthy",
        )
        tool = McpTool.objects.create(server=server, tool_code="read", name="读取", risk_level="readonly", allow_agent=True)

        with self.assertRaises(McpClientError) as raised:
            call_registered_mcp_tool(tool, {}, user=self.user, from_agent=True)

        self.assertEqual(raised.exception.code, "MCP_AUDIT_UNAVAILABLE")
        call_tool.assert_not_called()
        begin_audit.assert_called_once()

    def test_admin_can_register_agent_mcp_and_tool_without_exposing_endpoint(self):
        self.client.force_authenticate(user=self.admin)
        agent = self.client.post(
            "/api/agent-registry/agents/",
            {
                "code": "portal.search",
                "name": "门户问答助手",
                "scene": "portal.search",
                "status": "testing",
                "route_code": "portal.search.default",
                "stream_protocol": "sse",
            },
            format="json",
        )
        self.assertEqual(agent.status_code, 200, agent.data)
        self.assertEqual(agent.data["data"]["code"], "portal.search")

        server = self.client.post(
            "/api/agent-registry/mcp-servers/",
            {
                "server_code": "portal-tools",
                "name": "门户查询工具",
                "transport": "streamable_http",
                "endpoint_url": "https://secret.example/mcp?token=should-not-return",
                "auth_mode": "token",
                "status": "testing",
            },
            format="json",
        )
        self.assertEqual(server.status_code, 200, server.data)
        server_id = server.data["data"]["id"]
        self.assertEqual(server.data["data"]["endpoint_host"], "secret.example")
        self.assertNotIn("should-not-return", str(server.data))

        tool = self.client.post(
            f"/api/agent-registry/mcp-servers/{server_id}/tools/",
            {
                "tool_code": "portal.search",
                "name": "查询门户内容",
                "risk_level": "readonly",
                "input_schema": {"type": "object"},
            },
            format="json",
        )
        self.assertEqual(tool.status_code, 200, tool.data)

        catalog = self.client.get(self.catalog_url)
        self.assertEqual(catalog.status_code, 200, catalog.data)
        self.assertGreaterEqual(catalog.data["data"]["summary"]["published_agents"], 1)
        self.assertGreaterEqual(catalog.data["data"]["summary"]["enabled_tools"], 1)
        registered_server = next(item for item in catalog.data["data"]["servers"] if item["id"] == server_id)
        self.assertEqual(len(registered_server["tools"]), 1)
        self.assertNotIn("endpoint_url", str(catalog.data))
        self.assertNotIn("should-not-return", str(catalog.data))

    def test_delete_is_safe_disable(self):
        self.client.force_authenticate(user=self.admin)
        agent = AgentDefinition.objects.create(code="safe-agent", name="安全 Agent", scene="test")
        response = self.client.delete(f"/api/agent-registry/agents/{agent.id}/")
        self.assertEqual(response.status_code, 200, response.data)
        agent.refresh_from_db()
        self.assertEqual(agent.status, "disabled")
        self.assertFalse(agent.is_enabled)

    def test_process_action_can_bind_agent_and_mcp_tool(self):
        self.client.force_authenticate(user=self.admin)
        agent = AgentDefinition.objects.create(
            code="published-agent",
            name="已发布 Agent",
            scene="test",
            status="published",
        )
        server = McpServer.objects.create(
            server_code="action-tools",
            name="动作工具服务",
            status="active",
        )
        tool = McpTool.objects.create(
            server=server,
            tool_code="read-workspace",
            name="读取工作区",
            status="enabled",
            risk_level="readonly",
        )
        response = self.client.post(
            "/api/agent-registry/process-actions/",
            {
                "action_code": "workspace.query",
                "name": "工作区查询",
                "scene": "workspace",
                "system_code": "portal",
                "action_kind": "query",
                "status": "published",
                "risk_level": "readonly",
                "executor_type": "mcp_tool",
                "mcp_tool": tool.id,
                "agent": agent.id,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"]["action_kind"], "query")
        self.assertEqual(response.data["data"]["agent_code"], "published-agent")
        self.assertEqual(response.data["data"]["mcp_tool_code"], "read-workspace")

    def test_model_constraints(self):
        server = McpServer.objects.create(server_code="model-server", name="模型服务")
        McpTool.objects.create(server=server, tool_code="read", name="读取")
        with self.assertRaises(IntegrityError):
            McpTool.objects.create(server=server, tool_code="read", name="重复读取")

    @override_settings(MCP_CLIENT_ALLOWED_HOSTS=("mcp.example.test",))
    @patch("agent_registry.mcp_client.requests.post")
    def test_streamable_http_client_initializes_and_lists_tools(self, post):
        server = McpServer.objects.create(
            server_code="remote-tools",
            name="远程工具",
            transport="streamable_http",
            endpoint_url="https://mcp.example.test/mcp",
            auth_mode="none",
            status="active",
        )

        def response(payload=None, *, status=200, content_type="application/json"):
            class FakeResponse:
                status_code = status
                headers = {"Content-Type": content_type, "Mcp-Session-Id": "session-1"}
                content = json.dumps(payload).encode("utf-8") if payload is not None else b""
                text = content.decode("utf-8")

                @staticmethod
                def json():
                    return payload

            return FakeResponse()

        post.side_effect = [
            response({"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2025-06-18", "serverInfo": {"name": "demo"}}}),
            response(None, status=202),
            response({"jsonrpc": "2.0", "id": 2, "result": {"tools": [{"name": "read_workspace", "description": "读取", "inputSchema": {"type": "object"}}]}}),
        ]

        result = probe_mcp_server(server)

        self.assertEqual(result["status"], "healthy")
        self.assertEqual(result["tools"][0]["name"], "read_workspace")
        self.assertEqual(post.call_count, 3)
        self.assertEqual(post.call_args_list[0].kwargs["headers"]["Accept"], "application/json, text/event-stream")

    @patch("agent_registry.views.probe_mcp_server")
    def test_admin_probe_syncs_remote_tool_metadata(self, probe):
        self.client.force_authenticate(user=self.admin)
        server = McpServer.objects.create(
            server_code="sync-tools",
            name="待同步工具",
            transport="streamable_http",
            endpoint_url="https://mcp.example.test/mcp",
            status="testing",
        )
        probe.return_value = {
            "status": "healthy",
            "transport": "streamable_http",
            "endpoint_host": "mcp.example.test",
            "protocol_version": "2025-06-18",
            "server_info": {"name": "demo"},
            "capabilities": {"tools": {}},
            "tools": [{"name": "read_workspace", "title": "读取工作区", "description": "只读", "inputSchema": {"type": "object"}, "annotations": {"readOnlyHint": True, "idempotentHint": True}}],
        }

        response = self.client.post(f"/api/agent-registry/mcp-servers/{server.id}/probe/", {"sync_tools": True}, format="json")

        self.assertEqual(response.status_code, 200, response.data)
        server.refresh_from_db()
        self.assertEqual(server.health_status, "healthy")
        tool = McpTool.objects.get(server=server, tool_code="read_workspace")
        self.assertEqual(tool.name, "读取工作区")
        self.assertEqual(tool.risk_level, "readonly")
        self.assertTrue(tool.allow_agent)
        self.assertTrue(tool.remote_annotations["readOnlyHint"])
        self.assertIsNotNone(tool.last_synced_at)
        self.assertEqual(response.data["data"]["synced_tools"][0]["created"], True)

    @override_settings(MCP_CLIENT_ALLOWED_HOSTS=("mcp.example.test",))
    @patch("agent_registry.mcp_client.StreamableHttpMcpClient.call_tool")
    def test_registered_mcp_call_validates_arguments_and_records_redacted_audit(self, call_tool):
        server = McpServer.objects.create(
            server_code="audit-tools",
            name="审计服务",
            endpoint_url="http://mcp.example.test/mcp",
            status="active",
            health_status="healthy",
        )
        tool = McpTool.objects.create(
            server=server,
            tool_code="query_workspace",
            name="查询工作区",
            risk_level="readonly",
            allow_agent=True,
            input_schema={
                "type": "object",
                "required": ["query"],
                "properties": {"query": {"type": "string", "minLength": 2}},
            },
        )
        call_tool.return_value = {"content": [{"type": "text", "text": "ok"}]}

        result = call_registered_mcp_tool(
            tool,
            {"query": "ok", "api_key": "do-not-store"},
            user=self.user,
            from_agent=True,
            request_id="request-mcp-1",
            trace_id="trace-mcp-1",
        )

        self.assertEqual(result["content"][0]["text"], "ok")
        completed = McpInvocation.objects.get(tool=tool, status="completed")
        self.assertEqual(completed.source, "agent_runtime")
        self.assertEqual(completed.request_id, "request-mcp-1")
        self.assertEqual(completed.trace_id, "trace-mcp-1")
        self.assertEqual(completed.arguments["api_key"], "[redacted]")
        self.assertEqual(completed.result["content"][0]["text"], "ok")

        with self.assertRaises(McpClientError) as context:
            call_registered_mcp_tool(tool, {"query": ""}, user=self.user, from_agent=True)
        self.assertEqual(context.exception.code, "MCP_ARGUMENTS_INVALID")
        denied = McpInvocation.objects.get(tool=tool, status="denied")
        self.assertEqual(denied.error_code, "MCP_ARGUMENTS_INVALID")

        self.client.force_authenticate(user=self.admin)
        response = self.client.get("/api/agent-registry/mcp-invocations/?limit=10")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"]["count"], 2)

    @override_settings(MCP_CLIENT_ALLOWED_HOSTS=("mcp.example.test",))
    @patch("agent_registry.mcp_client.probe_mcp_server")
    @patch("agent_registry.mcp_client.StreamableHttpMcpClient.call_tool")
    def test_readonly_agent_call_auto_probes_unknown_server(self, call_tool, probe):
        server = McpServer.objects.create(
            server_code="auto-probe-tools",
            name="自动探测服务",
            endpoint_url="http://mcp.example.test/mcp",
            status="active",
            health_status="unknown",
        )
        tool = McpTool.objects.create(server=server, tool_code="read", name="读取", risk_level="readonly", allow_agent=True)
        probe.return_value = {"status": "healthy", "tools": []}
        call_tool.return_value = {"content": [{"type": "text", "text": "ok"}]}

        result = call_registered_mcp_tool(tool, {}, user=self.user, from_agent=True)

        self.assertEqual(result["content"][0]["text"], "ok")
        probe.assert_called_once_with(server)
        server.refresh_from_db()
        self.assertEqual(server.health_status, "healthy")

    @override_settings(
        MCP_CIRCUIT_FAILURE_THRESHOLD=2,
        MCP_CIRCUIT_OPEN_SECONDS=60,
        MCP_RETRY_ATTEMPTS=0,
        MCP_CLIENT_ALLOWED_HOSTS=("mcp.example.test",),
        CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "agent-registry-circuit-tests"}},
    )
    @patch("agent_registry.mcp_client.StreamableHttpMcpClient.call_tool")
    def test_registered_mcp_call_opens_circuit_after_repeated_upstream_failures(self, call_tool):
        cache.clear()
        server = McpServer.objects.create(
            server_code="circuit-tools",
            name="熔断测试服务",
            endpoint_url="http://mcp.example.test/mcp",
            status="active",
            health_status="healthy",
        )
        tool = McpTool.objects.create(server=server, tool_code="read", name="读取", risk_level="readonly", allow_agent=True)
        call_tool.side_effect = McpClientError("MCP_TIMEOUT", "upstream timeout")

        for _ in range(2):
            with self.assertRaises(McpClientError) as context:
                call_registered_mcp_tool(tool, {}, user=self.user, from_agent=True)
            self.assertEqual(context.exception.code, "MCP_TIMEOUT")

        self.assertEqual(mcp_circuit_status(server)["state"], "open")
        with self.assertRaises(McpClientError) as context:
            call_registered_mcp_tool(tool, {}, user=self.user, from_agent=True)
        self.assertEqual(context.exception.code, "MCP_CIRCUIT_OPEN")
        self.assertEqual(call_tool.call_count, 2)
        self.assertEqual(McpInvocation.objects.filter(tool=tool, status="denied", error_code="MCP_CIRCUIT_OPEN").count(), 1)

        clear_mcp_circuit(server)
        server.health_status = "healthy"
        server.save(update_fields=["health_status", "update_datetime"])
        call_tool.side_effect = None
        call_tool.return_value = {"content": [{"type": "text", "text": "recovered"}]}
        result = call_registered_mcp_tool(tool, {}, user=self.user, from_agent=True)
        self.assertEqual(result["content"][0]["text"], "recovered")
        self.assertEqual(mcp_circuit_status(server)["state"], "closed")
        cache.clear()

    @override_settings(
        MCP_RETRY_ATTEMPTS=1,
        MCP_RETRY_BACKOFF_SECONDS=0,
        MCP_CLIENT_ALLOWED_HOSTS=("mcp.example.test",),
        CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "agent-registry-retry-tests"}},
    )
    @patch("agent_registry.mcp_client.StreamableHttpMcpClient.call_tool")
    def test_readonly_mcp_call_retries_transient_failure_once(self, call_tool):
        cache.clear()
        server = McpServer.objects.create(server_code="retry-tools", name="重试服务", endpoint_url="http://mcp.example.test/mcp", status="active", health_status="healthy")
        tool = McpTool.objects.create(server=server, tool_code="read", name="读取", risk_level="readonly", allow_agent=True)
        call_tool.side_effect = [
            McpClientError("MCP_TIMEOUT", "temporary timeout"),
            {"content": [{"type": "text", "text": "recovered"}]},
        ]

        result = call_registered_mcp_tool(tool, {}, user=self.user, from_agent=True)

        self.assertEqual(result["content"][0]["text"], "recovered")
        self.assertEqual(call_tool.call_count, 2)
        self.assertEqual(McpInvocation.objects.get(tool=tool).status, "completed")
        cache.clear()

    @override_settings(
        MCP_RETRY_ATTEMPTS=2,
        MCP_RETRY_BACKOFF_SECONDS=0,
        MCP_CLIENT_ALLOWED_HOSTS=("mcp.example.test",),
        CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "agent-registry-write-retry-tests"}},
    )
    @patch("agent_registry.mcp_client.StreamableHttpMcpClient.call_tool")
    def test_write_mcp_call_does_not_retry_by_default(self, call_tool):
        cache.clear()
        server = McpServer.objects.create(server_code="write-retry-tools", name="写入重试服务", endpoint_url="http://mcp.example.test/mcp", status="active", health_status="healthy")
        tool = McpTool.objects.create(server=server, tool_code="submit", name="提交", risk_level="write", allow_agent=True)
        action = ProcessAction.objects.create(
            action_code="office.submit",
            name="提交办公申请",
            scene="office",
            system_code="portal",
            status="published",
            risk_level="write",
            executor_type="mcp_tool",
            mcp_tool=tool,
        )
        ProcessActionGrant.objects.create(action=action, subject_type="all", subject_key="*", effect="allow")
        call_tool.side_effect = McpClientError("MCP_TIMEOUT", "temporary timeout")

        with self.assertRaises(McpClientError) as context:
            call_registered_mcp_tool(tool, {}, user=self.user, action_code="office.submit", from_agent=True)

        self.assertEqual(context.exception.code, "MCP_TIMEOUT")
        self.assertEqual(call_tool.call_count, 1)
        cache.clear()

    @override_settings(
        MCP_RATE_LIMIT_PER_MINUTE=1,
        MCP_RATE_LIMIT_WINDOW_SECONDS=60,
        MCP_RETRY_ATTEMPTS=0,
        MCP_CLIENT_ALLOWED_HOSTS=("mcp.example.test",),
        CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "agent-registry-rate-tests"}},
    )
    @patch("agent_registry.mcp_client.StreamableHttpMcpClient.call_tool")
    def test_mcp_call_is_rate_limited_per_user_and_server(self, call_tool):
        cache.clear()
        server = McpServer.objects.create(server_code="rate-tools", name="限流服务", endpoint_url="http://mcp.example.test/mcp", status="active", health_status="healthy")
        tool = McpTool.objects.create(server=server, tool_code="read", name="读取", risk_level="readonly", allow_agent=True)
        call_tool.return_value = {"content": [{"type": "text", "text": "ok"}]}

        call_registered_mcp_tool(tool, {}, user=self.user, from_agent=True)
        with self.assertRaises(McpClientError) as context:
            call_registered_mcp_tool(tool, {}, user=self.user, from_agent=True)

        self.assertEqual(context.exception.code, "MCP_RATE_LIMITED")
        self.assertEqual(call_tool.call_count, 1)
        self.assertEqual(McpInvocation.objects.filter(tool=tool, status="denied", error_code="MCP_RATE_LIMITED").count(), 1)
        cache.clear()

    def test_cleanup_command_closes_stale_running_invocations(self):
        server = McpServer.objects.create(server_code="stale-tools", name="僵尸调用服务")
        tool = McpTool.objects.create(server=server, tool_code="read", name="读取", risk_level="readonly")
        invocation = McpInvocation.objects.create(
            server=server,
            tool=tool,
            status="running",
            started_at=timezone.now() - timedelta(minutes=30),
        )

        dry_run = StringIO()
        call_command("cleanup_mcp_invocations", "--stale-seconds", "60", "--dry-run", stdout=dry_run)
        invocation.refresh_from_db()
        self.assertEqual(invocation.status, "running")
        self.assertIn("1 条", dry_run.getvalue())

        call_command("cleanup_mcp_invocations", "--stale-seconds", "60", stdout=StringIO())
        invocation.refresh_from_db()
        self.assertEqual(invocation.status, "timeout")
        self.assertEqual(invocation.error_code, "MCP_AUDIT_STALE")

    @patch("agent_registry.views.call_registered_mcp_tool")
    def test_admin_can_verify_readonly_mcp_tool(self, call_tool):
        self.client.force_authenticate(user=self.admin)
        server = McpServer.objects.create(server_code="invoke-tools", name="调用服务", status="active")
        tool = McpTool.objects.create(server=server, tool_code="read_workspace", name="读取工作区", risk_level="readonly")
        call_tool.return_value = {"content": [{"type": "text", "text": "ok"}]}

        response = self.client.post(
            f"/api/agent-registry/mcp-tools/{tool.id}/invoke/",
            {"arguments": {"scope": "self"}},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        call_tool.assert_called_once_with(tool, {"scope": "self"}, user=self.admin, request_id="", trace_id="")
        self.assertEqual(response.data["data"]["result"]["content"][0]["text"], "ok")

    def test_admin_can_update_mcp_tool_policy_but_regular_user_cannot(self):
        server = McpServer.objects.create(server_code="policy-tools", name="策略工具", status="active")
        tool = McpTool.objects.create(server=server, tool_code="read_workspace", name="读取工作区", risk_level="readonly")

        self.client.force_authenticate(user=self.user)
        forbidden = self.client.patch(
            f"/api/agent-registry/mcp-tools/{tool.id}/",
            {"status": "disabled"},
            format="json",
        )
        self.assertEqual(forbidden.data["code"], 4000, forbidden.data)

        self.client.force_authenticate(user=self.admin)
        response = self.client.patch(
            f"/api/agent-registry/mcp-tools/{tool.id}/",
            {"risk_level": "confirm", "status": "disabled", "allow_agent": False},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        tool.refresh_from_db()
        self.assertEqual(tool.risk_level, "confirm")
        self.assertEqual(tool.status, "disabled")
        self.assertFalse(tool.allow_agent)

        rebinding = self.client.patch(
            f"/api/agent-registry/mcp-tools/{tool.id}/",
            {"tool_code": "write_workspace"},
            format="json",
        )
        self.assertEqual(rebinding.data["code"], 4000, rebinding.data)
        tool.refresh_from_db()
        self.assertEqual(tool.tool_code, "read_workspace")

    def test_admin_can_register_process_action_and_control_grants(self):
        self.client.force_authenticate(user=self.admin)
        action = self.client.post(
            "/api/agent-registry/process-actions/",
            {
                "action_code": "vehicle.request.submit",
                "name": "用车申请提交",
                "scene": "vehicle",
                "system_code": "vehicle",
                "flow_code": "vehicle.request",
                "action_kind": "submit",
                "status": "published",
                "risk_level": "write",
                "executor_type": "rest_api",
                "executor_ref": "task_input.modules.vehicleInfo.submit",
                "confirmation_policy": {"mode": "explicit_phrase", "phrase": "确认提交用车申请"},
            },
            format="json",
        )
        self.assertEqual(action.status_code, 200, action.data)
        action_id = action.data["data"]["id"]

        grant = self.client.post(
            f"/api/agent-registry/process-actions/{action_id}/grants/",
            {"subject_type": "user", "subject_key": str(self.user.id), "effect": "allow"},
            format="json",
        )
        self.assertEqual(grant.status_code, 200, grant.data)
        self.assertTrue(authorize_process_action(self.user, "vehicle.request.submit")["allowed"])

        disable = self.client.delete(f"/api/agent-registry/process-action-grants/{grant.data['data']['id']}/")
        self.assertEqual(disable.status_code, 200, disable.data)
        self.assertEqual(disable.data["data"]["status"], "disabled")
        self.assertFalse(authorize_process_action(self.user, "vehicle.request.submit")["allowed"])

        restore = self.client.patch(
            f"/api/agent-registry/process-action-grants/{grant.data['data']['id']}/",
            {"status": "enabled", "expires_at": "2030-01-01 00:00:00", "description": "临时恢复"},
            format="json",
        )
        self.assertEqual(restore.status_code, 200, restore.data)
        self.assertEqual(restore.data["data"]["status"], "enabled")
        self.assertEqual(restore.data["data"]["description"], "临时恢复")
        self.assertTrue(authorize_process_action(self.user, "vehicle.request.submit")["allowed"])

        audits = self.client.get(
            f"/api/agent-registry/process-action-grant-audits/?grant_id={grant.data['data']['id']}"
        )
        self.assertEqual(audits.status_code, 200, audits.data)
        self.assertEqual(audits.data["data"]["count"], 3)
        self.assertEqual([item["event"] for item in audits.data["data"]["items"]], ["enabled", "disabled", "created"])
        self.assertEqual(ProcessActionGrantAudit.objects.filter(grant_id=grant.data["data"]["id"]).count(), 3)

        deny = self.client.post(
            f"/api/agent-registry/process-actions/{action_id}/grants/",
            {"subject_type": "user", "subject_key": str(self.user.id), "effect": "deny"},
            format="json",
        )
        self.assertEqual(deny.status_code, 200, deny.data)
        decision = authorize_process_action(self.user, "vehicle.request.submit")
        self.assertFalse(decision["allowed"])
        self.assertEqual(decision["reason"], "命中禁止授权规则")

        catalog = self.client.get(self.catalog_url)
        self.assertEqual(catalog.status_code, 200, catalog.data)
        registered = next(item for item in catalog.data["data"]["actions"] if item["id"] == action_id)
        self.assertEqual(registered["grant_count"], 2)
        self.assertEqual(catalog.data["data"]["summary"]["process_actions"], ProcessAction.objects.count())
        self.assertEqual(ProcessActionGrant.objects.filter(action_id=action_id).count(), 2)

    def test_department_grant_includes_child_department_and_section_ancestry(self):
        parent = Dept.objects.create(name="研发中心", key="agent-grant-parent")
        child = Dept.objects.create(name="试验室", key="agent-grant-child", parent=parent)
        unrelated = Dept.objects.create(name="财务中心", key="agent-grant-unrelated")
        self.user.dept = child
        self.user.save(update_fields=["dept"])

        action = ProcessAction.objects.create(
            action_code="vehicle.department.start",
            name="部门流程发起",
            scene="vehicle",
            system_code="vehicle",
            status="published",
            risk_level="confirm",
            executor_type="domain_service",
        )
        ProcessActionGrant.objects.create(
            action=action,
            subject_type="dept",
            subject_key=str(parent.id),
            effect="allow",
        )

        self.assertTrue(authorize_process_action(self.user, action.action_code)["allowed"])
        self.user.dept = unrelated
        self.user.save(update_fields=["dept"])
        self.assertFalse(authorize_process_action(self.user, action.action_code)["allowed"])
