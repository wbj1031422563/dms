from django.test import TestCase
from django.db import IntegrityError
from rest_framework.test import APIClient

from dvadmin.system.models import Users

from .models import AgentDefinition, McpServer, McpTool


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
        self.assertEqual(catalog.data["data"]["summary"]["published_agents"], 0)
        self.assertEqual(catalog.data["data"]["summary"]["enabled_tools"], 1)
        self.assertEqual(len(catalog.data["data"]["servers"][0]["tools"]), 1)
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

    def test_model_constraints(self):
        server = McpServer.objects.create(server_code="model-server", name="模型服务")
        McpTool.objects.create(server=server, tool_code="read", name="读取")
        with self.assertRaises(IntegrityError):
            McpTool.objects.create(server=server, tool_code="read", name="重复读取")
