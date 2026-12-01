"""First-party read-only portal assistant adapter.

This adapter makes the portal conversation page useful before an external LLM
provider is connected. It reuses the same permission-scoped services that are
exposed through the DMS MCP gateway and records every step in Agent Runtime.
The route can later be replaced by an MCP/LLM worker without changing the UI
or the run/event contract.
"""

from __future__ import annotations

from typing import Any

from integration_core.source_registry import build_source_registry
from portal.task_center import build_task_center
from portal.workspace_search import search_workspace

from .models import AgentRun, AgentRunStatus
from .services import RunTransitionError, append_event, transition_run


ASSISTANT_ROUTE = "portal.assistant.v1"
ASSISTANT_PROVIDER = "internal-dms-readonly"


def _classify(message: str) -> str:
    text = message.strip().lower()
    if any(keyword in text for keyword in ("待办", "任务", "审批", "处理", "工作", "发起", "提交", "申请", "已办", "已完成")):
        return "task_center"
    if any(keyword in text for keyword in ("sso", "单点", "统一登录", "接入", "能力", "来源")):
        return "source_registry"
    if any(keyword in text for keyword in ("系统", "应用", "公告", "通知", "搜索", "查找", "耗材")):
        return "portal_search"
    return "help"


def _task_tab(message: str) -> str:
    text = message.strip().lower()
    if any(keyword in text for keyword in ("已办", "已完成", "完成的", "历史", "处理过")):
        return "completed"
    if any(keyword in text for keyword in ("我发起", "我提交", "我创建", "发起的", "提交的", "申请的", "进行中")):
        return "initiated"
    return "pending"


def _text_chunks(text: str, chunk_size: int = 36) -> list[str]:
    return [text[index : index + chunk_size] for index in range(0, len(text), chunk_size)] or [""]


def _task_cards(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "kind": "task",
            "id": item.get("id"),
            "title": item.get("title"),
            "source": item.get("source"),
            "status": item.get("status"),
            "status_label": item.get("status_label"),
            "can_handle": bool(item.get("can_handle")),
            "target": item.get("target") or {},
        }
        for item in payload.get("items", [])[:6]
        if isinstance(item, dict)
    ]


def _search_cards(payload: dict[str, Any]) -> list[dict[str, Any]]:
    cards = []
    for item in payload.get("apps", [])[:6]:
        if isinstance(item, dict):
            cards.append(
                {
                    "kind": "app",
                    **{
                        key: item.get(key)
                        for key in ("id", "name", "system_code", "access_mode", "verification_status")
                        if key in item
                    },
                }
            )
    for item in payload.get("bulletins", [])[:6]:
        if isinstance(item, dict):
            cards.append(
                {
                    "kind": "bulletin",
                    **{key: item.get(key) for key in ("id", "title", "publish_at") if key in item},
                }
            )
    return cards


def _source_cards(payload: dict[str, Any]) -> list[dict[str, Any]]:
    cards = []
    for item in payload.get("sources", [])[:8]:
        if not isinstance(item, dict):
            continue
        capabilities = [
            {
                "code": capability.get("code"),
                "status": capability.get("status"),
                "status_label": capability.get("status_label"),
            }
            for capability in item.get("capabilities", [])
            if isinstance(capability, dict)
        ]
        cards.append(
            {
                "kind": "source",
                "source_code": item.get("source_code"),
                "name": item.get("name"),
                "enabled": item.get("enabled"),
                "capabilities": capabilities,
            }
        )
    return cards


def _execute_intent(user, message: str) -> tuple[str, str, list[dict[str, Any]], str | None]:
    intent = _classify(message)
    if intent == "task_center":
        tab = _task_tab(message)
        payload = build_task_center(user, tab)
        task_count = payload.get("counts", {}).get(tab, len(payload.get("items", [])))
        if tab == "completed":
            answer = f"我找到 {task_count} 项你已完成或已处理的事项，结果已按你的权限整理。"
        elif tab == "initiated":
            answer = f"我找到 {task_count} 项你发起或提交的流程，结果已按你的权限整理。"
        elif task_count:
            answer = f"你当前有 {task_count} 项待处理任务。我已经按权限整理了最近的任务，可以从下方卡片继续处理。"
        else:
            answer = "你当前没有待处理任务。我也可以继续帮你查看已发起或已完成事项。"
        return intent, answer, _task_cards(payload), tab

    if intent == "portal_search":
        payload = search_workspace(user, message)
        apps = payload.get("apps", [])
        bulletins = payload.get("bulletins", [])
        answer = f"我找到 {len(apps)} 个相关应用和 {len(bulletins)} 条相关公告，结果已按你的门户权限过滤。"
        return intent, answer, _search_cards(payload), None

    if intent == "source_registry":
        payload = build_source_registry(user)
        sources = payload.get("sources", [])
        ready = sum(
            1
            for item in sources
            if any(
                isinstance(capability, dict) and capability.get("status") == "ready"
                for capability in item.get("capabilities", [])
            )
        )
        answer = f"当前可见来源共 {len(sources)} 个，其中 {ready} 个至少有一项能力已就绪。"
        return intent, answer, _source_cards(payload), None

    return (
        intent,
        "我目前可以帮你查询待办任务、搜索门户应用和公告、查看 SSO 及系统能力。你可以直接输入“我有哪些待办”或“找耗材相关系统”。",
        [],
        None,
    )


def execute_portal_assistant(run: AgentRun, user, message: str) -> AgentRun:
    """Execute a permission-scoped assistant request and persist stream events."""
    try:
        intent = _classify(message)
        tool_by_intent = {
            "task_center": "dms_task_center_list",
            "portal_search": "dms_portal_search",
            "source_registry": "dms_source_registry_list",
        }
        tool_name = tool_by_intent.get(intent)
        if tool_name:
            append_event(run, "tool.call", {"tool": tool_name, "intent": intent})

        intent, answer, cards, task_tab = _execute_intent(user, message)
        if tool_name:
            append_event(
                run,
                "tool.result",
                {"tool": tool_name, "intent": intent, "card_count": len(cards), **({"tab": task_tab} if task_tab else {})},
            )

        for chunk in _text_chunks(answer):
            append_event(run, "output.delta", {"text": chunk, "format": "text"})

        return transition_run(
            run,
            AgentRunStatus.COMPLETED,
            result={"answer": answer, "intent": intent, "cards": cards, **({"tab": task_tab} if task_tab else {})},
        )
    except RunTransitionError:
        raise
    except Exception:
        return transition_run(
            run,
            AgentRunStatus.FAILED,
            reason="assistant_execution_failed",
            error_code="ASSISTANT_EXECUTION_FAILED",
            result={"answer": "智能助手暂时无法完成这次查询，请稍后重试。"},
        )
