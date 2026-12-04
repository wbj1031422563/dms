import json
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from .models import AgentDefinition, McpServer, McpTool, ProcessAction, ProcessActionGrant


class ExportControlPlaneManifestTests(TestCase):
    def test_export_contains_governance_state_without_sensitive_fields(self):
        server = McpServer.objects.create(
            server_code="test.readonly",
            name="测试只读 MCP",
            endpoint_url="https://private.example.test/mcp?token=endpoint-secret",
            auth_mode="token",
            status="active",
            health_status="healthy",
        )
        McpTool.objects.create(
            server=server,
            tool_code="read_inventory",
            name="读取库存",
            risk_level="readonly",
            allow_agent=True,
            input_schema={"token": "do-not-export"},
            remote_annotations={"authorization": "do-not-export"},
        )
        AgentDefinition.objects.create(
            code="test.portal.assistant",
            name="测试门户助手",
            scene="portal.assistant",
            status="published",
            route_code="portal.assistant.v1",
            provider="ollama:qwen3.5:4b",
            stream_protocol="internal",
            is_enabled=True,
        )
        action = ProcessAction.objects.create(
            action_code="test.inventory.query",
            name="查询库存",
            scene="inventory",
            system_code="warehouse",
            flow_code="inventory.query",
            action_kind="query",
            status="published",
            risk_level="readonly",
            executor_type="rest_api",
            executor_ref="https://private.example.test/api?token=executor-secret",
            input_schema={"password": "do-not-export"},
            allow_agent=True,
        )
        ProcessActionGrant.objects.create(
            action=action,
            subject_type="user",
            subject_key="real-user-identifier",
            effect="allow",
            scope={"department": "private-department"},
        )

        output = StringIO()
        call_command("export_control_plane_manifest", stdout=output)
        manifest = json.loads(output.getvalue())

        self.assertEqual(manifest["schema_version"], "1.0")
        self.assertIn("test.readonly", {item["server_code"] for item in manifest["mcp_servers"]})
        self.assertIn("read_inventory", {item["tool_code"] for item in manifest["mcp_tools"]})
        self.assertIn("test.portal.assistant", {item["code"] for item in manifest["agents"]})
        self.assertIn("test.inventory.query", {item["action_code"] for item in manifest["process_actions"]})
        grant_summary = next(
            item for item in manifest["authorization_summary"] if item["action_code"] == "test.inventory.query"
        )
        self.assertEqual(grant_summary["by_subject_type"], {"user": 1})
        self.assertNotIn("endpoint_url", json.dumps(manifest, ensure_ascii=False))
        self.assertNotIn("endpoint-secret", json.dumps(manifest, ensure_ascii=False))
        self.assertNotIn("executor-secret", json.dumps(manifest, ensure_ascii=False))
        self.assertNotIn("real-user-identifier", json.dumps(manifest, ensure_ascii=False))
        self.assertNotIn("do-not-export", json.dumps(manifest, ensure_ascii=False))
