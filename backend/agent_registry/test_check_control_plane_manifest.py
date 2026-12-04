import json
from io import StringIO
from tempfile import TemporaryDirectory
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from .models import AgentDefinition, McpServer, McpTool, ProcessAction, ProcessActionGrant


class CheckControlPlaneManifestTests(TestCase):
    def setUp(self):
        server = McpServer.objects.create(
            server_code="check.readonly",
            name="校验只读 MCP",
            endpoint_url="https://private.example.test/mcp",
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
        )
        AgentDefinition.objects.create(
            code="check.portal.assistant",
            name="校验门户助手",
            scene="portal.assistant",
            status="published",
            route_code="portal.assistant.v1",
            provider="internal-dms-policy-runtime",
            stream_protocol="internal",
        )
        action = ProcessAction.objects.create(
            action_code="check.inventory.query",
            name="查询库存",
            scene="inventory",
            system_code="warehouse",
            flow_code="inventory.query",
            action_kind="query",
            status="published",
            risk_level="readonly",
            executor_type="rest_api",
            allow_agent=True,
        )
        ProcessActionGrant.objects.create(action=action, subject_type="all", subject_key="*", effect="allow")

    def _write_manifest(self, directory: str) -> Path:
        output = StringIO()
        call_command("export_control_plane_manifest", stdout=output)
        path = Path(directory) / "control-plane.json"
        path.write_text(output.getvalue(), encoding="utf-8")
        return path

    def test_manifest_passes_and_does_not_treat_health_as_configuration_drift(self):
        with TemporaryDirectory() as directory:
            path = self._write_manifest(directory)
            server = McpServer.objects.get(server_code="check.readonly")
            server.health_status = "unhealthy"
            server.save(update_fields=["health_status", "update_datetime"])

            output = StringIO()
            call_command("check_control_plane_manifest", manifest=str(path), strict=True, format="json", stdout=output)

        result = json.loads(output.getvalue())
        self.assertTrue(result["ok"])
        self.assertFalse(result["sync_plan"]["write_enabled"])
        self.assertEqual(result["sync_plan"]["operations"], [])

    def test_fail_on_drift_returns_command_error(self):
        with TemporaryDirectory() as directory:
            path = self._write_manifest(directory)
            plan_path = Path(directory) / "sync-plan.json"
            action = ProcessAction.objects.get(action_code="check.inventory.query")
            action.allow_agent = False
            action.save(update_fields=["allow_agent", "update_datetime"])

            with self.assertRaises(CommandError):
                call_command(
                    "check_control_plane_manifest",
                    manifest=str(path),
                    fail_on_drift=True,
                    plan_output=str(plan_path),
                    stdout=StringIO(),
                )
            plan = json.loads(plan_path.read_text(encoding="utf-8"))

        self.assertFalse(plan["write_enabled"])
        self.assertTrue(plan["requires_admin_confirmation"])
        self.assertTrue(any(item["operation"] == "review_update" for item in plan["operations"]))
