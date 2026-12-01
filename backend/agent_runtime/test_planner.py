from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from .planner import plan_portal_intent, planner_status


class PortalPlannerTests(SimpleTestCase):
    @override_settings(
        AGENT_PLANNER_ENABLED=True,
        AGENT_PLANNER_MODE="hybrid",
        AGENT_PLANNER_PROVIDER="ollama",
        AGENT_PLANNER_MODEL="qwen3.5:4b",
    )
    @patch("agent_runtime.planner._provider_chat")
    def test_parses_structured_intent_proposal(self, provider_chat):
        provider_chat.return_value = {
            "message": {
                "tool_calls": [
                    {
                        "id": "call-1",
                        "function": {
                            "name": "dms_plan_portal_request",
                            "arguments": {"intent": "task_center", "confidence": 0.9},
                        },
                    }
                ]
            }
        }

        result = plan_portal_intent("帮我看看我的待办", {})

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["intent"], "task_center")
        self.assertEqual(result["provider"], "ollama")
        provider_chat.assert_called_once()

    @override_settings(AGENT_PLANNER_ENABLED=False)
    def test_disabled_planner_reports_safe_fallback(self):
        result = plan_portal_intent("查询我的待办", {})
        self.assertEqual(result["status"], "disabled")
        self.assertEqual(planner_status()["fallback"], "deterministic_rules")
