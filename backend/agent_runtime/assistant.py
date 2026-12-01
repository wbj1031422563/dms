"""First-party read-only portal assistant adapter.

This adapter makes the portal conversation page useful before an external LLM
provider is connected. It reuses the same permission-scoped services that are
exposed through the DMS MCP gateway and records every step in Agent Runtime.
The route can later be replaced by an MCP/LLM worker without changing the UI
or the run/event contract.
"""

from __future__ import annotations

import re
from typing import Any

from integration_core.source_registry import build_source_registry
from portal.task_center import build_task_center
from portal.workspace_search import browse_workspace, search_workspace

from .models import AgentRun, AgentRunStatus
from .services import RunTransitionError, append_event, transition_run


ASSISTANT_ROUTE = "portal.assistant.v1"
ASSISTANT_PROVIDER = "internal-dms-readonly"
SEARCH_SCOPE_KEYWORDS = {
    "apps": ("应用", "系统", "入口", "平台"),
    "bulletins": ("公告", "通知", "资讯", "消息"),
}
READ_ONLY_INTENTS = {"task_center", "portal_search", "source_registry", "capability"}
SAFETY_PLAN_KEYWORDS = ("安全计划", "执行计划", "提交前计划", "合规计划")


def _direct_action(text: str, phrases: tuple[str, ...]) -> bool:
    return any(phrase in text for phrase in phrases)


def _classify(message: str, context: dict[str, Any] | None = None) -> str:
    text = message.strip().lower()
    if any(keyword in text for keyword in SAFETY_PLAN_KEYWORDS):
        return "safety_plan"
    if _direct_action(text, ("帮我发起", "我要发起", "发起一个", "创建一个流程", "帮我提交", "我要提交", "直接提交")):
        return "flow_start"
    if _direct_action(text, ("帮我审批", "我要审批", "通过这个", "驳回这个", "同意这个", "拒绝这个")):
        return "approval_action"
    if _direct_action(text, ("修改这个", "删除这个", "更新这个", "保存这个", "帮我修改", "帮我删除", "写入数据")):
        return "business_write"
    if any(keyword in text for keyword in ("待办", "任务", "审批", "处理", "工作", "发起", "提交", "申请", "已办", "已完成")):
        return "task_center"
    if any(keyword in text for keyword in ("我的权限", "权限范围", "能做什么", "可以做什么", "可执行", "允许我")):
        return "capability"
    if any(keyword in text for keyword in ("sso", "单点", "统一登录", "接入", "能力", "来源")):
        return "source_registry"
    if any(keyword in text for keyword in ("系统", "应用", "公告", "通知", "搜索", "查找", "耗材")):
        return "portal_search"
    return "help"


