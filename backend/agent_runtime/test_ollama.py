from unittest.mock import Mock, patch

from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from dvadmin.system.models import Users

from .ollama import OllamaClient, OllamaSettings, _safe_tool_call


class OllamaAdapterTests(SimpleTestCase):
    def test_prefers_configured_qwen3_and_skips_legacy_chat_model(self):
        client = OllamaClient(OllamaSettings(True, "http://ollama", "qwen:14b", "qwen3:14b", "bge-m3", 1))
        selected, source = client.resolve_chat_model(["qwen:14b", "qwen3:4b"])
        self.assertEqual(selected, "qwen3:4b")
        self.assertEqual(source, "newer_local_fallback")

    def test_parses_native_tool_call_arguments(self):
        call = _safe_tool_call(
            {
                "tool_calls": [
                    {"id": "call-1", "function": {"name": "dms_task_center_list", "arguments": '{"tab":"pending"}'}}
                ]
            }
        )
        self.assertEqual(call["name"], "dms_task_center_list")
        self.assertEqual(call["arguments"], {"tab": "pending"})

    @override_settings(
        OLLAMA_ENABLED=True,
        OLLAMA_BASE_URL="http://127.0.0.1:11434",
        OLLAMA_CHAT_MODEL="qwen3:4b",
        OLLAMA_PLANNER_MODEL="qwen3.5:4b",
        OLLAMA_EMBEDDING_MODEL="bge-m3:latest",
    )
    @patch("agent_runtime.ollama.requests.request")
    def test_chat_sends_native_tools_without_executing_them(self, request):
        response = Mock(status_code=200)
        response.json.return_value = {
            "model": "qwen3:4b",
            "done": True,
            "message": {"role": "assistant", "tool_calls": []},
        }
        request.return_value = response
        client = OllamaClient()
        client.chat([{"role": "user", "content": "查询我的待办"}], tools=[{"type": "function"}], think=False)
        payload = request.call_args.kwargs["json"]
        self.assertEqual(payload["model"], "qwen3:4b")
        self.assertEqual(payload["tools"], [{"type": "function"}])
        self.assertFalse(payload["think"])


class OllamaProbeApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = Users.objects.create(username="ollama-probe-user", name="Ollama 测试用户", is_active=True)
        self.client.force_authenticate(user=self.user)

    @patch("agent_runtime.views.probe_ollama")
    def test_probe_endpoint_is_authenticated_and_returns_provider_report(self, probe):
        probe.return_value = {"provider": "ollama", "status": "healthy", "selected_chat_model": "qwen3:4b"}
        response = self.client.get("/api/agent-runtime/ollama/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"]["selected_chat_model"], "qwen3:4b")
