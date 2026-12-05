import json
from unittest.mock import ANY, patch

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from agent_registry.models import McpServer, McpTool, ProcessAction, ProcessActionGrant
from dvadmin.system.models import Users

from .action_executor import ActionExecutionError, execute_process_action
from .models import AgentActionExecution


class ProcessActionExecutorTests(TestCase):
    def setUp(self):
        self.user = Users.objects.create(username="action-executor-user", name="动作用户", is_active=True)

    def _action(self, code="demo.request.submit", **kwargs):
        defaults = {
            "name": "演示申请提交",
            "scene": "demo",
            "system_code": "demo",
            "flow_code": "demo.request",
            "action_kind": "submit",
            "status": "published",
            "risk_level": "write",
            "executor_type": "domain_service",
            "executor_ref": "tests.echo_action",
            "input_schema": {"type": "object", "required": ["value"], "properties": {"value": {"type": "string"}}},
            "confirmation_policy": {"mode": "explicit_phrase", "phrase": "确认执行演示动作"},
            "allow_agent": True,
            "is_enabled": True,
        }
        defaults.update(kwargs)
        action = ProcessAction.objects.create(action_code=code, **defaults)
        ProcessActionGrant.objects.create(action=action, subject_type="user", subject_key=str(self.user.id), effect="allow")
        return action

    def test_domain_action_requires_confirmation_and_replays_idempotently(self):
        self._action()
        calls = []

        def handler(payload, user):
            calls.append((payload, user.id))
            return {"accepted": True, "value": payload["value"]}

        with override_settings(AGENT_ACTION_DOMAIN_HANDLERS={"tests.echo_action": handler}):
            with self.assertRaises(ActionExecutionError) as missing_key:
                execute_process_action(
                    self.user,
                    "demo.request.submit",
                    {"value": "A"},
                    confirmation_phrase="确认执行演示动作",
                )
            self.assertEqual(missing_key.exception.code, "ACTION_IDEMPOTENCY_REQUIRED")
            with self.assertRaises(ActionExecutionError) as raised:
                execute_process_action(self.user, "demo.request.submit", {"value": "A"}, idempotency_key="demo-1")
            self.assertEqual(raised.exception.code, "ACTION_CONFIRMATION_REQUIRED")

            result = execute_process_action(
                self.user,
                "demo.request.submit",
                {"value": "A"},
                confirmation_phrase="确认执行演示动作",
                idempotency_key="demo-1",
            )
            replay = execute_process_action(
                self.user,
                "demo.request.submit",
                {"value": "A"},
                confirmation_phrase="确认执行演示动作",
                idempotency_key="demo-1",
            )

        self.assertEqual(result["status"], "completed")
        self.assertTrue(replay["execution"]["reused"])
        self.assertEqual(len(calls), 1)
        self.assertEqual(AgentActionExecution.objects.filter(action_code="demo.request.submit").count(), 1)

    def test_input_schema_and_authorization_fail_closed(self):
        self._action(code="demo.request.query", risk_level="readonly", confirmation_policy={})
        with override_settings(AGENT_ACTION_DOMAIN_HANDLERS={"tests.echo_action": lambda payload, user: payload}):
            with self.assertRaises(ActionExecutionError) as raised:
                execute_process_action(self.user, "demo.request.query", {"value": 3})
            self.assertEqual(raised.exception.code, "ACTION_INPUT_INVALID")

        ProcessActionGrant.objects.filter(action__action_code="demo.request.query").update(effect="deny")
        with self.assertRaises(ActionExecutionError) as raised:
            execute_process_action(self.user, "demo.request.query", {"value": "ok"})
        self.assertEqual(raised.exception.code, "ACTION_NOT_AUTHORIZED")

    @override_settings(AGENT_ACTION_REST_ROUTES={"tests.rest_action": {"method": "POST", "url": "https://api.example.test/submit"}}, AGENT_ACTION_REST_ALLOWED_HOSTS=("api.example.test",))
    @patch("agent_runtime.action_executor.requests.request")
    def test_rest_action_uses_registered_route_only(self, request):
        action = self._action(code="demo.rest.submit", executor_type="rest_api", executor_ref="tests.rest_action", input_schema={})

        class Response:
            status_code = 200
            content = json.dumps({"ticket": "T-1", "access_token": "must-not-leak"}).encode("utf-8")
            text = content.decode("utf-8")

            @staticmethod
            def json():
                return {"ticket": "T-1", "access_token": "must-not-leak"}

        request.return_value = Response()
        preview = execute_process_action(
            self.user,
            action.action_code,
            {"subject": "预检", "password": "preview-secret"},
            dry_run=True,
        )
        self.assertEqual(preview["status"], "preview")
        request.assert_not_called()

        result = execute_process_action(
            self.user,
            action.action_code,
            {"subject": "测试", "password": "input-secret"},
            confirmation_phrase="确认执行演示动作",
            idempotency_key="rest-1",
        )
        self.assertEqual(result["execution"]["output"], {"ticket": "T-1", "access_token": "[redacted]"})
        execution = AgentActionExecution.objects.get(action_code=action.action_code, idempotency_key="rest-1")
        self.assertEqual(execution.input_payload["password"], "[redacted]")
        self.assertEqual(request.call_args.args[0], "POST")
        self.assertEqual(request.call_args.args[1], "https://api.example.test/submit")
        self.assertEqual(request.call_args.kwargs["json"], {"subject": "测试", "password": "input-secret"})
        self.assertFalse(request.call_args.kwargs["allow_redirects"])
        self.assertEqual(request.call_args.kwargs["timeout"], 20)

    def test_dry_run_rejects_unregistered_domain_adapter(self):
        action = self._action(code="demo.adapter.preflight")

        with self.assertRaises(ActionExecutionError) as raised:
            execute_process_action(self.user, action.action_code, {"value": "预检"}, dry_run=True)

        self.assertEqual(raised.exception.code, "ACTION_ADAPTER_NOT_REGISTERED")

    @override_settings(
        AGENT_ACTION_REST_ROUTES={"tests.rest_action_unconfigured": {"method": "POST", "url": "https://api.example.test/submit"}},
        AGENT_ACTION_REST_ALLOWED_HOSTS=(),
    )
    def test_rest_action_requires_an_explicit_host_allowlist(self):
        action = self._action(
            code="demo.rest.unconfigured",
            executor_type="rest_api",
            executor_ref="tests.rest_action_unconfigured",
            input_schema={},
        )

        with self.assertRaises(ActionExecutionError) as raised:
            execute_process_action(
                self.user,
                action.action_code,
                {"subject": "测试"},
                confirmation_phrase="确认执行演示动作",
                idempotency_key="rest-unconfigured-1",
            )
        self.assertEqual(raised.exception.code, "ACTION_ROUTE_HOST_DENIED")

    def test_mcp_action_reuses_common_executor(self):
        server = McpServer.objects.create(server_code="executor-mcp", name="执行器 MCP", status="active")
        tool = McpTool.objects.create(server=server, tool_code="submit", name="提交", risk_level="write", status="enabled")
        action = self._action(code="demo.mcp.submit", executor_type="mcp_tool", executor_ref="", mcp_tool=tool, input_schema={})
        with patch("agent_runtime.action_executor.call_registered_mcp_tool", return_value={"ok": True}) as call_tool:
            result = execute_process_action(
                self.user,
                action.action_code,
                {"value": "MCP"},
                confirmation_phrase="确认执行演示动作",
                idempotency_key="mcp-1",
            )
        self.assertEqual(result["execution"]["output"], {"ok": True})
        call_tool.assert_called_once_with(
            tool,
            {"value": "MCP"},
            user=self.user,
            action_code="demo.mcp.submit",
            run_id="",
            request_id=call_tool.call_args.kwargs["request_id"],
            trace_id=ANY,
        )

    @override_settings(AGENT_EXECUTION_MODE="experimental", AGENT_ACTION_DOMAIN_HANDLERS={"tests.echo_action": lambda payload, user: {"ok": payload["value"]}})
    def test_experimental_mode_auto_confirms_but_keeps_authorization_and_idempotency(self):
        self._action(code="demo.experimental.submit")
        result = execute_process_action(
            self.user,
            "demo.experimental.submit",
            {"value": "实验"},
            idempotency_key="experimental-1",
        )
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["execution"]["output"], {"ok": "实验"})

    @override_settings(AGENT_EXECUTION_MODE="autonomous", AGENT_ACTION_DOMAIN_HANDLERS={"tests.echo_action": lambda payload, user: {"ok": payload["value"]}})
    def test_autonomous_mode_is_an_explicit_experimental_alias(self):
        self._action(code="demo.autonomous.submit")
        result = execute_process_action(
            self.user,
            "demo.autonomous.submit",
            {"value": "自主"},
            idempotency_key="autonomous-1",
        )
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["execution"]["output"], {"ok": "自主"})

    def test_execute_api_is_available_to_authenticated_user(self):
        self._action(code="demo.api.submit")
        client = APIClient()
        client.force_authenticate(user=self.user)
        with override_settings(AGENT_ACTION_DOMAIN_HANDLERS={"tests.echo_action": lambda payload, user: {"ok": payload["value"]}}):
            response = client.post(
                "/api/agent-runtime/actions/execute/",
                {
                    "action_code": "demo.api.submit",
                    "input": {"value": "API"},
                    "confirmation_phrase": "确认执行演示动作",
                    "idempotency_key": "api-1",
                },
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"]["execution"]["output"], {"ok": "API"})

    def test_execution_list_is_scoped_to_authenticated_owner(self):
        self._action(code="demo.list.submit")
        with override_settings(AGENT_ACTION_DOMAIN_HANDLERS={"tests.echo_action": lambda payload, user: {"ok": True}}):
            execute_process_action(
                self.user,
                "demo.list.submit",
                {"value": "list"},
                confirmation_phrase="确认执行演示动作",
                idempotency_key="list-1",
            )
        client = APIClient()
        client.force_authenticate(user=self.user)
        response = client.get("/api/agent-runtime/action-executions/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"]["total"], 1)
        self.assertEqual(response.data["data"]["items"][0]["action_code"], "demo.list.submit")

        other = Users.objects.create(username="action-executor-other", name="其他动作用户", is_active=True)
        client.force_authenticate(user=other)
        self.assertEqual(client.get("/api/agent-runtime/action-executions/").data["data"]["total"], 0)

    def test_failed_execution_can_retry_with_new_idempotency_key(self):
        action = self._action(code="demo.retry.submit")
        attempts = {"count": 0}

        def handler(payload, user):
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise RuntimeError("temporary downstream failure")
            return {"ok": True}

        with override_settings(AGENT_ACTION_DOMAIN_HANDLERS={"tests.echo_action": handler}):
            with self.assertRaises(ActionExecutionError):
                execute_process_action(
                    self.user,
                    action.action_code,
                    {"value": "retry"},
                    confirmation_phrase="确认执行演示动作",
                    idempotency_key="retry-original",
                )
            failed = AgentActionExecution.objects.get(action_code=action.action_code, idempotency_key="retry-original")
            client = APIClient()
            client.force_authenticate(user=self.user)
            response = client.post(
                f"/api/agent-runtime/action-executions/{failed.execution_id}/retry/",
                {"idempotency_key": "retry-new", "confirmed": True},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"]["execution"]["status"], "completed")
        self.assertEqual(attempts["count"], 2)