def _action_plan(message: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
    context = context or {}
    last_request = context.get("last_request") if isinstance(context.get("last_request"), dict) else {}
    last_text = str(last_request.get("message") or "")
    combined = f"{message} {last_text}".lower()
    if "耗材" in combined:
        return {
            "action_code": "office_supply.requisition.start",
            "title": "耗材领用申请",
            "risk_level": "confirm",
            "requires_confirmation": True,
            "write_operations": ["创建耗材申请单", "提交流程实例"],
            "steps": [
                {"id": "identity", "label": "确认申请人、部门和数据权限", "mode": "server_read"},
                {"id": "form_schema", "label": "读取耗材领用申请表单和必填字段", "mode": "server_read"},
                {"id": "draft", "label": "生成本地草稿并预填可确定字段", "mode": "draft_only"},
                {"id": "validate", "label": "校验库存、领用范围和字段完整性", "mode": "server_read"},
                {"id": "preview", "label": "展示提交前动作预览和影响范围", "mode": "user_review"},
                {"id": "confirm", "label": "等待用户明确确认", "mode": "user_confirm"},
                {"id": "submit", "label": "确认后调用业务提交接口", "mode": "write_after_confirmation"},
                {"id": "audit", "label": "记录幂等键、结果和审计日志", "mode": "audit"},
            ],
        }
    return {
        "action_code": "business.flow.start",
        "title": "待识别业务流程",
        "risk_level": "confirm",
        "requires_confirmation": True,
        "write_operations": ["创建业务流程", "提交流程实例"],
        "needs_clarification": True,
        "steps": [
            {"id": "identify", "label": "确认具体业务流程和业务系统", "mode": "clarify"},
            {"id": "preview", "label": "展示提交前动作预览和影响范围", "mode": "user_review"},
            {"id": "confirm", "label": "等待用户明确确认", "mode": "user_confirm"},
        ],
    }


def _plan_answer(action_plan: dict[str, Any], prefix: str) -> str:
    steps = action_plan.get("steps", [])
    step_text = "\n".join(f"{index}. {step.get('label', '待定义步骤')}" for index, step in enumerate(steps, 1))
    if action_plan.get("needs_clarification"):
        return f"{prefix}\n请先告诉我需要规划哪个具体业务流程，例如“耗材领用申请”。"
    return (
        f"{prefix}\n安全等级：需确认\n"
        "当前只生成计划，不会执行写入。计划步骤：\n"
        f"{step_text}\n\n需要写入的动作：{'、'.join(action_plan.get('write_operations', []))}。"
    )


def _task_tab(message: str) -> str:
    text = message.strip().lower()
    if any(keyword in text for keyword in ("已办", "已完成", "完成的", "历史", "处理过")):
        return "completed"
    if any(keyword in text for keyword in ("我发起", "我提交", "我创建", "发起的", "提交的", "申请的", "进行中")):
        return "initiated"
    return "pending"


def _search_request(message: str) -> tuple[str, str]:
    text = message.strip().lower()
    bulletin_hit = any(keyword in text for keyword in SEARCH_SCOPE_KEYWORDS["bulletins"])
    app_hit = any(keyword in text for keyword in SEARCH_SCOPE_KEYWORDS["apps"])
    scope = "bulletins" if bulletin_hit and not app_hit else "apps" if app_hit and not bulletin_hit else "all"

    query = text
    for phrase in (
        "查询门户里面有哪些",
        "查询门户中有哪些",
        "查询门户里的",
        "查询门户中的",
        "门户里面有哪些",
        "门户中有哪些",
        "门户里的",
        "门户中的",
        "找一下",
        "查一下",
        "请问",
        "查询",
        "搜索",
        "查找",
        "查看",
        "看看",
        "找",
        "有哪些",
        "相关的",
        "相关",
        "门户",
        "里面",
        "其中",
        "一下",
        "请",
    ):
        query = query.replace(phrase, " ")
    for keyword in SEARCH_SCOPE_KEYWORDS["bulletins"] if scope == "bulletins" else SEARCH_SCOPE_KEYWORDS["apps"] if scope == "apps" else ():
        query = query.replace(keyword, " ")
    return scope, re.sub(r"\s+", " ", query).strip()


def plan_assistant_request(message: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Turn a natural-language portal request into a small, auditable plan."""
    intent = _classify(message, context)
    parameters: dict[str, Any] = {}
    steps: list[dict[str, Any]] = []
    if intent in READ_ONLY_INTENTS:
        policy = {
            "risk_level": "readonly",
            "decision": "allow",
            "requires_confirmation": False,
            "reason": "仅调用权限范围内的查询能力",
        }
    elif intent in {"flow_start", "safety_plan"}:
        parameters["action_plan"] = _action_plan(message, context)
        policy = {
            "risk_level": "confirm",
            "decision": "preview_only",
            "requires_confirmation": True,
            "reason": "发起流程会产生业务状态变化，当前只生成计划，不提交数据",
        }
    elif intent in {"approval_action", "business_write"}:
        policy = {
            "risk_level": "write",
            "decision": "deny",
            "requires_confirmation": True,
            "reason": "审批、修改和删除属于业务写入能力，当前版本未开放",
        }
    else:
        policy = {
            "risk_level": "readonly",
            "decision": "allow",
            "requires_confirmation": False,
            "reason": "未识别到业务写入动作",
        }
    if intent == "task_center":
        parameters["tab"] = _task_tab(message)
        steps.append({"id": "task-list", "tool": "dms_task_center_list", "input": {"tab": parameters["tab"]}})
    elif intent == "portal_search":
        scope, query = _search_request(message)
        parameters.update({"scope": scope, "query": query})
        steps.append({"id": "workspace-search", "tool": "dms_portal_search", "input": parameters.copy()})
    elif intent == "source_registry":
        steps.append({"id": "source-registry", "tool": "dms_source_registry_list", "input": {}})
    elif intent == "capability":
        steps.append({"id": "capability-scope", "tool": "dms_source_registry_list", "input": {}})
    return {"route": ASSISTANT_ROUTE, "intent": intent, "parameters": parameters, "policy": policy, "steps": steps}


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
            publish_at = item.get("publish_at")
            if hasattr(publish_at, "isoformat"):
                publish_at = publish_at.isoformat()
            cards.append(
                {
                    "kind": "bulletin",
                    **{
                        "id": item.get("id"),
                        "title": item.get("title"),
                        "publish_at": publish_at,
                    },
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


def _execute_intent(user, message: str, plan: dict[str, Any]) -> tuple[str, str, list[dict[str, Any]], str | None]:
    intent = plan["intent"]
    if intent == "task_center":
        tab = plan["parameters"]["tab"]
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
        scope = plan["parameters"]["scope"]
        query = plan["parameters"]["query"]
        payload = search_workspace(user, query) if query else browse_workspace(user, scope)
        apps = payload.get("apps", [])
        bulletins = payload.get("bulletins", [])
        if scope == "bulletins":
            answer = f"当前门户中有 {len(bulletins)} 条你可见的公告，结果已按你的权限过滤。"
        elif scope == "apps":
            answer = f"当前门户中有 {len(apps)} 个你可见的应用入口，结果已按你的权限过滤。"
        elif not apps and not bulletins:
            answer = "当前权限范围内没有找到匹配的应用或公告。你可以换一个关键词继续搜索。"
        else:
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

    if intent == "capability":
        payload = build_source_registry(user)
        sources = payload.get("sources", [])
        answer = (
            "当前助手开放的低风险能力包括：查询待办、查询我发起或已完成的事项、搜索门户应用和公告、"
            f"查看统一登录与能力目录（当前可见来源 {len(sources)} 个）。暂不支持发起流程、审批、提交或修改数据；"
            "实际结果仍受 DMS 菜单权限和数据权限控制。"
        )
        return intent, answer, _source_cards(payload), None

    if intent == "flow_start":
        action_plan = plan["parameters"]["action_plan"]
        return (
            intent,
            _plan_answer(action_plan, "我识别到你想发起一个业务流程。"),
            [],
            None,
        )

    if intent == "safety_plan":
        action_plan = plan["parameters"]["action_plan"]
        return intent, _plan_answer(action_plan, "已根据当前会话生成安全计划。"), [], None

    if intent == "approval_action":
        return (
            intent,
            "审批、通过或驳回属于高风险业务动作。当前版本不会替你执行，只能先查询相关待办；后续需要二次确认、审计和必要的增强认证。",
            [],
            None,
        )

    if intent == "business_write":
        return (
            intent,
            "修改、删除或提交数据属于业务写入动作。当前版本已阻断执行，不会改变任何业务数据；后续会按工具风险等级接入确认和幂等校验。",
            [],
            None,
        )

    return (
        intent,
        "我目前可以帮你查询待办任务、搜索门户应用和公告、查看 SSO 及系统能力。你可以直接输入“我有哪些待办”或“找耗材相关系统”。",
        [],
        None,
    )


def execute_portal_assistant(run: AgentRun, user, message: str) -> AgentRun:
    """Execute a permission-scoped assistant request and persist stream events."""
    try:
        context = run.session.context if run.session and isinstance(run.session.context, dict) else {}
        plan = plan_assistant_request(message, context)
        intent = plan["intent"]
        tool_name = plan["steps"][0]["tool"] if plan["steps"] else None
        append_event(run, "plan.created", plan)
        append_event(run, "policy.evaluated", plan["policy"])
        if plan["policy"]["decision"] in {"preview_only", "deny"}:
            append_event(run, "policy.blocked", {"intent": intent, "reason": plan["policy"]["reason"]})
        if tool_name:
            append_event(run, "tool.call", {"tool": tool_name, "intent": intent, "input": plan["steps"][0]["input"]})

        intent, answer, cards, task_tab = _execute_intent(user, message, plan)
        if run.session:
            session_context = dict(run.session.context or {})
            recent = list(session_context.get("recent_requests") or [])
            recent.append({"message": message[:2000], "intent": intent, "risk_level": plan["policy"]["risk_level"]})
            session_context["last_request"] = {
                "message": message[:2000],
                "intent": intent,
                "action_plan": plan["parameters"].get("action_plan"),
            }
            session_context["recent_requests"] = recent[-6:]
            run.session.context = session_context
            run.session.save(update_fields=["context", "last_activity_at", "update_datetime"])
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
            result={
                "answer": answer,
                "intent": intent,
                "cards": cards,
                "plan": plan,
                "policy": plan["policy"],
                "blocked": plan["policy"]["decision"] != "allow",
                "action_plan": plan["parameters"].get("action_plan"),
                **({"tab": task_tab} if task_tab else {}),
            },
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
