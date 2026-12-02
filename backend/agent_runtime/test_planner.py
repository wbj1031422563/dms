from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from .planner import plan_portal_intent, planner_status, select_intent, synthesize_assistant_answer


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

    @override_settings(AGENT_PLANNER_ENABLED=True, AGENT_PLANNER_MODE="shadow")
    @patch("agent_runtime.planner.plan_portal_intent")
    def test_shadow_mode_never_changes_rule_route(self, planner):
        planner.return_value = {"status": "ok", "mode": "shadow", "intent": "profile", "confidence": 0.99}
        selected, proposal = select_intent("查询我的待办", {}, "task_center")
        self.assertEqual(selected, "task_center")
        self.assertEqual(proposal["intent_source"], "rules_shadow")

    @override_settings(
        AGENT_PLANNER_ENABLED=True,
        AGENT_PLANNER_MODE="hybrid",
        AGENT_PLANNER_PROVIDER="ollama",
        AGENT_PLANNER_MODEL="qwen3.5:4b",
        AGENT_PLANNER_FALLBACK_MODEL="qwen3.5:4b",
        AGENT_RESPONSE_SYNTHESIS_ENABLED=True,
    )
    @patch("agent_runtime.planner._provider_chat")
    def test_synthesizes_only_from_verified_result(self, provider_chat):
        provider_chat.return_value = {"message": {"content": "待办目前为 0 项；耗材目录有 2 条记录。"}, "model": "qwen3.5:4b"}

        result = synthesize_assistant_answer(
            "我有哪些待办？整理一下耗材内容",
            "我分别整理了两部分：待办 0 项；耗材目录 2 条记录。",
            [{"kind": "supply", "title": "中性笔", "quantity": 10}],
            {"intent": "compound_readonly", "parameters": {"subrequests": [{"intent": "task_center"}]}},
            {},
        )

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["answer"], "待办目前为 0 项；耗材目录有 2 条记录。")
        provider_chat.assert_called_once()
