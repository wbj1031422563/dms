"""First-party read-only portal assistant adapter.

This adapter makes the portal conversation page useful before an external LLM
provider is connected. It reuses the same permission-scoped services that are
exposed through the DMS MCP gateway and records every step in Agent Runtime.
The route can later be replaced by an MCP/LLM worker without changing the UI
or the run/event contract.
"""

from __future__ import annotations

import re
import json
import time
from types import SimpleNamespace
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.conf import settings
from django.db import transaction
from django.db.utils import OperationalError, ProgrammingError
from django.db.models import Q
from rest_framework import serializers

from business_flow.modules.office_supplies.dict_category import office_supply_category_label
from business_flow.modules.office_supplies.models import OfficeSupply, OfficeSupplyRequisition
from business_flow.modules.office_supplies.serializers import OfficeSupplyRequisitionCreateUpdateSerializer
from business_flow.modules.office_supplies.services import submit_requisition_for_agent
from dvadmin.gallery.models import GalleryAlbum, GalleryImage
from dvadmin.gallery.storage import build_gallery_file_url
from agent_registry.action_services import authorize_process_action, build_agent_action_catalog, get_process_action
from agent_registry.mcp_client import McpClientError, call_registered_mcp_tool
from agent_registry.models import McpTool
from integration_core.source_registry import build_source_registry
from portal.task_center import build_task_center
from portal.workspace_search import browse_workspace, search_workspace
from dvadmin.system.models import Dept

from .models import AgentRun, AgentRunStatus
from .action_executor import (
    ActionExecutionError,
    can_auto_execute_authorized_action,
    execute_process_action,
    get_execution_mode,
    is_assisted_execution,
    is_experimental_execution,
)
from .planner import select_intent, synthesize_assistant_answer
from .probe import build_capability_probe
from .route_registry import (
    BUILTIN_NAVIGATION_TARGETS,
    _safe_schema,
    build_assistant_route_catalog,
    find_readonly_mcp_route,
    find_readonly_subsystem_api_route,
    suggest_navigation_routes,
    validate_assistant_route_request,
)
from sso_apps.capability_executor import SubsystemApiError, call_readonly_capability
from .services import RunTransitionError, append_event, transition_run
from .tool_registry import validate_tool_request


ASSISTANT_ROUTE = "portal.assistant.v1"
ASSISTANT_PROVIDER = "internal-dms-policy-runtime"
SEARCH_SCOPE_KEYWORDS = {
    "apps": ("应用", "系统", "入口", "平台"),
    "bulletins": ("公告", "通知", "资讯", "消息"),
}
READ_ONLY_INTENTS = {
    "assistant_identity",
    "action_catalog",
    "compound_readonly",
    "profile",
    "navigation",
    "task_center",
    "portal_search",
    "source_registry",
    "capability",
    "office_supply_catalog",
    "office_supply_requisitions",
    "knowledge_query",
    "knowledge_datasets",
    "knowledge_chats",
    "knowledge_documents",
    "knowledge_document_preview",
    "knowledge_chat_query",
    "gallery_search",
    "page_capability",
    "page_context_query",
    "subsystem_api_query",
}
NAVIGATION_VERBS = (
    "打开",
    "进入",
    "跳转到",
    "前往",
    "带我去",
    "导航到",
    "去看看",
    "去",
    "返回",
    "回到",
    "回首页",
    "回主页",
    "切回首页",
    "切换到",
    "切到",
)
# Keep the deterministic fallback and the route catalog on the same semantic
# dictionary.  Dynamic menu routes are still filtered by the current user.
NAVIGATION_TARGETS = BUILTIN_NAVIGATION_TARGETS
SAFETY_PLAN_KEYWORDS = ("安全计划", "执行计划", "提交前计划", "合规计划")
DRAFT_SAVE_KEYWORDS = ("确认保存草稿", "确认创建草稿", "保存草稿")
FLOW_CONFIRM_KEYWORDS = ("确认", "继续", "下一步", "开始填写")
SUBMIT_REQUEST_KEYWORDS = ("提交审批", "提交耗材申请", "提交这个申请", "提交申请", "送审")
SUBMIT_CONFIRM_KEYWORDS = ("确认提交耗材申请", "确认提交申请", "确认提交", "确定提交", "现在提交")
CAPABILITY_PROBE_KEYWORDS = (
    "能力探测",
    "探测能力",
    "探测",
    "能力清单",
    "agent 能力",
    "模拟执行",
    "试运行",
    "dry-run",
    "dry run",
    "感知模块",
    "信号提纯",
    "记忆模块",
    "规划模块",
)
CONTEXTUAL_READ_FOLLOW_UPS = (
    "再查",
    "继续查",
    "换个关键词",
    "换一个关键词",
    "换个说法",
    "详细一点",
    "详细看看",
    "展开来源",
    "再看看",
)
KNOWLEDGE_QUERY_KEYWORDS = (
    "知识库",
    "知识检索",
    "知识问答",
    "制度",
    "规范",
    "操作手册",
    "用户手册",
    "操作指南",
    "文档中",
    "政策",
    "标准",
    "规章",
    "SOP",
    "RAGFlow",
)
IDENTITY_KEYWORDS = ("你是谁", "你是什么", "介绍一下自己", "你能做什么", "你可以做什么")
ACTION_CATALOG_KEYWORDS = (
    "我能发起哪些流程",
    "我可以发起哪些流程",
    "有哪些流程可以发起",
    "可以发起什么流程",
    "能发起什么流程",
    "我能管理哪些流程",
    "可以管理什么流程",
    "我的业务权限",
    "动作目录",
    "可用流程",
)
ACTION_EXECUTE_KEYWORDS = ("执行动作", "调用动作", "运行动作", "执行流程动作", "调用流程动作")
ACTION_CODE_PATTERN = re.compile(r"(?<![a-z0-9])[a-z][a-z0-9_-]{1,63}(?:\.[a-z0-9_-]{1,63})+(?![a-z0-9])")
LOW_RISK_AUTO_ACTIONS = frozenset({"office_supply.requisition.start"})


def _direct_action(text: str, phrases: tuple[str, ...]) -> bool:
    return any(phrase in text for phrase in phrases)


def _page_assistant_user_message(message: str) -> str:
    """Remove the display-only page prefix added by the floating assistant."""
    text = str(message or "").strip()
    marker = "用户问题："
    return text.rsplit(marker, 1)[-1].strip() if marker in text else text


def _navigation_match_text(value: Any) -> str:
    """Make route titles and natural language comparable across punctuation."""
    return re.sub(r"[\s\-_/\\，。！？?：:、,;；（）()【】\[\]]+", "", str(value or "").casefold())


def _navigation_target(message: str, user=None, route_code: str = "") -> dict[str, Any] | None:
    """Resolve registered first-party pages and user-visible menu entries only."""
    text = _page_assistant_user_message(message).lower()
    compact_text = _navigation_match_text(text)
    if not any(verb in text for verb in NAVIGATION_VERBS) and not str(route_code or "").strip():
        return None

    # Deterministic aliases remain the fastest and most reliable path.  The
    # longest matching phrase wins so “图库管理” is not accidentally treated
    # as the shorter “图库” route.
    fixed_matches: list[tuple[int, dict[str, Any]]] = []
    for aliases, target in NAVIGATION_TARGETS:
        for alias in aliases:
            alias_text = _navigation_match_text(alias)
            if alias_text and alias_text in compact_text:
                fixed_matches.append((len(alias_text), dict(target)))
    if fixed_matches:
        return max(fixed_matches, key=lambda item: item[0])[1]
    if user is None:
        return None
    try:
        route_catalog = build_assistant_route_catalog(user, limit=500)
        routes = [
            route
            for route in route_catalog.get("routes", [])
            if isinstance(route, dict) and route.get("intent") == "navigation"
        ]

        # The model may propose a route identifier, but it is only a hint. It
        # must resolve to the same user-scoped catalog that the fallback uses.
        requested_route = str(route_code or "").strip()
        if requested_route:
            for route in routes:
                target = route.get("target") if isinstance(route.get("target"), dict) else {}
                candidate_codes = {
                    str(route.get("code") or "").strip(),
                    str(route.get("route_code") or "").strip(),
                    str(target.get("path") or "").strip(),
                }
                if requested_route not in candidate_codes:
                    continue
                path = str(target.get("path") or route.get("route_code") or "").strip()
                if path.startswith("/") and not path.startswith("//") and not "://" in path:
                    return {
                        **target,
                        "path": path,
                        "title": str(target.get("title") or route.get("title") or "目标页面"),
                        "source": target.get("source") or route.get("source") or "portal_menu",
                        "authorized": target.get("authorized", route.get("source") == "portal_menu"),
                    }

        candidates: list[tuple[int, dict[str, Any]]] = []
        for route in routes:
            if not isinstance(route, dict) or route.get("intent") != "navigation" or route.get("source") != "portal_menu":
                continue
            target = route.get("target") if isinstance(route.get("target"), dict) else {}
            menu_name = str(route.get("title") or target.get("title") or "").strip()
            menu_path = str(target.get("path") or route.get("route_code") or "").strip()
            aliases = [menu_name, menu_path, *(route.get("aliases") or [])]
            if not menu_path or not re.fullmatch(r"/[a-zA-Z0-9._~-]+(?:/[a-zA-Z0-9._~-]+)*/?", menu_path):
                continue
            for alias in aliases:
                alias_text = _navigation_match_text(alias)
                if alias_text and alias_text in compact_text:
                    candidates.append(
                        (
                            len(alias_text),
                            {
                                **target,
                                "path": menu_path,
                                "title": menu_name,
                                "source": "portal_menu",
                                "authorized": True,
                            },
                        )
                    )
        if candidates:
            return max(candidates, key=lambda item: item[0])[1]
    except (AttributeError, OperationalError, ProgrammingError, TypeError, ValueError):
        return None
    return None


def _looks_like_navigation_request(message: str) -> bool:
    """Recognize a navigation request even when its target is not registered.

    Keeping this separate from ``_navigation_target`` lets the assistant return
    an actionable explanation for an unknown page instead of falling through to
    the generic help answer.
    """
    text = _page_assistant_user_message(message).lower()
    return any(verb in text for verb in NAVIGATION_VERBS)


def _gallery_query(message: str) -> str:
    """Extract a human-friendly album/image keyword from a gallery request."""
    text = _page_assistant_user_message(message).lower()
    text = re.sub(r"^(?:请|请帮我|帮我|麻烦|我想|帮忙)\s*", "", text)
    text = re.sub(r"(?:图库中心|图库|图片库|相册库)", " ", text)
    text = re.sub(r"(?:打开|进入|跳转到|前往|导航到|找到|找一下|查找|搜索|检索|筛选|看看|查看)", " ", text)
    text = re.sub(r"(?:里面|其中|当中|中|里|的|相册|照片|图片|图像|媒体)", " ", text)
    text = re.sub(r"[，。！？?：:、,;；\s]+", " ", text).strip()
    return text[:80]


def _looks_like_gallery_request(message: str) -> bool:
    text = _page_assistant_user_message(message).lower()
    has_gallery = any(keyword in text for keyword in ("图库", "图片库", "相册库", "图库中心"))
    has_specific_target = any(keyword in text for keyword in ("相册", "照片", "图片", "图像", "媒体")) or bool(_gallery_query(message))
    return has_gallery and has_specific_target


def _last_action_plan(context: dict[str, Any] | None) -> dict[str, Any]:
    context = context or {}
    last_request = context.get("last_request")
    if not isinstance(last_request, dict):
        return {}
    action_plan = last_request.get("action_plan")
    return action_plan if isinstance(action_plan, dict) else {}


def _has_action_context(context: dict[str, Any] | None) -> bool:
    return bool(_last_action_plan(context).get("action_code"))


def _last_draft(context: dict[str, Any] | None) -> dict[str, Any]:
    draft = (context or {}).get("draft")
    return draft if isinstance(draft, dict) else {}


def _last_pending_action(context: dict[str, Any] | None) -> dict[str, Any]:
    pending = (context or {}).get("pending_action")
    return pending if isinstance(pending, dict) else {}


def _extract_action_code(message: str) -> str:
    matches = ACTION_CODE_PATTERN.findall(str(message or "").lower())
    return matches[0] if matches else ""


def _extract_action_input(message: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
    pending = _last_pending_action(context)
    previous = pending.get("input") if isinstance(pending.get("input"), dict) else {}
    text = str(message or "")
    match = re.search(r"(?:参数|入参|输入)\s*[:：]\s*(\{.*\})\s*$", text, flags=re.DOTALL)
    if not match:
        return dict(previous)
    try:
        value = json.loads(match.group(1))
    except (TypeError, ValueError):
        return dict(previous)
    return value if isinstance(value, dict) else dict(previous)


def _missing_action_fields(schema: dict[str, Any] | None, payload: dict[str, Any]) -> list[dict[str, str]]:
    """Return required top-level fields without executing the action."""
    schema = schema if isinstance(schema, dict) else {}
    if schema.get("type") != "object":
        return []
    properties = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    missing = []
    for field_name in schema.get("required") or []:
        key = str(field_name)
        if key in payload and payload.get(key) not in (None, ""):
            continue
        description = properties.get(key) if isinstance(properties.get(key), dict) else {}
        missing.append({"name": key, "label": str(description.get("title") or description.get("description") or key)[:120]})
    return missing


def _action_confirmation_matches(message: str, authorization: dict[str, Any]) -> bool:
    policy = authorization.get("confirmation_policy") if isinstance(authorization, dict) else {}
    phrase = str((policy or {}).get("phrase") or "").strip()
    text = str(message or "").strip()
    return bool(phrase and phrase in text) or (not phrase and text in {"确认执行", "确认调用", "确认发起"})


def _looks_like_form_details(text: str) -> bool:
    return any(keyword in text for keyword in ("耗材：", "耗材:", "物品：", "物品:", "数量", "领用原因", "用途"))


def _looks_like_compound_readonly(message: str) -> bool:
    """Recognize safe multi-query requests before the single-intent router."""
    text = message.strip().lower()
    has_task = any(keyword in text for keyword in ("待办", "任务", "已办", "已完成", "工作事项"))
    has_supply = any(keyword in text for keyword in ("耗材", "库存", "耗材内容", "耗材目录", "耗材台账"))
    has_write = any(keyword in text for keyword in ("发起", "创建", "新建", "提交", "修改", "删除", "保存", "确认提交"))
    return has_task and has_supply and not has_write


PAGE_MCP_ROUTE_RULES = (
    # Keep the first choice on the structured Playwright snapshot. DevTools
    # and the accessibility-specific tools are fallbacks when that server is
    # unavailable or its policy has been changed by an administrator.
    (
        ("页面结构", "页面元素", "页面快照", "可访问性", "页面内容结构", "页面有哪些按钮", "页面有哪些字段"),
        ("browser_snapshot", "take_snapshot", "get_accessibility_snapshot"),
    ),
    (
        ("控制台错误", "控制台报错", "浏览器报错", "页面报错", "console 错误", "console 报错"),
        ("browser_console_messages", "list_console_messages"),
    ),
    (
        ("网络请求", "接口请求", "请求记录", "network 请求", "网络错误"),
        ("browser_network_requests", "list_network_requests"),
    ),
    (
        ("页面截图", "当前页面截图", "截取当前页面", "截图当前页面", "页面预览"),
        ("browser_take_screenshot", "take_screenshot"),
    ),
)


def _page_mcp_route(message: str, user=None) -> dict[str, Any] | None:
    """Resolve common page-diagnostic language to a discovered read-only MCP route.

    This deterministic bridge is intentionally small. The model can still
    choose any route exposed in ``available_routes``, while common page
    requests remain reliable when a local model returns ``help`` or an
    unrelated intent instead of the structured tool proposal.
    """
    if user is None:
        return None
    text = _page_assistant_user_message(message).casefold()
    matched_tools: tuple[str, ...] | None = None
    for phrases, tool_codes in PAGE_MCP_ROUTE_RULES:
        if any(phrase.casefold() in text for phrase in phrases):
            matched_tools = tool_codes
            break
    if not matched_tools:
        return None
    try:
        routes = build_assistant_route_catalog(user, limit=500).get("routes", [])
    except (AttributeError, OperationalError, ProgrammingError, TypeError, ValueError):
        return None
    candidates = [
        item
        for item in routes
        if isinstance(item, dict)
        and item.get("executor_type") == "mcp_tool"
        and item.get("model_discoverable") is True
        and str(item.get("source") or "").startswith("mcp:page.")
    ]
    for tool_code in matched_tools:
        route = next((item for item in candidates if item.get("tool_code") == tool_code), None)
        if route:
            return {"route_code": str(route.get("code") or ""), "tool_arguments": {}}
    return None


def _subsystem_api_route_request(message: str, user=None) -> dict[str, Any] | None:
    """Match a natural-language read request to a registered subsystem API."""
    if user is None:
        return None
    text = _page_assistant_user_message(message).casefold()
    if not any(keyword in text for keyword in ("查询", "查看", "搜索", "检索", "查一下", "有多少", "哪些", "找")):
        return None
    try:
        routes = build_assistant_route_catalog(user, limit=500).get("routes", [])
    except (AttributeError, OperationalError, ProgrammingError, TypeError, ValueError):
        return None
    candidates = []
    for route in routes:
        if not isinstance(route, dict) or route.get("executor_type") != "subsystem_api" or route.get("model_discoverable") is False:
            continue
        aliases = [str(item).strip().casefold() for item in route.get("aliases") or [] if str(item).strip()]
        matched = [alias for alias in aliases if len(alias) >= 2 and alias in text]
        if matched:
            candidates.append((max(map(len, matched)), route))
    if not candidates:
        return None
    _, route = max(candidates, key=lambda item: item[0])
    schema = route.get("input_schema") if isinstance(route.get("input_schema"), dict) else {}
    properties = schema.get("properties") if isinstance(schema.get("properties"), dict) else {
        key: value for key, value in schema.items() if isinstance(value, dict)
    }
    query = text
    for phrase in ("请帮我", "帮我", "麻烦", "查询", "查看", "搜索", "检索", "查一下", "找一下", "告诉我", "有多少", "哪些", "当前", "中的", "里面的", "里面", "库存中"):
        query = query.replace(phrase, " ")
    for alias in route.get("aliases") or []:
        if str(alias).strip():
            query = query.replace(str(alias).casefold(), " ")
    query = re.sub(r"[，。！？?：:、,;；\s]+", " ", query).strip()[:240]
    arguments: dict[str, Any] = {}
    for key in ("keyword", "query", "search", "name", "text"):
        if key in properties and query:
            arguments[key] = query
            break
    return {"route_code": str(route.get("code") or ""), "tool_arguments": arguments}


PAGE_CONTROL_EXPLICIT_VERBS = ("点击", "点一下", "按一下", "按下", "选择", "勾选", "展开", "收起", "关闭")
PAGE_CONTROL_CONFIRM_KEYWORDS = ("删除", "批量删除", "提交", "保存", "导入", "发送", "审批", "通过", "驳回", "确认")


def _page_control_request(message: str, context: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Resolve an explicit button command against the client-observed controls.

    The server only returns a safe control reference. It never receives or
    executes a selector, script, URL, or arbitrary browser command.
    """
    page_context = context.get("page_context") if isinstance(context, dict) else {}
    interactive = page_context.get("interactive") if isinstance(page_context, dict) else []
    if not isinstance(interactive, list) or not interactive:
        return None
    text = _page_assistant_user_message(message).strip()
    normalized_text = _navigation_match_text(text)
    explicit = any(verb in text for verb in PAGE_CONTROL_EXPLICIT_VERBS)
    direct_match = any(
        isinstance(item, dict)
        and item.get("name")
        and _navigation_match_text(text.rstrip("按钮")) == _navigation_match_text(item.get("name"))
        for item in interactive
    )
    if not explicit and not direct_match:
        return None

    ordinal = None
    ordinal_match = re.search(r"第\s*(一|二|三|四|五|六|七|八|九|十|\d+)\s*个", text)
    if ordinal_match:
        raw = ordinal_match.group(1)
        ordinal_map = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
        ordinal_number = ordinal_map.get(raw)
        if ordinal_number is None and raw.isdigit():
            ordinal_number = int(raw)
        ordinal = ordinal_number - 1 if ordinal_number else None

    matches = []
    for index, item in enumerate(interactive[:60]):
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        name_key = _navigation_match_text(name)
        if not name_key:
            continue
        if name_key in normalized_text or normalized_text == name_key:
            matches.append(
                {
                    "key": str(item.get("key") or f"control-{index}"),
                    "index": int(item.get("index", index)) if str(item.get("index", index)).isdigit() else index,
                    "role": str(item.get("role") or "button")[:40],
                    "name": name[:160],
                    "type": str(item.get("type") or "")[:40],
                    "disabled": bool(item.get("disabled")),
                }
            )
    if ordinal is not None and 0 <= ordinal < len(matches):
        matches = [matches[ordinal]]
    if not matches:
        return {"status": "not_found", "action": "click", "requested": text[:160]}
    if len(matches) > 1:
        return {
            "status": "ambiguous",
            "action": "click",
            "requested": text[:160],
            "candidates": matches[:8],
        }
    control = matches[0]
    control["status"] = "blocked" if control["disabled"] else "ready"
    control["risk_level"] = "confirm" if any(keyword in control["name"] for keyword in PAGE_CONTROL_CONFIRM_KEYWORDS) else "readonly"
    return control


PAGE_CONTEXT_QUERY_TERMS = ("当前页面", "这个页面", "页面上", "这里", "表格", "列表", "记录", "数据", "内容", "字段", "多少", "有几", "哪些", "状态")
PAGE_CAPABILITY_KEYWORDS = ("当前页面能做什么", "这个页面能做什么", "当前页面有哪些功能", "当前页面有哪些能力", "页面能力", "页面有哪些功能", "页面有哪些按钮", "可用功能", "这里能做什么")


def _page_capability_request(message: str, context: dict[str, Any] | None = None) -> dict[str, Any] | None:
    page_context = context.get("page_context") if isinstance(context, dict) else {}
    if not isinstance(page_context, dict) or not (page_context.get("path") or page_context.get("title") or page_context.get("interactive") or page_context.get("tables")):
        return None
    text = _page_assistant_user_message(message).strip().lower()
    if not any(keyword in text for keyword in PAGE_CAPABILITY_KEYWORDS):
        return None
    return {
        "path": str(page_context.get("path") or "")[:240],
        "title": str(page_context.get("title") or "当前页面")[:160],
    }


def _page_context_query_request(message: str, context: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Recognize a read-only question about the currently visible page.

    Domain adapters (inventory, gallery, tasks, knowledge) remain higher
    priority. This fallback makes ordinary list/detail pages queryable without
    inventing a new API for every route.
    """
    page_context = context.get("page_context") if isinstance(context, dict) else {}
    if not isinstance(page_context, dict) or not (page_context.get("text") or page_context.get("tables")):
        return None
    text = _page_assistant_user_message(message).strip()
    if not text or _page_control_request(message, context) or _looks_like_navigation_request(message) or _looks_like_gallery_request(message):
        return None
    if _page_mcp_route(message, user=None) or _looks_like_knowledge_query(message):
        return None
    path = str(page_context.get("path") or "")
    lowered = text.lower()
    # The inventory adapter has stronger permission-aware and unit-aware
    # behavior, so let it handle supply questions instead of this fallback.
    if path.startswith("/office_supply_catalog") and any(keyword in lowered for keyword in ("耗材", "库存", "台笔", "签字笔", "有几", "多少", "剩余")):
        return None
    if not any(term in text for term in PAGE_CONTEXT_QUERY_TERMS):
        return None
    return {"query": text[:240], "path": path[:240], "title": str(page_context.get("title") or "当前页面")[:160]}


def _page_context_query_keywords(query: str) -> list[str]:
    cleaned = str(query or "")
    for phrase in ("当前页面", "这个页面", "页面上", "请问", "帮我", "查询", "查看", "找一下", "告诉我", "有哪些", "有多少", "有几条", "有几项", "记录", "数据", "内容", "列表", "表格", "字段", "吗", "？", "?"):
        cleaned = cleaned.replace(phrase, " ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return []
    tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9_.-]*|[\u4e00-\u9fff]{2,}", cleaned)
    return [token[:80] for token in tokens if token not in {"当前", "页面", "这里", "里面", "中的", "的"}][:8]


def _page_context_lookup(page_context: dict[str, Any], query: str) -> dict[str, Any]:
    """Search only the sanitized, currently visible page snapshot."""
    keywords = _page_context_query_keywords(query)
    tables = page_context.get("tables") if isinstance(page_context.get("tables"), list) else []
    matches = []
    for table_index, table in enumerate(tables[:20]):
        if not isinstance(table, dict):
            continue
        headers = [str(value or "").strip()[:120] for value in (table.get("headers") or [])[:30]]
        rows = table.get("rows") if isinstance(table.get("rows"), list) else []
        for row_index, row in enumerate(rows[:80]):
            if not isinstance(row, list):
                continue
            values = [str(value or "").strip()[:240] for value in row[:30]]
            row_text = " | ".join(value for value in values if value)
            if row_text and (not keywords or any(keyword.casefold() in row_text.casefold() for keyword in keywords)):
                matches.append({"table": table.get("key") or f"table-{table_index}", "row": row_index, "headers": headers, "values": values})
    visible_text = re.sub(r"\s+", " ", str(page_context.get("text") or "").strip())[:5000]
    if keywords and not matches:
        visible_match = any(keyword.casefold() in visible_text.casefold() for keyword in keywords)
    else:
        visible_match = bool(visible_text)
    return {"query": query[:240], "keywords": keywords, "matches": matches[:30], "visible_match": visible_match, "visible_text": visible_text[:1800], "title": str(page_context.get("title") or "当前页面")[:160], "path": str(page_context.get("path") or "")[:240]}


def _page_capability_snapshot(user, page_context: dict[str, Any] | None) -> dict[str, Any]:
    """Build a safe, user-scoped capability view for the current page."""
    page_context = page_context if isinstance(page_context, dict) else {}
    path = str(page_context.get("path") or "")[:240]
    title = str(page_context.get("title") or "当前页面")[:160]
    interactive = page_context.get("interactive") if isinstance(page_context.get("interactive"), list) else []
    controls = []
    for index, item in enumerate(interactive[:40]):
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()[:160]
        if not name:
            continue
        risk_level = "confirm" if any(keyword in name for keyword in PAGE_CONTROL_CONFIRM_KEYWORDS) else "readonly"
        controls.append(
            {
                "key": str(item.get("key") or f"control-{index}"),
                "name": name,
                "role": str(item.get("role") or "button")[:40],
                "type": str(item.get("type") or "")[:40],
                "disabled": bool(item.get("disabled")),
                "risk_level": risk_level,
                "instruction": f"点击{name}",
            }
        )

    routes = []
    if page_context.get("text") or page_context.get("tables"):
        routes.append(
            {
                "code": "portal.page.context_query",
                "title": "当前页面数据查询",
                "description": "只读取当前页面已经展示的文字和表格，不代表后台全量数据。",
                "intent": "page_context_query",
                "risk_level": "readonly",
                "executor_type": "domain_service",
                "tool_code": "dms_page_context_query",
                "action_code": "",
                "requires_confirmation": False,
                "prompt": "查看当前页面数据",
            }
        )

    def capability_prompt(route: dict[str, Any]) -> str:
        route_intent = str(route.get("intent") or "")
        title = str(route.get("title") or "当前能力")
        if route.get("action_code") or route_intent in {"process_action_execute", "flow_start", "draft_save", "flow_submit_request", "flow_submit_confirm"} or route.get("risk_level") not in {"readonly", "low"}:
            return f"生成“{title}”的安全执行计划"
        prompts = {
            "task_center": "查询我的待办",
            "office_supply_catalog": "查询当前耗材库存",
            "office_supply_requisitions": "查看我的耗材申请记录",
            "gallery_search": "查找当前图库内容",
            "profile": "查看我属于哪个部门",
            "source_registry": "查看当前 SSO 和系统能力",
            "capability": "查看当前可用能力",
            "action_catalog": "查看我能发起哪些流程",
            "knowledge_query": "检索知识库内容",
            "knowledge_datasets": "查看有哪些知识库",
            "knowledge_documents": "查看当前知识库文档",
            "knowledge_chat_query": "询问当前知识助手",
            "subsystem_api_query": f"查询{title}",
            "mcp_readonly_query": f"查看{title}",
        }
        return prompts.get(route_intent, f"查看{title}")

    try:
        catalog = build_assistant_route_catalog(user, limit=500)
        path_key = _navigation_match_text(path)
        title_key = _navigation_match_text(title)
        for route in catalog.get("routes", []):
            if not isinstance(route, dict) or route.get("intent") in {"navigation", "page_capability"} or route.get("model_discoverable") is False:
                continue
            route_intent = str(route.get("intent") or "")
            haystack = _navigation_match_text(" ".join(str(route.get(key) or "") for key in ("intent", "title", "description", "tool_code", "action_code", "route_code", "source")))
            applicable = False
            if route_intent in {"page_context_query", "page_capability"}:
                applicable = True
            elif "gallery" in path_key and route_intent == "gallery_search":
                applicable = True
            elif any(token in path_key for token in ("office_supply", "officesupply", "耗材")) and ("office_supply" in haystack or "耗材" in haystack):
                applicable = True
            elif any(token in path_key for token in ("task", "todo", "待办")) and any(token in haystack for token in ("task", "todo", "待办", "任务")):
                applicable = True
            elif any(token in path_key for token in ("agent", "mcp", "能力")) and any(token in haystack for token in ("agent", "mcp", "能力", "action", "动作")):
                applicable = True
            elif title_key and (title_key in haystack or any(alias and _navigation_match_text(alias) in haystack for alias in (route.get("aliases") or [])[:12])):
                applicable = True
            if not applicable:
                continue
            confirmation_policy = route.get("confirmation_policy") if isinstance(route.get("confirmation_policy"), dict) else {}
            routes.append(
                {
                    "code": str(route.get("code") or "")[:160],
                    "title": str(route.get("title") or "未命名能力")[:160],
                    "description": str(route.get("description") or "")[:300],
                    "intent": route_intent,
                    "risk_level": str(route.get("risk_level") or "readonly"),
                    "executor_type": str(route.get("executor_type") or "")[:40],
                    "tool_code": str(route.get("tool_code") or "")[:120],
                    "action_code": str(route.get("action_code") or "")[:120],
                    "requires_confirmation": bool(confirmation_policy.get("phrase") or route.get("risk_level") not in {"readonly", "low"}),
                    "prompt": capability_prompt(route),
                }
            )
            if len(routes) >= 12:
                break
    except (AttributeError, OperationalError, ProgrammingError, TypeError, ValueError):
        routes = []

    return {
        "path": path,
        "title": title,
        "controls": controls,
        "routes": routes,
        "summary": {
            "controls": len(controls),
            "readonly_controls": sum(1 for item in controls if item["risk_level"] == "readonly" and not item["disabled"]),
            "confirm_controls": sum(1 for item in controls if item["risk_level"] == "confirm" and not item["disabled"]),
            "capabilities": len(routes),
        },
    }


def _contextual_read_intent(message: str, context: dict[str, Any] | None = None) -> str | None:
    """Keep short read-only follow-ups attached to the previous query."""
    text = str(message or "").strip().lower()
    if not any(phrase in text for phrase in CONTEXTUAL_READ_FOLLOW_UPS):
        return None
    last_request = (context or {}).get("last_request")
    if not isinstance(last_request, dict):
        return None
    last_intent = str(last_request.get("intent") or "")
    return last_intent if last_intent in {"knowledge_query", "knowledge_datasets", "knowledge_chats", "knowledge_documents", "knowledge_document_preview", "knowledge_chat_query", "gallery_search", "portal_search", "office_supply_catalog", "office_supply_requisitions", "task_center"} else None


def _contextual_query_message(message: str, context: dict[str, Any] | None = None) -> str:
    """Use an explicit replacement keyword, otherwise reuse the last read query."""
    text = str(message or "").strip()
    replacement = re.search(r"(?:换(?:个|一个)?关键词|换(?:个|一个)?说法|换成|改为)\s*[:：]?\s*(.+)$", text, flags=re.IGNORECASE)
    if replacement and replacement.group(1).strip():
        return replacement.group(1).strip()
    last_request = (context or {}).get("last_request")
    if isinstance(last_request, dict) and any(phrase in text.lower() for phrase in CONTEXTUAL_READ_FOLLOW_UPS):
        previous = str(last_request.get("message") or "").strip()
        if previous:
            return previous
    return text


def _looks_like_knowledge_query(message: str) -> bool:
    text = str(message or "").strip().lower()
    if any(keyword.lower() in text for keyword in KNOWLEDGE_QUERY_KEYWORDS):
        return not any(keyword in text for keyword in ("创建", "发起", "提交", "审批", "修改", "删除"))
    return any(text.startswith(prefix) for prefix in ("如何", "怎么", "什么是", "为什么", "依据什么", "按照什么规定")) and len(text) >= 4


def _knowledge_scope(context: dict[str, Any] | None = None) -> dict[str, str]:
    scope = (context or {}).get("knowledge_scope")
    if not isinstance(scope, dict):
        return {}
    dataset_id = str(scope.get("dataset_id") or "").strip()
    if not dataset_id or len(dataset_id) > 128 or not all(char.isalnum() or char in "_-" for char in dataset_id):
        return {}
    document_id = str(scope.get("document_id") or "").strip()
    if document_id and (len(document_id) > 128 or not all(char.isalnum() or char in "_-" for char in document_id)):
        document_id = ""
    return {
        "dataset_id": dataset_id,
        "dataset_name": str(scope.get("dataset_name") or "").strip()[:160],
        "document_id": document_id,
        "document_name": str(scope.get("document_name") or "").strip()[:160],
    }


def _knowledge_chat_scope(context: dict[str, Any] | None = None) -> dict[str, str]:
    """Return the selected RAGFlow chat assistant without trusting client labels."""
    scope = (context or {}).get("knowledge_scope")
    if not isinstance(scope, dict):
        return {}
    chat_id = str(scope.get("chat_id") or "").strip()
    if not chat_id or len(chat_id) > 128 or not all(char.isalnum() or char in "_-" for char in chat_id):
        return {}
    return {
        "chat_id": chat_id,
        "chat_name": str(scope.get("chat_name") or "").strip()[:160],
    }


def _looks_like_knowledge_document_preview(message: str) -> bool:
    text = str(message or "").strip().lower()
    preview_terms = ("预览文档", "预览当前文档", "查看文档内容", "查看当前文档", "展开文档", "文档片段", "文档原文", "原文位置", "引用位置")
    document_search = any(
        re.search(pattern, text, flags=re.IGNORECASE)
        for pattern in (
            r"(?:在)?(?:当前)?文档(?:中|内|里)(?:搜索|查找|检索)",
            r"(?:搜索|查找|检索)(?:当前文档|文档(?:片段|内容)?)(?:中|内|里)?",
        )
    )
    return any(term in text for term in preview_terms) or bool(document_search)


def _knowledge_document_keywords(message: str) -> str:
    text = str(message or "").strip()
    patterns = (
        r"(?:在)?(?:当前)?文档(?:中|内|里)(?:搜索|查找|检索)\s*[:：]?\s*(.+)$",
        r"(?:搜索|查找|检索)(?:当前文档|文档(?:片段|内容)?)(?:中|内|里)?\s*[:：]?\s*(.+)$",
    )
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match and match.group(1).strip():
            return match.group(1).strip()[:500]
    return ""


def _looks_like_knowledge_catalog(message: str) -> str | None:
    """Route RAGFlow catalog discovery separately from document retrieval."""
    text = str(message or "").strip().lower()
    if any(keyword in text for keyword in ("知识库列表", "有哪些知识库", "可用知识库", "知识集列表", "数据集列表")):
        return "knowledge_datasets"
    if any(keyword in text for keyword in ("有哪些对话助手", "有哪些聊天助手", "有哪些机器人", "ragflow助手", "ragflow 里的助手")):
        return "knowledge_chats"
    if any(keyword in text for keyword in ("有哪些文档", "文档列表", "文件列表", "文档目录", "知识库文档", "解析状态")):
        return "knowledge_documents"
    return None


def _knowledge_query(message: str) -> str:
    text = re.sub(r"^\s*(?:请|请帮我|帮我|麻烦|查询|搜索|检索|查一下|看一下)\s*", "", str(message or "").strip(), flags=re.IGNORECASE)
    return text[:500].strip() or str(message or "").strip()[:500]


def _parse_draft_form(message: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
    context = context or {}
    previous = context.get("draft_form")
    form = dict(previous) if isinstance(previous, dict) else {}
    text = message.strip()
    patterns = {
        "supply_name": r"(?:耗材|物品)(?:名称)?\s*[:：]\s*([^,，;；\n]+)",
        "quantity": r"数量\s*[:：]?\s*(\d+)",
        "dept_name": r"(?:部门|申领部门)\s*[:：]\s*([^,，;；\n]+)",
        "purpose": r"(?:用途|领用原因)\s*[:：]\s*([^,，;；\n]+)",
        "remark": r"备注\s*[:：]\s*([^,，;；\n]+)",
    }
    for key, pattern in patterns.items():
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            value = match.group(1).strip()
            if key == "quantity":
                form[key] = int(value)
            elif value:
                form[key] = value
    return form


def _draft_preview(user, form: dict[str, Any]) -> dict[str, Any]:
    supply_name = str(form.get("supply_name") or "").strip()
    quantity = form.get("quantity")
    missing = []
    if not supply_name:
        missing.append("耗材名称")
    if not isinstance(quantity, int) or quantity < 1:
        missing.append("数量")
    if missing:
        return {"status": "incomplete", "missing": missing, "form": form}

    supplies = list(OfficeSupply.objects.filter(is_deleted=False, name__iexact=supply_name).order_by("id")[:2])
    if not supplies:
        supplies = list(OfficeSupply.objects.filter(is_deleted=False, name__icontains=supply_name).order_by("id")[:2])
    if not supplies:
        return {"status": "not_found", "supply_name": supply_name, "form": form}
    if len(supplies) > 1:
        return {
            "status": "ambiguous",
            "supply_name": supply_name,
            "matches": [{"id": item.id, "name": item.name, "spec": item.spec, "unit": item.unit} for item in supplies],
            "form": form,
        }

    supply = supplies[0]
    dept = None
    dept_name = str(form.get("dept_name") or "").strip()
    if dept_name:
        dept = Dept.objects.filter(status=True, name__iexact=dept_name).first()
        if dept is None:
            dept = Dept.objects.filter(status=True, name__icontains=dept_name).first()
        if dept is None:
            return {"status": "department_not_found", "dept_name": dept_name, "form": form}
    else:
        dept = getattr(user, "dept", None)
    return {
        "status": "ready",
        "applicant": {"id": user.id, "name": getattr(user, "name", None) or getattr(user, "username", "")},
        "dept": {"id": dept.id, "name": dept.name} if dept else None,
        "purpose": str(form.get("purpose") or ""),
        "remark": str(form.get("remark") or ""),
        "lines": [{"supply_id": supply.id, "name": supply.name, "spec": supply.spec or "", "qty": quantity, "unit": supply.unit}],
        "form": form,
    }


def _draft_answer(preview: dict[str, Any], prefix: str) -> str:
    status = preview.get("status")
    if status == "saved":
        draft = preview.get("draft") or {}
        return f"本会话已经创建草稿 {draft.get('requisition_no', '')}，无需重复保存。"
    if status == "incomplete":
        return f"{prefix}\n还需要补充：{'、'.join(preview.get('missing', []))}。请按“耗材：名称；数量：数量；用途：原因”的格式继续填写。"
    if status == "not_found":
        return f"{prefix}\n暂未找到名为“{preview.get('supply_name', '')}”的在用耗材，请换一个名称或先到耗材台账确认。"
    if status == "ambiguous":
        options = "、".join(item.get("name", "") + (f"（{item.get('spec')}）" if item.get("spec") else "") for item in preview.get("matches", []))
        return f"{prefix}\n找到多个匹配的耗材：{options}。请补充规格后再继续。"
    if status == "department_not_found":
        return f"{prefix}\n没有找到“{preview.get('dept_name', '')}”对应的有效部门，请补充准确部门名称。"
    if status != "ready":
        return f"{prefix}\n请先完成耗材名称和数量，再生成提交前草稿预览。"
    line = preview["lines"][0]
    dept_name = preview.get("dept", {}).get("name") if preview.get("dept") else "使用本人默认部门"
    return (
        f"{prefix}\n已生成提交前草稿预览，请检查下方摘要。不会提交审批，也不会扣减库存。\n"
        f"耗材：{line['name']}（{line['spec'] or '无规格'}），数量：{line['qty']} {line['unit']}，部门：{dept_name}。\n"
        "如需创建待提交草稿，请明确输入“确认保存草稿”。"
    )


def _save_draft(user, preview: dict[str, Any]) -> dict[str, Any]:
    line = preview["lines"][0]
    payload = {
        "applicant": user.id,
        "dept": preview.get("dept", {}).get("id") if preview.get("dept") else None,
        "purpose": preview.get("purpose") or None,
        "description": preview.get("remark") or None,
        "lines": [{"supply": line["supply_id"], "qty": line["qty"], "remark": None}],
    }
    request_context = SimpleNamespace(user=user)
    serializer = OfficeSupplyRequisitionCreateUpdateSerializer(data=payload, context={"request": request_context})
    serializer.is_valid(raise_exception=True)
    with transaction.atomic():
        requisition = serializer.save()
    return {
        "id": requisition.id,
        "requisition_no": requisition.requisition_no,
        "status": requisition.get_status_display(),
        "target": {"path": "/office_supply_requisition", "query": {"requisition": requisition.id}},
    }


def _classify(message: str, context: dict[str, Any] | None = None, user=None) -> str:
    text = message.strip().lower()
    if any(keyword in text for keyword in SAFETY_PLAN_KEYWORDS):
        return "safety_plan"
    if any(keyword in text for keyword in CAPABILITY_PROBE_KEYWORDS):
        return "capability_probe"
    if any(keyword in text for keyword in IDENTITY_KEYWORDS):
        return "assistant_identity"
    if _page_capability_request(message, context):
        return "page_capability"
    if _page_control_request(message, context):
        return "page_control"
    navigation_target = _navigation_target(message, user=user)
    if navigation_target and not _looks_like_gallery_request(message):
        return "navigation"
    # A page assistant may include its current-page context in the message.
    # Direct page navigation wins, while a specific album/photo request stays
    # in the gallery-content search branch.
    if _looks_like_gallery_request(message):
        return "gallery_search"
    if _page_mcp_route(message, user=user):
        return "mcp_readonly_query"
    if _page_context_query_request(message, context):
        return "page_context_query"
    if navigation_target:
        return "navigation"
    if _looks_like_navigation_request(message) and not _looks_like_gallery_request(message):
        return "navigation"
    if any(keyword in text for keyword in ACTION_CATALOG_KEYWORDS):
        return "action_catalog"
    contextual_intent = _contextual_read_intent(message, context)
    if contextual_intent:
        return contextual_intent
    pending_action = _last_pending_action(context)
    if pending_action:
        if _action_confirmation_matches(message, pending_action.get("authorization") or {}):
            return "process_action_execute"
        if re.search(r"(?:参数|入参|输入)\s*[:：]\s*\{", text, flags=re.DOTALL):
            return "process_action_execute"
    if _extract_action_code(message) and any(keyword in text for keyword in ACTION_EXECUTE_KEYWORDS):
        return "process_action_execute"
    if _looks_like_compound_readonly(message):
        return "compound_readonly"
    if _direct_action(text, DRAFT_SAVE_KEYWORDS):
        return "draft_save"
    if _has_action_context(context):
        state = str((context or {}).get("session_state") or "")
        if state in {"draft_created", "submit_pending"}:
            if _direct_action(text, SUBMIT_CONFIRM_KEYWORDS):
                return "flow_submit_confirm"
            if _direct_action(text, SUBMIT_REQUEST_KEYWORDS):
                return "flow_submit_request"
        if state in {"collecting_form", "draft_preview"} and _looks_like_form_details(message):
            return "flow_details"
        if text in FLOW_CONFIRM_KEYWORDS or _direct_action(text, ("确认进入表单", "继续填写", "开始填写")):
            return "flow_confirm"
    if _direct_action(text, SUBMIT_CONFIRM_KEYWORDS):
        return "flow_submit_request"
    if _direct_action(text, SUBMIT_REQUEST_KEYWORDS):
        return "flow_submit_request" if _has_action_context(context) else "flow_start"
    if _direct_action(text, ("帮我发起", "我要发起", "发起一个", "帮我提交", "我要提交", "直接提交")) or (
        any(keyword in text for keyword in ("发起", "创建", "新建"))
        and any(keyword in text for keyword in ("流程", "申请", "领用", "耗材"))
        and not any(keyword in text for keyword in ("查询", "查看", "有哪些", "目录", "库存", "记录", "搜索", "找"))
    ):
        return "flow_start"
    if _direct_action(text, ("帮我审批", "我要审批", "通过这个", "驳回这个", "同意这个", "拒绝这个")):
        return "approval_action"
    if _direct_action(text, ("修改这个", "删除这个", "更新这个", "保存这个", "帮我修改", "帮我删除", "写入数据")):
        return "business_write"
    knowledge_catalog_intent = _looks_like_knowledge_catalog(message)
    if _looks_like_knowledge_document_preview(message):
        return "knowledge_document_preview"
    if knowledge_catalog_intent:
        return knowledge_catalog_intent
    chat_scope = _knowledge_chat_scope(context)
    if chat_scope and not any(keyword in text for keyword in ("发起", "创建", "提交", "审批", "修改", "删除", "保存")):
        if _looks_like_knowledge_query(message) or any(keyword in text for keyword in ("提问", "咨询", "请回答", "问一下", "问问")) or not any(
            keyword in text for keyword in ("待办", "任务", "我的部门", "所属部门", "系统", "应用", "公告", "通知", "sso", "权限")
        ):
            return "knowledge_chat_query"
    if _knowledge_scope(context) and not any(keyword in text for keyword in ("发起", "创建", "提交", "审批", "修改", "删除", "保存")):
        return "knowledge_query"
    if _looks_like_knowledge_query(message):
        return "knowledge_query"
    if any(keyword in text for keyword in ("耗材目录", "耗材台账", "耗材库存", "有哪些耗材", "查看耗材", "查询耗材")):
        return "office_supply_catalog"
    if any(keyword in text for keyword in ("我的耗材申请", "耗材申请记录", "领用记录", "申请单号")):
        return "office_supply_requisitions"
    if _subsystem_api_route_request(message, user=user):
        return "subsystem_api_query"
    if (
        any(keyword in text for keyword in ("查看", "查询", "了解", "属于", "是"))
        and any(keyword in text for keyword in ("我的部门", "我属于哪个部门", "所在部门", "组织归属", "所属部门"))
    ):
        return "profile"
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
    action_code = _extract_action_code(message) or _extract_action_code(last_text)
    if action_code:
        try:
            registered_action = get_process_action(action_code)
        except (OperationalError, ProgrammingError):
            registered_action = None
        if registered_action is not None:
            risk_level = str(registered_action.risk_level or "confirm")
            readonly = risk_level == "readonly"
            steps = [
                {"id": "identity", "label": "确认当前用户身份、部门和动作授权", "mode": "server_read"},
                {"id": "input_schema", "label": "读取动作入参结构并检查必填字段", "mode": "server_read"},
                {"id": "adapter", "label": "预检已登记的执行适配器，不调用业务目标", "mode": "dry_run"},
            ]
            if not readonly:
                steps.extend(
                    [
                        {"id": "impact", "label": "展示提交前动作预览和影响范围", "mode": "user_review"},
                        {"id": "confirm", "label": "等待用户明确确认语句", "mode": "user_confirm"},
                    ]
                )
            steps.append({"id": "execute", "label": "按确认策略调用受控动作适配器", "mode": "readonly" if readonly else "write_after_confirmation"})
            steps.append({"id": "audit", "label": "记录幂等键、执行结果和审计日志", "mode": "audit"})
            return {
                "action_code": action_code,
                "title": registered_action.name or action_code,
                "risk_level": risk_level,
                "requires_confirmation": not readonly,
                "write_operations": [] if readonly else [f"执行流程动作：{registered_action.name or action_code}"],
                "input_schema": _safe_schema(registered_action.input_schema if isinstance(registered_action.input_schema, dict) else {}),
                "steps": steps,
            }
        return {
            "action_code": action_code,
            "title": "未登记流程动作",
            "risk_level": "confirm",
            "requires_confirmation": True,
            "write_operations": [],
            "needs_clarification": True,
            "steps": [{"id": "identify", "label": "确认动作是否已发布并授权给当前用户", "mode": "clarify"}],
        }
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


def _office_supply_search(message: str) -> str:
    query = message.strip().lower()
    # Page assistant requests may ask for a quantity instead of using the
    # words “查询库存”. Keep the item name while removing the quantity
    # wrapper, for example “还有多少根桌面台笔” -> “桌面台笔”.
    query = re.sub(r"(?:还有|当前|目前|剩余|库存中|现有)\s*(?:有)?\s*(?:多少|几)(?:个|根|支|件|盒|套|台|本|张|把|包|箱)?", " ", query)
    query = re.sub(r"(?:多少|几)(?:个|根|支|件|盒|套|台|本|张|把|包|箱)?\s*(?:还有|剩余)?", " ", query)
    for phrase in (
        "我有哪些待办",
        "我有什么待办",
        "整理一下",
        "整理",
        "待办",
        "任务",
        "内容",
        "并告诉我哪些有库存",
        "告诉我哪些有库存",
        "哪些有库存",
        "有库存",
        "并告诉我",
        "告诉我",
        "哪些",
        "查询耗材目录",
        "查看耗材目录",
        "耗材目录",
        "耗材台账",
        "查询耗材库存",
        "查看耗材库存",
        "耗材库存",
        "有哪些耗材",
        "查看耗材",
        "查询耗材",
        "库存",
        "耗材",
        "请问",
        "查询",
        "查看",
        "有哪些",
        "相关",
        "里的",
        "里面的",
        "中的",
        "里面",
        "的",
        "？",
        "?",
    ):
        query = query.replace(phrase, " ")
    return re.sub(r"\s+", " ", query).strip()


def _looks_like_stock_quantity_request(message: str) -> bool:
    text = _page_assistant_user_message(message).lower()
    return any(keyword in text for keyword in ("多少", "几根", "几个", "几支", "剩余", "数量"))


def _safe_supply_category_label(value: Any) -> str:
    try:
        return office_supply_category_label(value)
    except Exception:
        return str(value or "")


def _office_supply_catalog(user, message: str) -> dict[str, Any]:
    query = _office_supply_search(message)
    queryset = OfficeSupply.objects.filter(is_deleted=False)
    if query:
        queryset = queryset.filter(
            Q(name__icontains=query) | Q(brand__icontains=query) | Q(spec__icontains=query)
        )
    items = []
    for supply in queryset.order_by("category", "name", "id")[:20]:
        quantity = int(supply.quantity or 0)
        safety_stock = supply.safety_stock
        if quantity <= 0:
            stock_status, stock_status_label = "out_of_stock", "无库存"
        elif safety_stock is not None and quantity <= safety_stock:
            stock_status, stock_status_label = "low_stock", "低库存"
        else:
            stock_status, stock_status_label = "available", "有库存"
        items.append(
            {
                "id": supply.id,
                "name": supply.name,
                "category": supply.category,
                "category_label": _safe_supply_category_label(supply.category),
                "brand": supply.brand or "",
                "spec": supply.spec or "",
                "quantity": quantity,
                "unit": supply.unit,
                "safety_stock": safety_stock,
                "stock_status": stock_status,
                "stock_status_label": stock_status_label,
                "target": {"path": "/office_supply_catalog", "query": {"id": supply.id}},
            }
        )
    return {"query": query, "total": queryset.count(), "items": items}


def _office_supply_catalog_cards(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "kind": "supply",
            "id": item.get("id"),
            "title": item.get("name"),
            "category_label": item.get("category_label"),
            "spec": item.get("spec"),
            "quantity": item.get("quantity"),
            "unit": item.get("unit"),
            "stock_status": item.get("stock_status"),
            "stock_status_label": item.get("stock_status_label"),
            "target": item.get("target") or {},
        }
        for item in payload.get("items", [])[:12]
        if isinstance(item, dict)
    ]


def _my_office_supply_requisitions(user) -> dict[str, Any]:
    queryset = OfficeSupplyRequisition.objects.filter(is_deleted=False).filter(
        Q(applicant=user) | Q(creator=user)
    )
    items = []
    for requisition in queryset.select_related("dept").order_by("-create_datetime", "-id")[:20]:
        items.append(
            {
                "id": requisition.id,
                "requisition_no": requisition.requisition_no,
                "purpose": requisition.purpose or "",
                "status": requisition.status,
                "status_label": requisition.get_status_display(),
                "dept_name": requisition.dept.name if requisition.dept else "",
                "stock_deducted": bool(requisition.stock_deducted),
                "create_datetime": requisition.create_datetime.isoformat() if requisition.create_datetime else None,
                "target": {"path": "/office_supply_requisition", "query": {"requisition": requisition.id}},
            }
        )
    return {"scope": "mine", "total": queryset.count(), "items": items}


def _office_supply_requisition_cards(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "kind": "requisition",
            "id": item.get("id"),
            "title": item.get("requisition_no"),
            "status_label": item.get("status_label"),
            "purpose": item.get("purpose"),
            "dept_name": item.get("dept_name"),
            "create_datetime": item.get("create_datetime"),
            "target": item.get("target") or {},
        }
        for item in payload.get("items", [])[:12]
        if isinstance(item, dict)
    ]


def plan_assistant_request(message: str, context: dict[str, Any] | None = None, user=None) -> dict[str, Any]:
    """Turn a natural-language portal request into a small, auditable plan."""
    rule_intent = _classify(message, context, user=user)
    planning_context = dict(context or {})
    planning_context["execution_mode"] = get_execution_mode()
    planning_context["authorized_action_auto_execute"] = is_experimental_execution()
    planning_context["low_risk_action_auto_execute"] = is_assisted_execution()
    if user is not None and bool(getattr(settings, "AGENT_PLANNER_ENABLED", False)):
        catalog = build_agent_action_catalog(user)
        planning_context["available_actions"] = [
            {
                "action_code": item.get("action_code"),
                "name": item.get("name"),
                "action_kind": item.get("action_kind"),
                "risk_level": item.get("risk_level"),
                "executor_type": item.get("executor_type"),
                "description": item.get("description") or "",
                "scene": item.get("scene") or "",
                "system_code": item.get("system_code") or "",
                "flow_code": item.get("flow_code") or "",
                "route_code": item.get("route_code") or "",
                "input_schema": item.get("input_schema") or {},
                "confirmation_policy": item.get("confirmation_policy") or {},
            }
            for item in catalog.get("actions", [])[:50]
            if isinstance(item, dict)
        ]
        route_catalog = build_assistant_route_catalog(user, limit=120)
        planning_context["available_routes"] = route_catalog.get("routes", [])
    intent, planner = select_intent(message, planning_context, rule_intent)
    page_control = _page_control_request(message, context)
    page_context_query = _page_context_query_request(message, context)
    page_capability = _page_capability_request(message, context)
    if page_capability:
        intent = "page_capability"
        planner["intent_source"] = "rules_page_context"
        planner["tool_arguments"] = page_capability
    elif page_control:
        # A model may explain the target, but the browser reference must come
        # from the page snapshot supplied by the client. This prevents a model
        # from inventing selectors or clicking a different control.
        intent = "page_control"
        planner["intent_source"] = "rules_page_context"
        planner["tool_arguments"] = page_control
    elif page_context_query and intent not in {"mcp_readonly_query", "navigation", "gallery_search"}:
        intent = "page_context_query"
        planner["intent_source"] = "rules_page_context"
        planner["tool_arguments"] = page_context_query
    page_mcp_route = _page_mcp_route(message, user=user)
    if intent == "mcp_readonly_query" and page_mcp_route:
        # Common page diagnostics must not depend on a small local model
        # returning the exact tool code. The route still goes through the
        # normal catalog and policy validation below.
        planner["tool_code"] = page_mcp_route["route_code"]
        planner["tool_arguments"] = page_mcp_route["tool_arguments"]
    subsystem_api_route = _subsystem_api_route_request(message, user=user)
    if intent == "subsystem_api_query" and subsystem_api_route:
        planner["route_code"] = subsystem_api_route["route_code"]
        planner["tool_arguments"] = subsystem_api_route["tool_arguments"]
    proposed_action_code = str(planner.get("action_code") or "").strip()
    if user is not None and planner.get("status") == "ok" and planner.get("intent") == "process_action_execute" and proposed_action_code:
        proposed_authorization = authorize_process_action(user, proposed_action_code)
        if proposed_authorization.get("allowed"):
            intent = "process_action_execute"
            planner["intent_source"] = "model_authorized_action"
    parameters: dict[str, Any] = {}
    steps: list[dict[str, Any]] = []
    if intent == "mcp_readonly_query":
        route_code = str(planner.get("tool_code") or "").strip()
        route_validation = validate_assistant_route_request(user, route_code, policy={"decision": "allow"}) if user is not None else {"accepted": False, "reason": "当前用户未建立助手路由上下文。"}
        parameters.update(
            {
                "route_code": route_code,
                "route": route_validation.get("route") or {},
                "tool_arguments": planner.get("tool_arguments") if isinstance(planner.get("tool_arguments"), dict) else {},
                "page_context": context.get("page_context") if isinstance(context, dict) else {},
            }
        )
        policy = {
            "risk_level": "readonly",
            "decision": "allow" if route_validation.get("accepted") else "deny",
            "requires_confirmation": False,
            "reason": route_validation.get("reason") or "动态助手路由未通过本地策略校验",
        }
    elif intent == "subsystem_api_query":
        route_code = str(planner.get("route_code") or planner.get("tool_code") or "").strip()
        route_validation = validate_assistant_route_request(user, route_code, policy={"decision": "allow"}) if user is not None else {"accepted": False, "reason": "当前用户未建立助手路由上下文。"}
        parameters.update({
            "route_code": route_code,
            "route": route_validation.get("route") or {},
            "api_arguments": planner.get("tool_arguments") if isinstance(planner.get("tool_arguments"), dict) else {},
        })
        policy = {
            "risk_level": "readonly",
            "decision": "allow" if route_validation.get("accepted") else "deny",
            "requires_confirmation": False,
            "reason": route_validation.get("reason") or "子系统 API 路由未通过本地策略校验",
        }
    elif intent == "page_control":
        control = page_control or {}
        status = str(control.get("status") or "not_found")
        risk_level = str(control.get("risk_level") or "readonly")
        if status == "ready" and risk_level == "readonly":
            decision = "allow"
            reason = "仅点击当前页面已观察到的低风险控件，不执行脚本或任意选择器"
        elif status == "ready":
            decision = "preview_only"
            reason = "该页面控件可能产生业务或外部状态变化，需要用户明确确认后再点击"
        elif status == "ambiguous":
            decision = "preview_only"
            reason = "当前页面有多个同名控件，请补充序号后再执行"
        else:
            decision = "preview_only"
            reason = "当前页面未观察到匹配的可操作控件"
        parameters["page_control"] = control
        policy = {
            "risk_level": risk_level,
            "decision": decision,
            "requires_confirmation": decision != "allow",
            "reason": reason,
        }
    elif intent == "page_context_query":
        parameters["query"] = page_context_query.get("query", "") if page_context_query else _page_assistant_user_message(message)
        parameters["page_context"] = context.get("page_context") if isinstance(context, dict) else {}
        policy = {
            "risk_level": "readonly",
            "decision": "allow",
            "requires_confirmation": False,
            "reason": "仅基于当前页面已展示的只读摘要和表格内容回答，不代表数据库全量数据",
        }
    elif intent == "page_capability":
        parameters["page_context"] = context.get("page_context") if isinstance(context, dict) else {}
        policy = {
            "risk_level": "readonly",
            "decision": "allow",
            "requires_confirmation": False,
            "reason": "只读取当前页面已观察到的控件和用户有权限的已登记能力，不执行页面操作",
        }
    elif (intent in READ_ONLY_INTENTS and intent != "navigation") or intent == "capability_probe":
        policy = {
            "risk_level": "readonly",
            "decision": "allow",
            "requires_confirmation": False,
            "reason": "仅调用权限范围内的查询能力",
        }
    elif intent == "process_action_execute":
        pending = _last_pending_action(context)
        action_code = _extract_action_code(message) or str(pending.get("action_code") or proposed_action_code).strip()
        action = get_process_action(action_code) if action_code else None
        authorization = authorize_process_action(user, action_code) if action_code else {
            "allowed": False,
            "action_code": "",
            "reason": "没有识别到已登记的动作标识",
        }
        model_action_input = planner.get("tool_arguments") if isinstance(planner.get("tool_arguments"), dict) else {}
        explicit_action_input = _extract_action_input(message, context)
        action_input = {**model_action_input, **explicit_action_input}
        missing_input_fields = _missing_action_fields(action.input_schema if action else {}, action_input)
        confirmed = _action_confirmation_matches(message, authorization)
        parameters.update(
            {
                "action_code": action_code,
                "action_input": action_input,
                "action_authorization": authorization,
                "action_confirmed": confirmed,
                "missing_input_fields": missing_input_fields,
                "action_plan": {
                    "action_code": action_code,
                    "title": authorization.get("name") or (action.name if action else "待识别流程动作"),
                    "risk_level": authorization.get("risk_level", "confirm"),
                    "requires_confirmation": authorization.get("risk_level", "confirm") != "readonly",
                },
            }
        )
        allowed = bool(authorization.get("allowed"))
        risk_level = authorization.get("risk_level", "confirm")
        experimental = is_experimental_execution()
        assisted_auto_execute = can_auto_execute_authorized_action(authorization)
        if not allowed:
            policy_reason = authorization.get("reason")
        elif missing_input_fields:
            policy_reason = "还缺少必填参数：" + "、".join(item["label"] for item in missing_input_fields)
        elif risk_level == "readonly":
            policy_reason = "只读动作可以直接执行"
        elif confirmed:
            policy_reason = "用户已提供动作确认语句"
        elif experimental:
            mode_label = "自主" if get_execution_mode() == "autonomous" else "实验"
            policy_reason = f"当前处于{mode_label}执行模式：已授权动作自动继续，结果仍记录审计并受幂等控制"
        elif assisted_auto_execute:
            policy_reason = "当前处于辅助执行模式：已授权的低风险动作可自动继续，结果仍记录审计并受幂等控制"
        else:
            phrase = (authorization.get("confirmation_policy") or {}).get("phrase") or "确认执行"
            policy_reason = f"该动作需要明确输入“{phrase}”后才能执行"
        policy = {
            "risk_level": risk_level,
            "decision": "deny" if not allowed else "preview_only" if missing_input_fields else "allow" if risk_level == "readonly" or confirmed or assisted_auto_execute else "preview_only",
            "requires_confirmation": bool(allowed and not missing_input_fields and risk_level != "readonly" and not confirmed and not assisted_auto_execute),
            "reason": policy_reason,
        }
    elif intent == "navigation":
        parameters["target"] = _navigation_target(message, user=user, route_code=str(planner.get("route_code") or "")) or {}
        policy = {
            "risk_level": "readonly",
            "decision": "allow",
            "requires_confirmation": False,
            "reason": "仅打开已登记的 DMS 内部页面，不执行业务写入；未登记目标会返回可解释提示",
        }
    elif intent in {"flow_start", "safety_plan"}:
        parameters["action_plan"] = _action_plan(message, context)
        action_code = parameters["action_plan"].get("action_code")
        parameters["action_authorization"] = authorize_process_action(user, action_code)
        auto_execute = (is_assisted_execution() or bool(getattr(settings, "AGENT_LOW_RISK_AUTO_EXECUTE", False))) and action_code in LOW_RISK_AUTO_ACTIONS
        parameters["low_risk_auto_execute"] = auto_execute
        can_enter_flow = bool(parameters["action_authorization"]["allowed"] and auto_execute and intent == "flow_start")
        policy = {
            "risk_level": "confirm",
            "decision": "allow" if can_enter_flow else "preview_only",
            "requires_confirmation": not can_enter_flow,
            "reason": (
                "已授权进入低风险填报阶段；当前不会创建草稿、提交审批或修改业务数据"
                if can_enter_flow
                else "发起流程会产生业务状态变化，当前只生成计划，不提交数据"
                if parameters["action_authorization"]["allowed"]
                else f"当前流程动作未授权，仍可查看安全计划，但不能进入后续流程：{parameters['action_authorization']['reason']}"
            ),
        }
    elif intent == "flow_submit_request":
        parameters["action_plan"] = _last_action_plan(context)
        parameters["draft"] = _last_draft(context)
        parameters["action_code"] = "office_supply.requisition.submit"
        parameters["action_authorization"] = authorize_process_action(user, parameters["action_code"])
        authorized = parameters["action_authorization"]["allowed"]
        policy = {
            "risk_level": "write",
            "decision": "preview_only" if authorized else "deny",
            "requires_confirmation": authorized,
            "reason": "提交审批会改变业务流程状态，必须先展示影响范围并等待明确确认" if authorized else parameters["action_authorization"]["reason"],
        }
    elif intent == "flow_submit_confirm":
        parameters["action_plan"] = _last_action_plan(context)
        parameters["draft"] = _last_draft(context)
        parameters["action_code"] = "office_supply.requisition.submit"
        parameters["action_authorization"] = authorize_process_action(user, parameters["action_code"])
        draft_id = parameters["draft"].get("id")
        authorized = parameters["action_authorization"]["allowed"]
        policy = {
            "risk_level": "write",
            "decision": "allow" if draft_id and authorized else "deny" if not authorized else "preview_only",
            "requires_confirmation": bool(authorized and not draft_id),
            "reason": "用户明确确认提交当前会话中的待提交草稿" if draft_id and authorized else "当前会话没有可提交的草稿" if authorized else parameters["action_authorization"]["reason"],
        }
    elif intent == "flow_confirm":
        parameters["action_plan"] = _last_action_plan(context)
        parameters["draft_preview"] = (context or {}).get("draft_preview")
        parameters["action_code"] = parameters["action_plan"].get("action_code") or "business.flow.start"
        parameters["action_authorization"] = authorize_process_action(user, parameters["action_code"])
        authorized = parameters["action_authorization"]["allowed"]
        policy = {
            "risk_level": "confirm",
            "decision": "allow" if authorized else "deny",
            "requires_confirmation": False,
            "reason": "用户已确认进入表单准备阶段，但当前不会提交审批或修改业务状态" if authorized else parameters["action_authorization"]["reason"],
        }
    elif intent == "flow_details":
        parameters["action_plan"] = _last_action_plan(context)
        parameters["draft_form"] = _parse_draft_form(message, context)
        policy = {
            "risk_level": "confirm",
            "decision": "allow",
            "requires_confirmation": False,
            "reason": "只读取耗材目录并生成提交前草稿预览",
        }
    elif intent == "draft_save":
        parameters["action_plan"] = _last_action_plan(context)
        draft_preview = (context or {}).get("draft_preview")
        parameters["draft_preview"] = draft_preview if isinstance(draft_preview, dict) else {}
        parameters["action_code"] = "office_supply.requisition.draft.create"
        parameters["action_authorization"] = authorize_process_action(user, parameters["action_code"])
        ready = parameters["draft_preview"].get("status") == "ready"
        authorized = parameters["action_authorization"]["allowed"]
        policy = {
            "risk_level": "confirm",
            "decision": "allow" if ready and authorized else "deny" if ready and not authorized else "preview_only",
            "requires_confirmation": not ready,
            "reason": (
                "用户明确确认保存可逆的待提交草稿"
                if ready and authorized
                else parameters["action_authorization"]["reason"]
                if ready
                else "还没有完整的可保存草稿"
            ),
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
    if intent == "compound_readonly":
        parameters["task_tab"] = _task_tab(message)
        parameters["query"] = _office_supply_search(message)
        parameters["subrequests"] = [
            {"intent": "task_center", "tool": "dms_task_center_list", "tab": parameters["task_tab"]},
            {"intent": "office_supply_catalog", "tool": "dms_office_supply_catalog_lookup", "query": parameters["query"]},
        ]
        steps.extend(
            [
                {"id": "task-list", "tool": "dms_task_center_list", "input": {"tab": parameters["task_tab"]}},
                {"id": "office-supply-catalog", "tool": "dms_office_supply_catalog_lookup", "input": {"query": parameters["query"]}},
            ]
        )
    elif intent == "task_center":
        parameters["tab"] = _task_tab(message)
        steps.append({"id": "task-list", "tool": "dms_task_center_list", "input": {"tab": parameters["tab"]}})
    elif intent == "portal_search":
        scope, query = _search_request(_contextual_query_message(message, context))
        parameters.update({"scope": scope, "query": query})
        steps.append({"id": "workspace-search", "tool": "dms_portal_search", "input": parameters.copy()})
    elif intent == "gallery_search":
        parameters["query"] = _gallery_query(_contextual_query_message(message, context))
        steps.append({"id": "gallery-search", "tool": "dms_gallery_search", "input": {"query": parameters["query"]}})
    elif intent == "source_registry":
        steps.append({"id": "source-registry", "tool": "dms_source_registry_list", "input": {}})
    elif intent == "capability":
        steps.append({"id": "capability-scope", "tool": "dms_source_registry_list", "input": {}})
    elif intent == "subsystem_api_query":
        steps.append({
            "id": "subsystem-api-query",
            "tool": "dms_subsystem_api_readonly",
            "input": {
                "route_code": parameters.get("route_code", ""),
                "arguments": parameters.get("api_arguments", {}),
            },
        })
    elif intent == "capability_probe":
        steps.append({"id": "capability-probe", "tool": "dms_capability_probe", "input": {"mode": "dry_run"}})
    elif intent == "navigation":
        steps.append({"id": "navigation-resolve", "tool": "dms_internal_navigation", "input": parameters.get("target") or {}})
    elif intent == "action_catalog":
        parameters["query"] = ""
        steps.append({"id": "action-catalog", "tool": "dms_process_action_catalog", "input": {"scope": "current_user"}})
    elif intent == "mcp_readonly_query" and policy["decision"] == "allow":
        steps.append(
            {
                "id": "mcp-readonly-route",
                "tool": str(parameters.get("route_code") or ""),
                "input": parameters.get("tool_arguments") or {},
            }
        )
    elif intent == "page_control" and policy["decision"] == "allow":
        control = parameters.get("page_control") or {}
        steps.append(
            {
                "id": "page-control",
                "tool": "dms_page_control",
                "input": {
                    "action": control.get("action", "click"),
                    "control_key": control.get("key", ""),
                    "control_name": control.get("name", ""),
                    "control_index": control.get("index"),
                },
            }
        )
    elif intent == "page_context_query":
        steps.append(
            {
                "id": "page-context-query",
                "tool": "dms_page_context_query",
                "input": {"query": parameters.get("query", ""), "path": parameters.get("page_context", {}).get("path", "")},
            }
        )
    elif intent == "page_capability":
        steps.append(
            {
                "id": "page-capability-catalog",
                "tool": "dms_page_capability_catalog",
                "input": {"path": parameters.get("page_context", {}).get("path", "")},
            }
        )
    elif intent == "process_action_execute" and policy["decision"] == "allow":
        steps.append(
            {
                "id": "process-action-execute",
                "tool": "dms_process_action_execute",
                "input": {
                    "action_code": parameters.get("action_code"),
                    "input": parameters.get("action_input") or {},
                },
            }
        )
    elif intent == "profile":
        steps.append({"id": "user-profile", "tool": "dms_user_profile", "input": {"scope": "self"}})
    elif intent == "flow_submit_confirm" and policy["decision"] == "allow":
        steps.append(
            {
                "id": "requisition-submit",
                "tool": "dms_office_supply_requisition_submit",
                "input": {
                    "action_code": parameters["action_code"],
                    "requisition_id": parameters["draft"].get("id"),
                    "action": "submit",
                },
            }
        )
    elif intent == "flow_start" and policy["decision"] == "allow":
        steps.append(
            {
                "id": "flow-start",
                "tool": "dms_process_action_start",
                "input": {"action_code": parameters["action_plan"].get("action_code"), "mode": "collecting_form"},
            }
        )
    elif intent == "office_supply_catalog":
        query_message = _page_assistant_user_message(_contextual_query_message(message, context))
        parameters["query"] = _office_supply_search(query_message)
        steps.append({"id": "office-supply-catalog", "tool": "dms_office_supply_catalog_lookup", "input": {"query": parameters["query"]}})
    elif intent == "office_supply_requisitions":
        steps.append({"id": "office-supply-requisitions", "tool": "dms_office_supply_requisition_list", "input": {"scope": "mine"}})
    elif intent == "knowledge_query":
        parameters["query"] = _knowledge_query(_contextual_query_message(message, context))
        scope = _knowledge_scope(context)
        parameters["knowledge_scope"] = scope
        parameters["dataset_ids"] = [scope["dataset_id"]] if scope else []
        parameters["document_ids"] = [scope["document_id"]] if scope.get("document_id") else []
        steps.append(
            {
                "id": "ragflow-retrieval",
                "tool": "ragflow_retrieval",
                "input": {
                    "question": parameters["query"],
                    "page": 1,
                    "page_size": 6,
                    "top_k": 64,
                    **({"dataset_ids": parameters["dataset_ids"]} if parameters["dataset_ids"] else {}),
                    **({"document_ids": parameters["document_ids"]} if parameters["document_ids"] else {}),
                },
            }
        )
    elif intent == "knowledge_datasets":
        steps.append({"id": "ragflow-dataset-catalog", "tool": "ragflow_list_datasets", "input": {"page": 1, "page_size": 100}})
    elif intent == "knowledge_chats":
        steps.append({"id": "ragflow-chat-catalog", "tool": "ragflow_list_chats", "input": {"page": 1, "page_size": 30}})
    elif intent == "knowledge_documents":
        scope = _knowledge_scope(context)
        parameters["knowledge_scope"] = scope
        if scope:
            steps.append({"id": "ragflow-document-catalog", "tool": "ragflow_list_documents", "input": {"dataset_id": scope["dataset_id"], "page": 1, "page_size": 100}})
    elif intent == "knowledge_document_preview":
        scope = _knowledge_scope(context)
        parameters["knowledge_scope"] = scope
        parameters["keywords"] = _knowledge_document_keywords(message)
        if scope.get("dataset_id") and scope.get("document_id"):
            steps.append(
                {
                    "id": "ragflow-document-preview",
                    "tool": "ragflow_list_document_chunks",
                    "input": {
                        "dataset_id": scope["dataset_id"],
                        "document_id": scope["document_id"],
                        "page": 1,
                        "page_size": 20,
                        **({"keywords": parameters["keywords"]} if parameters["keywords"] else {}),
                    },
                }
            )
    elif intent == "knowledge_chat_query":
        scope = _knowledge_chat_scope(context)
        parameters["knowledge_scope"] = scope
        parameters["query"] = _knowledge_query(_contextual_query_message(message, context))
        if scope.get("chat_id"):
            steps.append(
                {
                    "id": "ragflow-chat-completion",
                    "tool": "ragflow_chat_completion",
                    "input": {
                        "chat_id": scope["chat_id"],
                        "question": parameters["query"],
                        "quote": True,
                    },
                }
            )
    elif intent == "flow_details":
        steps.append({"id": "catalog-lookup", "tool": "dms_office_supply_catalog_lookup", "input": parameters["draft_form"]})
    elif intent == "draft_save" and policy["decision"] == "allow":
        steps.append(
            {
                "id": "draft-create",
                "tool": "dms_office_supply_requisition_create_draft",
                "input": {"action": "create_draft", "action_code": parameters["action_code"]},
            }
        )
    planner_tool_code = str(planner.get("tool_code") or "")
    expected_tool = steps[0]["tool"] if len(steps) == 1 else ""
    if planner_tool_code.startswith("mcp.readonly."):
        planner["tool_request"] = validate_assistant_route_request(user, planner_tool_code, policy=policy) if user is not None else {"accepted": False, "reason": "当前用户未建立助手路由上下文。"}
    else:
        planner["tool_request"] = (
            validate_tool_request(
                planner_tool_code,
                expected_tool=expected_tool,
                policy=policy,
            )
            if planner_tool_code
            else {"accepted": False, "reason": "模型未提出具体工具，使用 DMS 已验证步骤"}
        )
    return {
        "route": ASSISTANT_ROUTE,
        "intent": intent,
        "intent_source": planner.get("intent_source", "rules"),
        "planner": planner,
        "parameters": parameters,
        "policy": policy,
        "steps": steps,
    }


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
                        for key in (
                            "id",
                            "name",
                            "system_code",
                            "url",
                            "access_mode",
                            "release_state",
                            "verification_status",
                            "iam_target_system_id",
                        )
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


def _action_cards(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "kind": "process_action",
            "id": item.get("action_code"),
            "title": item.get("name"),
            "action_code": item.get("action_code"),
            "system_code": item.get("system_code"),
            "flow_code": item.get("flow_code"),
            "action_kind": item.get("action_kind"),
            "risk_level": item.get("risk_level"),
            "executor_type": item.get("executor_type"),
            "description": item.get("description"),
            "input_schema": _safe_schema(item.get("input_schema") if isinstance(item.get("input_schema"), dict) else {}),
            "prompt": f"生成“{item.get('name') or item.get('action_code') or '流程动作'}”的安全执行计划（动作编码：{item.get('action_code') or ''}）",
        }
        for item in payload.get("actions", [])[:20]
        if isinstance(item, dict)
    ]


RAGFLOW_SERVER_CODE = "ragflow.knowledge.readonly"


def _mcp_text_content(result: dict[str, Any] | None) -> str:
    blocks = result.get("content", []) if isinstance(result, dict) else []
    if not isinstance(blocks, list):
        return ""
    texts = []
    for block in blocks:
        if isinstance(block, dict) and block.get("type") == "text":
            text = str(block.get("text") or "").strip()
            if text:
                texts.append(text)
    return "\n".join(texts)


def _page_context_text(page_context: dict[str, Any] | None) -> str:
    """Render sanitized client page context for a read-only result card."""
    if not isinstance(page_context, dict):
        return ""
    title = str(page_context.get("title") or "当前页面").strip()[:160]
    path = str(page_context.get("path") or "").strip()[:240]
    text = re.sub(r"\s+", " ", str(page_context.get("text") or "").strip())[:5000]
    interactive = page_context.get("interactive") if isinstance(page_context.get("interactive"), list) else []
    controls = [
        f"{item.get('key') or 'control-' + str(index)} {item.get('role')}: {item.get('name')}"
        + ("（禁用）" if item.get("disabled") else "")
        for index, item in enumerate(interactive[:30])
        if isinstance(item, dict) and item.get("name")
    ]
    lines = [f"页面：{title}{f' ({path})' if path else ''}"]
    if text:
        lines.append(f"可见内容：{text}")
    if controls:
        lines.append("可交互元素：" + "、".join(controls))
    return "\n".join(lines)


def _knowledge_source_cards(payload: dict[str, Any]) -> list[dict[str, Any]]:
    chunks = payload.get("chunks", []) if isinstance(payload, dict) else []
    cards = []
    for index, chunk in enumerate(chunks[:6]):
        if not isinstance(chunk, dict):
            continue
        raw_snippet = chunk.get("content") or chunk.get("content_with_weight") or chunk.get("highlight") or ""
        if isinstance(raw_snippet, (dict, list)):
            raw_snippet = json.dumps(raw_snippet, ensure_ascii=False)
        content = str(raw_snippet).strip()
        normalized_content = re.sub(r"\s+", " ", content).strip()
        snippet = normalized_content[:520]
        dataset_name = str(chunk.get("dataset_name") or "").strip()
        document_name = str(chunk.get("document_name") or chunk.get("document_keyword") or "").strip()
        title = document_name or dataset_name or "RAGFlow 知识片段"
        score = next(
            (chunk.get(key) for key in ("similarity", "score", "vector_similarity") if chunk.get(key) is not None),
            None,
        )
        citation = {
            "rank": index + 1,
            "chunk_id": chunk.get("chunk_id") or chunk.get("id"),
            "document_id": chunk.get("document_id") or chunk.get("doc_id"),
            "dataset_id": chunk.get("dataset_id"),
            "page": chunk.get("page") or chunk.get("page_num") or chunk.get("page_number"),
            "position": chunk.get("position") or chunk.get("positions") or chunk.get("location"),
        }
        citation = {key: value for key, value in citation.items() if value not in (None, "", [], {})}
        cards.append(
            {
                "kind": "knowledge_source",
                "id": str(chunk.get("chunk_id") or chunk.get("id") or f"ragflow-source-{index}"),
                "title": title[:160],
                "dataset_name": dataset_name[:160],
                "document_name": document_name[:160],
                "snippet": snippet,
                "content": content[:12000],
                "content_truncated": len(content) > 12000,
                "score": score,
                "source": "RAGFlow",
                "citation": citation,
                "target": {"path": "/agent-assistant", "query": {"citation": str(citation.get("chunk_id") or "")}},
            }
        )
    return cards


def _mcp_json_lines(text: str) -> list[dict[str, Any]]:
    """Parse RAGFlow's newline-delimited JSON without trusting free-form text."""
    items: list[dict[str, Any]] = []
    for line in str(text or "").splitlines():
        candidate = line.strip()
        if not candidate:
            continue
        try:
            value = json.loads(candidate)
        except (TypeError, ValueError):
            continue
        if isinstance(value, dict):
            items.append(value)
    if items:
        return items
    try:
        value = json.loads(str(text or ""))
    except (TypeError, ValueError):
        return []
    if isinstance(value, dict):
        return [value]
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _mcp_json_payload(result: dict[str, Any] | None) -> dict[str, Any]:
    """Unwrap MCP structured content without trusting arbitrary free-form text."""
    if not isinstance(result, dict):
        return {}
    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        return structured
    if isinstance(structured, list):
        return {"items": [item for item in structured if isinstance(item, dict)]}
    if "content" not in result:
        return result
    parsed = _mcp_json_lines(_mcp_text_content(result))
    if len(parsed) == 1:
        return parsed[0]
    if parsed:
        return {"items": parsed}
    return {}


def _mcp_payload_items(payload: dict[str, Any], *keys: str) -> list[dict[str, Any]]:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
    return []


def _ragflow_tool(user, tool_code: str):
    tool = (
        McpTool.objects.select_related("server")
        .filter(
            server__server_code=RAGFLOW_SERVER_CODE,
            server__status="active",
            server__health_status="healthy",
            tool_code=tool_code,
            status="enabled",
            risk_level="readonly",
        )
        .first()
    )
    return tool


def _ragflow_mcp_call(
    user,
    tool_code: str,
    arguments: dict[str, Any],
    *,
    run_id: str = "",
    request_id: str = "",
    trace_id: str = "",
) -> dict[str, Any]:
    registered_tool = (
        McpTool.objects.select_related("server")
        .filter(
            server__server_code=RAGFLOW_SERVER_CODE,
            tool_code=tool_code,
            status="enabled",
            risk_level="readonly",
        )
        .first()
    )
    if registered_tool is None:
        return {"status": "not_configured", "code": "RAGFLOW_TOOL_NOT_REGISTERED", "cards": [], "payload": {}}
    if registered_tool.server.status != "active":
        return {
            "status": "not_configured",
            "code": "RAGFLOW_MCP_NOT_ACTIVE",
            "cards": [],
            "payload": {},
            "details": {"server_status": registered_tool.server.status},
        }
    if registered_tool.server.health_status != "healthy":
        return {
            "status": "unavailable",
            "code": "RAGFLOW_MCP_UNHEALTHY",
            "cards": [],
            "payload": {},
            "details": {"health_status": registered_tool.server.health_status},
        }
    tool = _ragflow_tool(user, tool_code)
    if tool is None:
        return {"status": "not_configured", "code": "RAGFLOW_TOOL_NOT_REGISTERED", "cards": [], "payload": {}}
    try:
        result = call_registered_mcp_tool(
            tool,
            arguments,
            user=user,
            from_agent=True,
            source="agent_runtime",
            run_id=run_id,
            request_id=request_id,
            trace_id=trace_id,
        )
    except McpClientError as exc:
        status = "denied" if exc.code == "MCP_AGENT_DENIED" else "unavailable"
        return {"status": status, "code": exc.code, "cards": [], "payload": {}}
    except Exception:
        return {"status": "unavailable", "code": "RAGFLOW_QUERY_FAILED", "cards": [], "payload": {}}
    if isinstance(result, dict) and result.get("error"):
        return {"status": "unavailable", "code": str(result.get("error"))[:96], "cards": [], "payload": {}}
    error_items = _mcp_json_lines(_mcp_text_content(result))
    if error_items and error_items[0].get("error"):
        return {"status": "unavailable", "code": str(error_items[0].get("error"))[:96], "cards": [], "payload": {}}
    return {"status": "ok", "code": "", "result": result, "cards": [], "payload": {}}


def _ragflow_setup_message(result: dict[str, Any], resource_label: str) -> str:
    """Turn MCP registration/health state into an actionable assistant message."""
    code = str(result.get("code") or "")
    if code == "RAGFLOW_MCP_NOT_ACTIVE":
        return f"RAGFlow MCP 已登记，但当前仍处于测试状态，助手不会调用它。请在智能能力中心完成网关健康检查后启用 {resource_label} 工具。"
    if code == "RAGFLOW_MCP_UNHEALTHY":
        return f"RAGFlow MCP 当前未通过健康检查，暂时不能使用 {resource_label}。请先恢复网关连接后再重试。"
    return f"当前尚未登记可用的 RAGFlow {resource_label} 工具，请先在智能能力中心完成连接配置和工具授权。"


def _ragflow_knowledge_query(
    user,
    query: str,
    dataset_ids: list[str] | None = None,
    document_ids: list[str] | None = None,
    *,
    run_id: str = "",
    request_id: str = "",
    trace_id: str = "",
) -> dict[str, Any]:
    scoped_dataset_ids = [str(item).strip() for item in (dataset_ids or []) if str(item).strip()][:20]
    scoped_document_ids = [str(item).strip() for item in (document_ids or []) if str(item).strip()][:20]
    if not scoped_dataset_ids and _ragflow_tool(user, "ragflow_list_datasets") is not None:
        catalog = _ragflow_mcp_call(
            user,
            "ragflow_list_datasets",
            {"page": 1, "page_size": 100},
            run_id=run_id,
            request_id=request_id,
            trace_id=trace_id,
        )
        if catalog.get("status") != "ok":
            return catalog
        catalog_payload = _mcp_json_payload(catalog.get("result"))
        datasets = _mcp_payload_items(catalog_payload, "items", "datasets", "data")
        scoped_dataset_ids = [str(item.get("id") or item.get("dataset_id") or "").strip() for item in datasets]
        scoped_dataset_ids = [item for item in scoped_dataset_ids if item][:20]
        if not scoped_dataset_ids:
            return {"status": "no_datasets", "code": "RAGFLOW_NO_DATASETS", "cards": [], "payload": {}}
    result = _ragflow_mcp_call(
        user,
        "ragflow_retrieval",
        {
            "question": query,
            "page": 1,
            "page_size": 6,
            "top_k": 64,
            **({"dataset_ids": scoped_dataset_ids} if scoped_dataset_ids else {}),
            **({"document_ids": scoped_document_ids} if scoped_document_ids else {}),
        },
        run_id=run_id,
        request_id=request_id,
        trace_id=trace_id,
    )
    if result.get("status") != "ok":
        return result
    mcp_result = result.get("result") or {}

    text = _mcp_text_content(mcp_result)
    if isinstance(mcp_result, dict) and mcp_result.get("isError"):
        if "No accessible datasets found" in text:
            return {"status": "no_datasets", "code": "RAGFLOW_NO_DATASETS", "cards": [], "payload": {}}
        return {"status": "query_failed", "code": "RAGFLOW_QUERY_FAILED", "cards": [], "payload": {}}
    payload = _mcp_json_payload(mcp_result)
    cards = _knowledge_source_cards(payload)
    return {"status": "ok", "code": "", "cards": cards, "payload": payload}


def _ragflow_document_preview_query(user, scope: dict[str, str], keywords: str = "", *, run_id: str = "", request_id: str = "", trace_id: str = "") -> dict[str, Any]:
    arguments = {
        "dataset_id": scope["dataset_id"],
        "document_id": scope["document_id"],
        "page": 1,
        "page_size": 20,
    }
    if keywords:
        arguments["keywords"] = keywords[:500]
    result = _ragflow_mcp_call(
        user,
        "ragflow_list_document_chunks",
        arguments,
        run_id=run_id,
        request_id=request_id,
        trace_id=trace_id,
    )
    if result.get("status") != "ok":
        return result
    mcp_result = result.get("result") or {}
    if isinstance(mcp_result, dict) and mcp_result.get("isError"):
        return {"status": "query_failed", "code": "RAGFLOW_DOCUMENT_PREVIEW_FAILED", "cards": [], "payload": {}}
    payload = _mcp_json_payload(mcp_result)
    document = payload.get("document") if isinstance(payload.get("document"), dict) else {}
    chunks = payload.get("chunks") if isinstance(payload.get("chunks"), list) else []
    cards = _knowledge_source_cards(
        {
            "chunks": [
                {
                    **chunk,
                    "dataset_name": scope.get("dataset_name", ""),
                    "document_name": chunk.get("document_name") or scope.get("document_name") or document.get("name", ""),
                }
                for chunk in chunks
                if isinstance(chunk, dict)
            ]
        }
    )
    for card in cards:
        card["citation"]["dataset_id"] = scope["dataset_id"]
        card["citation"]["document_id"] = scope["document_id"]
    payload["document"] = {
        **document,
        "id": document.get("id") or scope["document_id"],
        "name": document.get("name") or scope.get("document_name", ""),
        "dataset_id": document.get("dataset_id") or scope["dataset_id"],
    }
    return {"status": "ok", "code": "", "cards": cards, "payload": payload}


def _ragflow_chat_query(user, query: str, scope: dict[str, str], *, run_id: str = "", request_id: str = "", trace_id: str = "") -> dict[str, Any]:
    result = _ragflow_mcp_call(
        user,
        "ragflow_chat_completion",
        {
            "chat_id": scope["chat_id"],
            "question": query[:2000],
            "quote": True,
        },
        run_id=run_id,
        request_id=request_id,
        trace_id=trace_id,
    )
    if result.get("status") != "ok":
        return result
    mcp_result = result.get("result") or {}
    if isinstance(mcp_result, dict) and mcp_result.get("isError"):
        return {"status": "query_failed", "code": "RAGFLOW_CHAT_QUERY_FAILED", "cards": [], "payload": {}}
    payload = _mcp_json_payload(mcp_result)
    reference = payload.get("reference") if isinstance(payload.get("reference"), dict) else {}
    raw_chunks = reference.get("chunks", [])
    if isinstance(raw_chunks, dict):
        raw_chunks = list(raw_chunks.values())
    if not isinstance(raw_chunks, list):
        raw_chunks = []
    normalized_chunks = []
    for chunk in raw_chunks:
        if not isinstance(chunk, dict):
            continue
        normalized_chunks.append(
            {
                **chunk,
                "document_name": chunk.get("document_name") or chunk.get("document_keyword") or chunk.get("docnm_kwd") or chunk.get("docnm"),
                "dataset_name": chunk.get("dataset_name") or chunk.get("kb_name") or chunk.get("knowledgebase_name"),
            }
        )
    cards = _knowledge_source_cards({"chunks": normalized_chunks})
    payload["chat_id"] = payload.get("chat_id") or scope["chat_id"]
    payload["answer"] = str(payload.get("answer") or payload.get("content") or "").strip()
    payload["reference"] = reference
    return {"status": "ok", "code": "", "cards": cards, "payload": payload}


def _ragflow_catalog_query(user, tool_code: str, card_kind: str, label: str, arguments: dict[str, Any], *, run_id: str = "", request_id: str = "", trace_id: str = "") -> dict[str, Any]:
    result = _ragflow_mcp_call(user, tool_code, arguments, run_id=run_id, request_id=request_id, trace_id=trace_id)
    if result.get("status") != "ok":
        return result
    mcp_result = result.get("result") or {}
    if isinstance(mcp_result, dict) and mcp_result.get("isError"):
        return {"status": "query_failed", "code": "RAGFLOW_CATALOG_FAILED", "cards": [], "payload": {}}
    payload = _mcp_json_payload(mcp_result)
    items = _mcp_payload_items(payload, "items", "datasets", "chats", "documents", "docs", "chunks", "data")
    if not items and any(key in payload for key in ("id", "dataset_id", "chat_id", "document_id", "name")):
        items = [payload]
    cards = []
    for index, item in enumerate(items[:30]):
        item_id = str(item.get("id") or item.get("document_id") or item.get("dataset_id") or item.get("chat_id") or f"ragflow-{card_kind}-{index}")
        title = str(item.get("name") or item.get("dataset_name") or item.get("chat_name") or item.get("description") or item_id).strip()
        description = str(item.get("description") or "").strip()
        cards.append(
            {
                "kind": card_kind,
                "id": item_id,
                "title": title[:160] or label,
                "description": description[:600],
                "source": "RAGFlow",
                "catalog_type": label,
                "scope": arguments if card_kind == "knowledge_document" else ({"dataset_id": item_id, "dataset_name": title} if card_kind == "knowledge_dataset" else None),
                "metadata": {
                    key: item.get(key)
                    for key in ("document_count", "doc_count", "status", "run", "progress", "type", "size", "chunk_count", "create_time", "create_date", "update_time", "update_date")
                    if item.get(key) not in (None, "", [], {})
                },
            }
        )
    return {"status": "ok", "code": "", "cards": cards, "payload": {"items": items, "total": len(items)}}


def _gallery_media_url(image: GalleryImage, field_name: str) -> str:
    try:
        field = getattr(image, field_name, None)
        path = getattr(field, "name", None) if field else None
    except Exception:
        path = None
    return build_gallery_file_url(path, request=None) if path else ""


def _gallery_search(user, query: str) -> dict[str, Any]:
    """Search only enabled public gallery content and return safe navigation cards."""
    if not user or not getattr(user, "is_authenticated", False):
        return {"status": "denied", "query": query, "albums": [], "images": []}
    keyword = str(query or "").strip()[:80]
    album_filters = Q(status=True, is_public=True)
    image_filters = Q(album__status=True, album__is_public=True)
    if keyword:
        album_filters &= Q(name__icontains=keyword) | Q(slug__icontains=keyword) | Q(description__icontains=keyword)
        image_filters &= (
            Q(title__icontains=keyword)
            | Q(caption__icontains=keyword)
            | Q(alt_text__icontains=keyword)
            | Q(tags__icontains=keyword)
            | Q(machine_type__icontains=keyword)
            | Q(platform__icontains=keyword)
            | Q(scene__icontains=keyword)
            | Q(album__name__icontains=keyword)
        )
    albums = list(GalleryAlbum.objects.filter(album_filters).prefetch_related("images")[:12])
    images = list(GalleryImage.objects.filter(image_filters).select_related("album")[:24])
    album_cards = []
    for album in albums:
        try:
            cover = album.cover_image
        except GalleryImage.DoesNotExist:
            cover = None
        if cover is None:
            cover = album.images.order_by("-is_cover", "id").first()
        album_cards.append(
            {
                "kind": "gallery_album",
                "id": str(album.id),
                "title": album.name,
                "description": album.description or "",
                "snippet": f"{album.images.count()} 张图片",
                "source": "DMS 图库",
                "metadata": {"image_count": album.images.count(), "is_public": True},
                "target": {"path": "/gallery", "query": {"album_id": str(album.id)}, "source": "gallery_search", "authorized": True},
                "cover_url": _gallery_media_url(cover, "thumbnail") if cover else "",
            }
        )
    image_cards = []
    for image in images:
        image_cards.append(
            {
                "kind": "gallery_image",
                "id": str(image.id),
                "title": image.title or f"图库图片 {image.id}",
                "description": image.caption or image.alt_text or "",
                "snippet": image.caption or image.tags or image.scene or "图库图片",
                "source": "DMS 图库",
                "album_id": str(image.album_id),
                "album_name": image.album.name if image.album_id else "",
                "image_url": _gallery_media_url(image, "image"),
                "thumbnail_url": _gallery_media_url(image, "thumbnail"),
                "metadata": {"media_type": image.media_type, "tags": image.tags, "scene": image.scene},
                "target": {
                    "path": "/gallery",
                    "query": {"album_id": str(image.album_id), "image_id": str(image.id)},
                    "source": "gallery_search",
                    "authorized": True,
                },
            }
        )
    return {"status": "ok", "query": keyword, "albums": album_cards, "images": image_cards}


def _execute_intent(
    user,
    message: str,
    plan: dict[str, Any],
    execution_meta: dict[str, Any] | None = None,
    run: AgentRun | None = None,
) -> tuple[str, str, list[dict[str, Any]], str | None]:
    execution_meta = execution_meta if execution_meta is not None else {}
    intent = plan["intent"]
    if intent == "compound_readonly":
        task_tab = plan["parameters"].get("task_tab") or "pending"
        task_payload = build_task_center(user, task_tab)
        supply_payload = _office_supply_catalog(user, message)
        task_count = task_payload.get("counts", {}).get(task_tab, len(task_payload.get("items", [])))
        supply_count = supply_payload.get("total", 0)
        task_summary = (
            f"有 {task_count} 项待处理任务" if task_tab == "pending" and task_count else
            "没有待处理任务" if task_tab == "pending" else
            f"有 {task_count} 项已处理事项"
        )
        supply_summary = (
            f"耗材目录有 {supply_count} 条可查看记录，展示前 {len(supply_payload.get('items', []))} 条"
            if supply_count
            else "耗材目录没有找到匹配记录"
        )
        answer = f"我分别整理了两部分：\n1. 待办：{task_summary}。\n2. 耗材：{supply_summary}。"
        cards = _task_cards(task_payload) + _office_supply_catalog_cards(supply_payload)
        execution_meta["compound_results"] = {
            "task_center": {"tab": task_tab, "count": task_count},
            "office_supply_catalog": {"query": supply_payload.get("query", ""), "total": supply_count, "shown": len(supply_payload.get("items", []))},
        }
        return intent, answer, cards, task_tab

    if intent == "assistant_identity":
        return (
            intent,
            "我是 DMS 智能助手，运行在 DMS Agent Runtime 上。当前可以查询待办、门户应用和公告、组织归属、耗材库存及统一能力目录；也可以在权限和确认规则允许时，协助进入受控的耗材领用流程。模型负责理解和整理请求，实际数据查询与业务动作仍由 DMS 权限、工具白名单和审计链路执行。",
            [],
            None,
        )

    if intent == "page_capability":
        page_context = plan.get("parameters", {}).get("page_context") or {}
        payload = _page_capability_snapshot(user, page_context)
        controls = payload.get("controls") or []
        routes = payload.get("routes") or []
        control_lines = [
            f"- {item['name']}（{'只读' if item['risk_level'] == 'readonly' else '需确认'}{('，已禁用' if item['disabled'] else '')}）"
            for item in controls[:20]
        ]
        route_lines = [
            f"- {item['title']}：{item['description']}（{item['risk_level']}）"
            for item in routes[:12]
        ]
        sections = [f"当前页面：{payload.get('title') or '当前页面'}（{payload.get('path') or '未提供路由'}）"]
        if route_lines:
            sections.append("已登记能力：\n" + "\n".join(route_lines))
        if control_lines:
            sections.append("页面控件：\n" + "\n".join(control_lines))
        if not route_lines and not control_lines:
            sections.append("当前没有观察到可解释的页面控件或已登记能力。")
        answer = "\n\n".join(sections) + "\n\n只读查询可以继续直接询问；提交、保存、删除等动作仍需要单独确认。"
        card = {
            "kind": "page_capability",
            "id": payload.get("path") or "page",
            "title": f"{payload.get('title') or '当前页面'}能力清单",
            "source": "当前页面上下文与 DMS 能力目录",
            "path": payload.get("path") or "",
            "controls": controls,
            "routes": routes,
            "summary": payload.get("summary") or {},
            "readonly": True,
        }
        return intent, answer, [card], None

    if intent == "page_context_query":
        page_context = plan.get("parameters", {}).get("page_context") or {}
        query = str(plan.get("parameters", {}).get("query") or message).strip()
        payload = _page_context_lookup(page_context, query)
        matches = payload.get("matches") or []
        content_lines = []
        for match in matches[:20]:
            headers = match.get("headers") or []
            values = match.get("values") or []
            pairs = []
            for index, value in enumerate(values):
                if not value:
                    continue
                label = headers[index] if index < len(headers) and headers[index] else f"字段{index + 1}"
                pairs.append(f"{label}：{value}")
            if pairs:
                content_lines.append("；".join(pairs))
        if matches:
            answer = f"我从当前页面“{payload.get('title') or '当前页面'}”的可见表格中找到 {len(matches)} 条匹配记录：\n" + "\n".join(f"{index}. {line}" for index, line in enumerate(content_lines[:10], 1))
            content = "\n".join(f"- {line}" for line in content_lines[:20])
        elif payload.get("visible_match"):
            answer = f"当前页面“{payload.get('title') or '当前页面'}”的可见内容中包含相关信息，但没有解析出结构化表格记录。"
            content = str(payload.get("visible_text") or "")
        else:
            answer = f"当前页面“{payload.get('title') or '当前页面'}”已展示内容中没有找到与“{query}”匹配的记录。"
            content = "当前页面没有找到匹配的可见内容。"
        card = {
            "kind": "page_data",
            "id": f"{payload.get('path') or 'page'}:{payload.get('query') or 'snapshot'}",
            "title": f"{payload.get('title') or '当前页面'}数据",
            "source": "当前页面快照",
            "path": payload.get("path") or "",
            "query": payload.get("query") or "",
            "content": content[:6000],
            "matches": matches[:30],
            "readonly": True,
        }
        return intent, answer, [card], None

    if intent == "page_control":
        control = plan.get("parameters", {}).get("page_control") or {}
        status = str(control.get("status") or "not_found")
        name = str(control.get("name") or control.get("requested") or "目标控件")
        if status == "ambiguous":
            candidates = control.get("candidates") if isinstance(control.get("candidates"), list) else []
            labels = "、".join(str(item.get("name") or "") for item in candidates[:5] if isinstance(item, dict))
            suffix = f"候选：{labels}。" if labels else ""
            return intent, f"当前页面有多个可能的“{name}”控件，请补充序号，例如“点击第一个{name}”。{suffix}", [{"kind": "page_control", "id": "ambiguous", "title": name, **control}], None
        if status != "ready" or plan.get("policy", {}).get("decision") != "allow":
            if status == "ready":
                blocked_card = {**control, "status": "blocked", "requires_confirmation": True}
                return intent, f"我识别到页面控件“{name}”，但它可能改变页面或业务状态。请在确认后再点击。", [{"kind": "page_control", "id": control.get("key") or name, "title": name, **blocked_card}], None
            return intent, f"当前页面没有观察到可点击的“{name}”控件。请先确认页面已加载，或换用页面上显示的按钮文字。", [{"kind": "page_control", "id": "not-found", "title": name, **control}], None
        card = {
            "kind": "page_control",
            "id": control.get("key") or control.get("index"),
            "title": name,
            "action": control.get("action", "click"),
            "control_key": control.get("key", ""),
            "control_index": control.get("index"),
            "control_name": name,
            "status": "ready",
            "risk_level": "readonly",
        }
        return intent, f"已定位当前页面按钮“{name}”，正在执行一次低风险点击。", [card], None

    if intent == "navigation":
        target = plan["parameters"].get("target") or {}
        if not target.get("path"):
            suggestions = suggest_navigation_routes(user, message, limit=5)
            if suggestions:
                labels = "、".join(str(item.get("title") or "") for item in suggestions)
                cards = [
                    {
                        "kind": "navigation_suggestion",
                        "id": item.get("code") or item.get("route_code"),
                        "title": item.get("title"),
                        "description": item.get("description"),
                        "route_code": item.get("route_code"),
                        "source": item.get("source"),
                        "target": item.get("target"),
                        "match_score": item.get("match_score"),
                    }
                    for item in suggestions
                ]
                return intent, f"我没有精确匹配到目标页面。根据当前账号可见菜单，猜你可能想打开：{labels}。请点击候选入口确认。", cards, None
            catalog = build_assistant_route_catalog(user, limit=500)
            suggestions = [
                str(item.get("title") or "").strip()
                for item in catalog.get("routes", [])
                if isinstance(item, dict) and item.get("intent") == "navigation" and item.get("title")
            ][:5]
            hint = "、".join(suggestions)
            suffix = f"你可以试试：{hint}。" if hint else "请换一个菜单名称或先确认自己有该菜单权限。"
            return intent, f"我没有找到可以打开的内部页面。{suffix}", [], None
        title = target.get("title") or "目标页面"
        return intent, f"已为你打开“{title}”。", [{"kind": "navigation", "id": target.get("path"), "title": title, "target": target}], None

    if intent == "mcp_readonly_query":
        route_code = str(plan.get("parameters", {}).get("route_code") or "")
        resolved = find_readonly_mcp_route(user, route_code)
        if resolved is None or plan.get("policy", {}).get("decision") != "allow":
            return intent, "当前动态 MCP 路由未通过用户权限或只读策略校验，本次没有调用外部工具。", [], None
        route, tool = resolved
        arguments = plan.get("parameters", {}).get("tool_arguments") or {}
        try:
            upstream = call_registered_mcp_tool(
                tool,
                arguments,
                user=user,
                from_agent=True,
                source="agent_runtime",
                run_id=str(run.run_id) if run else "",
                request_id=str(execution_meta.get("command_id") or ""),
                trace_id=str(run.trace_id) if run else "",
            )
        except McpClientError as exc:
            execution_meta["mcp_route"] = {"route_code": route_code, "status": "failed", "error_code": exc.code}
            return intent, f"动态 MCP 路由“{route.get('title') or route_code}”调用失败：{exc.message}", [], None
        except Exception:
            execution_meta["mcp_route"] = {"route_code": route_code, "status": "failed", "error_code": "MCP_CALL_FAILED"}
            return intent, f"动态 MCP 路由“{route.get('title') or route_code}”调用失败，请查看 MCP 调用审计。", [], None
        text = _mcp_text_content(upstream)
        if not text:
            try:
                text = json.dumps(upstream, ensure_ascii=False, indent=2)
            except (TypeError, ValueError):
                text = str(upstream or "")
        content = text[:6000]
        page_context_text = _page_context_text(plan.get("parameters", {}).get("page_context"))
        if page_context_text and tool.tool_code in {"browser_snapshot", "take_snapshot", "get_accessibility_snapshot"}:
            content = f"【当前门户页面上下文】\n{page_context_text}\n\n【页面 MCP 返回】\n{content}"
        execution_meta["mcp_route"] = {"route_code": route_code, "tool_code": tool.tool_code, "status": "completed"}
        card = {
            "kind": "mcp_result",
            "id": route_code,
            "title": route.get("title") or tool.name,
            "source": route.get("source") or tool.server.server_code,
            "route_code": route_code,
            "tool_code": tool.tool_code,
            "content": content,
            "truncated": len(text) > 6000,
            "arguments": arguments,
        }
        return intent, f"已通过已登记的只读 MCP 路由“{route.get('title') or tool.name}”完成查询，结果已整理在下方。", [card], None

    if intent == "subsystem_api_query":
        route_code = str(plan.get("parameters", {}).get("route_code") or "")
        resolved = find_readonly_subsystem_api_route(user, route_code)
        if resolved is None or plan.get("policy", {}).get("decision") != "allow":
            return intent, "当前子系统 API 路由未通过用户权限或只读策略校验，本次没有调用目标系统。", [], None
        route, capability = resolved
        arguments = plan.get("parameters", {}).get("api_arguments") or {}
        try:
            result = call_readonly_capability(
                user,
                capability.code,
                arguments,
                run_id=str(run.run_id) if run else "",
                request_id=str(execution_meta.get("command_id") or ""),
                trace_id=str(run.trace_id) if run else "",
                source="agent_runtime",
            )
        except SubsystemApiError as exc:
            execution_meta["subsystem_api"] = {
                "route_code": route_code,
                "status": "failed",
                "error_code": exc.code,
                "invocation_id": getattr(exc, "invocation_id", ""),
            }
            return intent, f"子系统 API“{route.get('title') or capability.name}”调用失败：{exc.message}", [], None
        except Exception:
            execution_meta["subsystem_api"] = {"route_code": route_code, "status": "failed", "error_code": "SUBSYSTEM_API_FAILED"}
            return intent, f"子系统 API“{route.get('title') or capability.name}”调用失败，请检查服务端白名单和 API 状态。", [], None
        content = result.get("data") if isinstance(result, dict) else result
        try:
            content_text = json.dumps(content, ensure_ascii=False, indent=2)
        except (TypeError, ValueError):
            content_text = str(content or "")
        execution_meta["subsystem_api"] = {
            "route_code": route_code,
            "capability_code": capability.code,
            "invocation_id": result.get("invocation_id") if isinstance(result, dict) else "",
            "status": "completed",
            "status_code": result.get("status_code") if isinstance(result, dict) else None,
        }
        card = {
            "kind": "subsystem_api_result",
            "id": route_code,
            "title": route.get("title") or capability.name,
            "source": capability.app.name,
            "system_code": capability.app.system_code,
            "route_code": route_code,
            "capability_code": capability.code,
            "invocation_id": result.get("invocation_id") if isinstance(result, dict) else "",
            "content": content_text[:6000],
            "data": content,
            "arguments": arguments,
            "readonly": True,
        }
        return intent, f"已通过已登记的只读 API“{route.get('title') or capability.name}”完成查询，结果已整理在下方。", [card], None

    if intent == "gallery_search":
        query = plan["parameters"].get("query") or _gallery_query(message)
        payload = _gallery_search(user, query)
        album_cards = payload.get("albums") or []
        image_cards = payload.get("images") or []
        cards = album_cards + image_cards
        execution_meta["gallery_search"] = {
            "status": payload.get("status"),
            "query": query,
            "album_count": len(album_cards),
            "image_count": len(image_cards),
            "scope": "public_enabled_gallery",
        }
        if payload.get("status") == "denied":
            return intent, "当前账号没有可查询的图库范围。", [], None
        if not query:
            return intent, "请告诉我相册名称、机型或图片关键词，例如“打开图库里的小麦机相册”。", [], None
        if not cards:
            return intent, f"我在当前可见图库中没有找到与“{query}”匹配的相册或图片。可以换一个机型、标签或相册名称继续搜索。", [], None
        if any(verb in str(message or "") for verb in ("打开", "进入", "跳转", "前往")) and len(album_cards) == 1:
            album = album_cards[0]
            cards = [
                {
                    "kind": "navigation",
                    "id": album["target"]["path"],
                    "title": album["title"],
                    "target": album["target"],
                },
                *cards,
            ]
            answer = f"已定位到图库相册“{album['title']}”，正在打开；相册共 {album['metadata'].get('image_count', 0)} 张图片。"
        else:
            answer = f"我在当前可见图库中找到 {len(album_cards)} 个相册和 {len(image_cards)} 张匹配图片，结果已整理在下方。点击相册或图片卡片即可进入图库查看。"
        return intent, answer, cards, None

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

    if intent == "profile":
        dept = getattr(user, "dept", None)
        section_dept = getattr(user, "section_dept", None)
        if dept is None:
            return intent, "当前账号还没有关联有效部门，请联系管理员或统一身份系统维护组织信息。", [], None
        dept_path = Dept.get_region_name(dept) or dept.name
        answer = f"你当前归属部门：{dept_path}。"
        if section_dept is not None and section_dept.id != dept.id:
            answer += f"所属科室：{Dept.get_region_name(section_dept) or section_dept.name}。"
        return (
            intent,
            answer,
            [{"kind": "profile", "id": user.id, "title": getattr(user, "name", "") or getattr(user, "username", ""), "dept_name": dept_path}],
            None,
        )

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
            f"查看统一登录与能力目录、查看 RAGFlow 可访问的知识库和对话助手目录（当前可见来源 {len(sources)} 个）。耗材领用支持先保存待提交草稿，"
            "并在展示影响范围后通过“确认提交耗材申请”提交审批；不会自动审批、删除或修改已提交数据；"
            "实际结果仍受 DMS 菜单权限和数据权限控制。"
        )
        return intent, answer, _source_cards(payload), None

    if intent == "action_catalog":
        payload = build_agent_action_catalog(user, query=plan["parameters"].get("query", ""))
        execution_meta["action_catalog"] = {"total": payload.get("total", 0), "query": payload.get("query", "")}
        if payload.get("total"):
            answer = f"当前有 {payload['total']} 个已授权、可由助手协助的流程动作，已按风险等级整理在下方。"
        else:
            answer = "当前没有找到已授权且允许 Agent 调用的流程动作。你可以联系智能能力管理员登记流程动作并配置授权。"
        return intent, answer, _action_cards(payload), None

    if intent == "capability_probe":
        payload = build_capability_probe(user, query=message, context=execution_meta)
        execution_meta["capability_probe"] = payload
        summary = payload["summary"]
        answer = (
            f"已完成一次 Agent 能力探测（Dry-run）：共盘点 {summary['total']} 项能力，"
            f"其中 {summary['available']} 项已可用、{summary['guarded']} 项受控可用、"
            f"{summary['planned']} 项规划中、{summary['blocked']} 项当前阻断。"
            "本次没有调用外部工具、没有写入业务数据，也没有新增长期记忆。"
        )
        return intent, answer, [], None

    if intent == "process_action_execute":
        action_code = plan["parameters"].get("action_code") or ""
        authorization = plan["parameters"].get("action_authorization") or {}
        action_input = plan["parameters"].get("action_input") or {}
        missing_input_fields = plan["parameters"].get("missing_input_fields") or []
        if plan["policy"]["decision"] != "allow":
            pending = {
                "action_code": action_code,
                "input": action_input,
                "authorization": authorization,
                "missing_input_fields": missing_input_fields,
            }
            execution_meta["pending_action"] = pending
            execution_meta["session_state"] = "action_confirmation_pending"
            if not authorization.get("allowed"):
                return intent, f"当前不能执行流程动作“{action_code or '未识别动作'}”：{plan['policy']['reason']}。本次没有执行写入。", [], None
            if missing_input_fields:
                labels = "、".join(str(item.get("label") or item.get("name")) for item in missing_input_fields if isinstance(item, dict))
                card = {
                    "kind": "process_action",
                    "id": action_code,
                    "title": authorization.get("name") or action_code,
                    "action_code": action_code,
                    "risk_level": authorization.get("risk_level"),
                    "executor_type": authorization.get("executor_type"),
                    "missing_input_fields": missing_input_fields,
                    "description": "请补充必填参数后再确认执行",
                }
                return intent, f"已识别流程动作“{authorization.get('name') or action_code}”，还需要补充：{labels or '必填参数'}。可以发送“参数：{{...}}”补充 JSON 参数；补齐后再输入确认口令。", [card], None
            phrase = str((authorization.get("confirmation_policy") or {}).get("phrase") or "确认执行")
            card = {
                "kind": "process_action",
                "id": action_code,
                "title": authorization.get("name") or action_code,
                "action_code": action_code,
                "action_kind": authorization.get("action_kind"),
                "risk_level": authorization.get("risk_level"),
                "executor_type": authorization.get("executor_type"),
                "description": authorization.get("description") or "已授权动作，等待确认",
            }
            return (
                intent,
                f"我已找到并校验流程动作“{authorization.get('name') or action_code}”。\n"
                f"执行方式：{authorization.get('executor_type') or '受控适配器'}；风险等级：{authorization.get('risk_level') or '需确认'}。\n"
                f"当前不会执行写入，请明确输入“{phrase}”后继续。",
                [card],
                None,
            )
        try:
            execution = execute_process_action(
                user,
                action_code,
                action_input,
                confirmation_phrase=message,
                confirmed=True,
                idempotency_key=execution_meta.get("command_id", ""),
                run=run,
            )
        except ActionExecutionError as exc:
            execution_meta["session_state"] = "action_failed"
            return intent, f"流程动作“{action_code}”未完成：{exc.message}。本次没有自动重试。", [], None
        execution_meta["action_execution"] = execution.get("execution") or {}
        execution_meta["pending_action"] = {}
        execution_meta["session_state"] = "action_completed" if execution.get("status") == "completed" else "action_replayed"
        output = (execution.get("execution") or {}).get("output") or {}
        card = {
            "kind": "process_action_execution",
            "id": (execution.get("execution") or {}).get("execution_id"),
            "title": authorization.get("name") or action_code,
            "action_code": action_code,
            "status": execution.get("status"),
            "executor_type": authorization.get("executor_type"),
            "output": output,
        }
        return intent, f"流程动作“{authorization.get('name') or action_code}”已完成，执行结果已记录并可追溯。", [card], None

    if intent == "office_supply_catalog":
        payload = _office_supply_catalog(user, plan["parameters"].get("query") or message)
        items = payload.get("items", [])
        if any(keyword in message.lower() for keyword in ("哪些有库存", "有库存的", "可用库存")):
            available_items = [item for item in items if item.get("stock_status") == "available"]
            if available_items:
                answer = f"当前有库存的耗材共 {len(available_items)} 条，已按你的权限展示前 {len(available_items)} 条。"
            else:
                answer = "当前没有查询到有库存的耗材记录。"
        elif payload["total"] == 1 and _looks_like_stock_quantity_request(message):
            item = items[0]
            answer = f"“{item.get('name') or payload.get('query') or '该耗材'}”当前库存为 {item.get('quantity', 0)} {item.get('unit') or '件'}，状态：{item.get('stock_status_label') or '未知'}。"
        elif payload["total"]:
            query_hint = f"（关键词：{payload['query']}）" if payload.get("query") else ""
            answer = f"我从耗材目录查到 {payload['total']} 条你当前可查看的记录{query_hint}，展示前 {len(items)} 条。库存状态已按当前台账计算。"
        else:
            answer = "当前耗材目录没有找到匹配记录。你可以换名称、品牌或规格继续查询。"
        return intent, answer, _office_supply_catalog_cards(payload), None

    if intent == "office_supply_requisitions":
        payload = _my_office_supply_requisitions(user)
        answer = f"我查到你可查看的耗材领用申请 {payload['total']} 条，展示最近 {len(payload['items'])} 条。"
        return intent, answer, _office_supply_requisition_cards(payload), None

    if intent == "knowledge_query":
        query = plan["parameters"].get("query") or _knowledge_query(message)
        scope = plan["parameters"].get("knowledge_scope") or {}
        result = _ragflow_knowledge_query(
            user,
            query,
            plan["parameters"].get("dataset_ids") or [],
            plan["parameters"].get("document_ids") or [],
            run_id=str(run.run_id) if run else "",
            request_id=str(execution_meta.get("command_id") or ""),
            trace_id=str(run.trace_id) if run else "",
        )
        payload = result.get("payload") or {}
        cards = result.get("cards") or []
        pagination = payload.get("pagination") if isinstance(payload, dict) else {}
        total = pagination.get("total_chunks", len(cards)) if isinstance(pagination, dict) else len(cards)
        execution_meta["knowledge"] = {
            "provider": "ragflow",
            "query": query,
            "status": result.get("status"),
            "source_count": len(cards),
            "total_chunks": total,
            "scope": scope,
        }
        if result.get("status") == "not_configured":
            answer = _ragflow_setup_message(result, "知识检索")
        elif result.get("status") == "no_datasets":
            answer = "RAGFlow 已连接，但当前账号没有可访问的知识库。请先在 RAGFlow 中创建或授权知识库，并完成文档索引。"
        elif result.get("status") != "ok":
            answer = "RAGFlow 知识检索暂时不可用。本次没有调用写入能力，你可以稍后重试或检查 MCP 健康状态。"
        elif not cards:
            answer = f"RAGFlow 已完成检索，但没有找到与“{query}”相关的知识片段。可以换一个更具体的关键词继续搜索。"
        else:
            scope_hint = f"（限定知识库：{scope.get('dataset_name') or scope.get('dataset_id')}）" if scope else ""
            answer = f"我通过 RAGFlow 找到 {total} 条与“{query}”相关的知识片段{scope_hint}，下面展示 {len(cards)} 条来源。回答只依据这些检索结果整理，不会改变业务数据或权限。"
        return intent, answer, cards, None

    if intent == "knowledge_document_preview":
        scope = plan["parameters"].get("knowledge_scope") or {}
        if not scope.get("dataset_id"):
            return intent, "请先查询并选择一个 RAGFlow 知识库，再选择要预览的文档。", [], None
        if not scope.get("document_id"):
            return intent, "请先在知识库文档目录中选择一个文档，再预览它的解析片段。", [], None
        result = _ragflow_document_preview_query(
            user,
            scope,
            plan["parameters"].get("keywords", ""),
            run_id=str(run.run_id) if run else "",
            request_id=str(execution_meta.get("command_id") or ""),
            trace_id=str(run.trace_id) if run else "",
        )
        cards = result.get("cards") or []
        payload = result.get("payload") or {}
        pagination = payload.get("pagination") if isinstance(payload, dict) else {}
        total = pagination.get("total_chunks", len(cards)) if isinstance(pagination, dict) else len(cards)
        execution_meta["knowledge_document_preview"] = {
            "provider": "ragflow",
            "status": result.get("status"),
            "dataset_id": scope.get("dataset_id"),
            "document_id": scope.get("document_id"),
            "document_name": scope.get("document_name") or (payload.get("document") or {}).get("name", ""),
            "keywords": plan["parameters"].get("keywords", ""),
            "chunk_count": total,
        }
        if result.get("status") == "not_configured":
            answer = _ragflow_setup_message(result, "文档片段预览")
        elif result.get("status") == "denied":
            answer = "RAGFlow 已连接，但当前 MCP 工具策略禁止 Agent 读取文档片段。请由智能能力管理员打开只读预览工具。"
        elif result.get("status") != "ok":
            answer = "RAGFlow 暂时无法返回该文档的解析片段，请检查文档解析状态或稍后重试。"
        elif not cards:
            answer = "该文档当前没有可预览的解析片段，可能仍在解析中或尚未建立索引。"
        else:
            keyword_hint = f"（关键词：{plan['parameters'].get('keywords')}）" if plan["parameters"].get("keywords") else ""
            answer = f"已读取文档“{scope.get('document_name') or (payload.get('document') or {}).get('name') or scope['document_id']}”{keyword_hint}的 {total} 个解析片段，下面可以展开查看内容和引用位置。"
        return intent, answer, cards, None

    if intent == "knowledge_chat_query":
        scope = plan["parameters"].get("knowledge_scope") or {}
        if not scope.get("chat_id"):
            return intent, "请先查询并选择一个 RAGFlow 对话助手，再向它提问。", [], None
        query = plan["parameters"].get("query") or _knowledge_query(message)
        result = _ragflow_chat_query(
            user,
            query,
            scope,
            run_id=str(run.run_id) if run else "",
            request_id=str(execution_meta.get("command_id") or ""),
            trace_id=str(run.trace_id) if run else "",
        )
        cards = result.get("cards") or []
        payload = result.get("payload") or {}
        answer_text = str(payload.get("answer") or "").strip()
        execution_meta["knowledge_chat"] = {
            "provider": "ragflow",
            "status": result.get("status"),
            "chat_id": scope.get("chat_id"),
            "chat_name": scope.get("chat_name", ""),
            "query": query,
            "source_count": len(cards),
        }
        if result.get("status") == "not_configured":
            answer = _ragflow_setup_message(result, "对话助手问答")
        elif result.get("status") == "denied":
            answer = "RAGFlow 已连接，但当前 MCP 工具策略禁止 Agent 调用对话助手。请由智能能力管理员打开对应的只读问答工具。"
        elif result.get("status") != "ok":
            answer = "RAGFlow 对话助手暂时无法回答。本次没有写入聊天历史或业务数据，你可以稍后重试或检查 MCP 健康状态。"
        elif not answer_text:
            answer = "RAGFlow 对话助手没有返回可用回答。你可以换一种问法，或先确认该助手已经配置模型和知识库。"
        else:
            answer = answer_text
            if cards:
                answer += "\n\n引用来源已整理在下方，可点击查看详细片段。"
        return intent, answer, cards, None

    if intent in {"knowledge_datasets", "knowledge_chats", "knowledge_documents"}:
        is_dataset = intent == "knowledge_datasets"
        is_chat = intent == "knowledge_chats"
        is_document = intent == "knowledge_documents"
        if is_document and not (plan["parameters"].get("knowledge_scope") or {}).get("dataset_id"):
            return intent, "请先查询并选择一个 RAGFlow 知识库，再查看该知识库的文档目录。", [], None
        result = _ragflow_catalog_query(
            user,
            "ragflow_list_datasets" if is_dataset else "ragflow_list_chats" if is_chat else "ragflow_list_documents",
            "knowledge_dataset" if is_dataset else "knowledge_chat" if is_chat else "knowledge_document",
            "知识库" if is_dataset else "对话助手" if is_chat else "知识库文档",
            {"page": 1, "page_size": 100 if is_dataset else 30} if not is_document else {"dataset_id": plan["parameters"]["knowledge_scope"]["dataset_id"], "page": 1, "page_size": 100},
            run_id=str(run.run_id) if run else "",
            request_id=str(execution_meta.get("command_id") or ""),
            trace_id=str(run.trace_id) if run else "",
        )
        cards = result.get("cards") or []
        execution_meta["knowledge_catalog"] = {
            "provider": "ragflow",
            "catalog_type": "datasets" if is_dataset else "chats" if is_chat else "documents",
            "status": result.get("status"),
            "count": len(cards),
            "items": [
                {"id": card.get("id"), "title": card.get("title"), "kind": card.get("kind")}
                for card in cards
            ],
        }
        if result.get("status") == "not_configured":
            answer = _ragflow_setup_message(result, '知识库' if is_dataset else '对话助手' if is_chat else '文档目录')
        elif result.get("status") == "denied":
            answer = f"RAGFlow 已连接，但当前 MCP 工具策略禁止 Agent 查看{'知识库' if is_dataset else '对话助手' if is_chat else '文档'}目录。请由智能能力管理员打开对应工具的“允许 Agent 调用”。"
        elif result.get("status") != "ok":
            answer = f"RAGFlow 暂时无法返回{'知识库' if is_dataset else '对话助手' if is_chat else '文档'}目录，请检查 MCP 健康状态后重试。"
        elif cards:
            answer = f"当前 RAGFlow MCP 令牌可访问 {len(cards)} 个{'知识库' if is_dataset else '对话助手' if is_chat else '文档'}，已按目录权限整理在下方。"
        else:
            answer = f"当前 RAGFlow MCP 令牌没有返回可访问的{'知识库' if is_dataset else '对话助手' if is_chat else '文档'}。"
        return intent, answer, cards, None

    if intent == "flow_submit_request":
        if plan["policy"]["decision"] == "deny":
            execution_meta["session_state"] = "plan_ready"
            return intent, f"当前没有权限执行“{plan['parameters'].get('action_code', '流程提交')}”：{plan['policy']['reason']}。本次没有执行写入。", [], None
        draft = plan["parameters"].get("draft") or {}
        if not draft.get("id"):
            execution_meta["session_state"] = "plan_ready"
            return intent, "当前会话没有可提交的待提交草稿。请先发起耗材领用申请并完成草稿预览。", [], None
        if draft.get("status_label") and draft.get("status_label") != "待提交":
            execution_meta["session_state"] = "submitted"
            return (
                intent,
                f"耗材领用申请 {draft.get('requisition_no', '')} 已处理，当前状态：{draft.get('status_label')}。无需重复提交，请到任务中心查看后续进度。",
                [],
                None,
            )
        execution_meta["session_state"] = "submit_pending"
        card = {
            "kind": "requisition",
            "id": draft.get("id"),
            "title": draft.get("requisition_no") or "耗材领用申请",
            "status_label": draft.get("status") or "待提交",
            "purpose": "提交审批前确认",
            "target": draft.get("target") or {},
        }
        return (
            intent,
            f"你准备提交耗材领用申请 {draft.get('requisition_no', '')}。提交后会进入审批流程，并可能触发库存校验或扣减规则；当前还没有执行。\n"
            "请明确输入“确认提交耗材申请”，我才会调用提交接口。",
            [card],
            None,
        )

    if intent == "flow_submit_confirm":
        if plan["policy"]["decision"] != "allow":
            execution_meta["session_state"] = "draft_created" if plan["parameters"].get("draft") else "plan_ready"
            return intent, f"当前不能提交耗材申请：{plan['policy']['reason']}。本次没有执行写入。", [], None
        draft = plan["parameters"].get("draft") or {}
        if not draft.get("id"):
            execution_meta["session_state"] = "plan_ready"
            return intent, "当前会话没有可提交的待提交草稿，本次没有执行写入。", [], None
        try:
            submission = submit_requisition_for_agent(int(draft["id"]), user)
        except DjangoValidationError as exc:
            execution_meta["session_state"] = "draft_created"
            detail = "; ".join(str(item) for item in getattr(exc, "messages", []) if str(item)) or str(exc)
            return intent, f"耗材申请未提交：{detail}。本次没有继续执行其他写入。", [], None
        except Exception:
            execution_meta["session_state"] = "draft_created"
            return intent, "耗材申请提交未完成，请到申请单页面或任务中心确认当前状态；本次没有重复重试。", [], None
        execution_meta.update({"session_state": "submitted", "submission": submission, "draft": submission})
        card = {
            "kind": "requisition",
            "id": submission.get("id"),
            "title": submission.get("requisition_no") or "耗材领用申请",
            "status_label": submission.get("status_label") or "审批中",
            "purpose": "已提交审批",
            "target": submission.get("target") or {},
        }
        return (
            intent,
            f"耗材领用申请 {submission.get('requisition_no', '')} 已提交审批，当前状态：{submission.get('status_label', '处理中')}。"
            "后续审批进度可以在任务中心继续查看。",
            [card],
            None,
        )

    if intent == "flow_start":
        action_plan = plan["parameters"]["action_plan"]
        if plan["policy"]["decision"] == "allow":
            execution_meta["session_state"] = "collecting_form"
            return (
                intent,
                "已进入耗材领用申请填报阶段。请直接补充：耗材名称、数量，以及可选的部门和用途。\n"
                "示例：耗材：A4纸；数量：10；部门：行政部；用途：日常办公。\n"
                "当前只会生成草稿预览，不会提交审批。",
                [],
                None,
            )
        execution_meta["session_state"] = "plan_ready"
        action_authorization = plan["parameters"].get("action_authorization") or {}
        prefix = (
            "我识别到你想发起一个业务流程。"
            if action_authorization.get("allowed", True)
            else "我识别到你想发起一个业务流程，但当前动作没有可用授权。"
        )
        return (
            intent,
            _plan_answer(action_plan, prefix),
            [],
            None,
        )

    if intent == "safety_plan":
        action_plan = plan["parameters"]["action_plan"]
        execution_meta["session_state"] = "plan_ready"
        return intent, _plan_answer(action_plan, "已根据当前会话生成安全计划。"), [], None

    if intent == "flow_confirm":
        if plan["policy"]["decision"] == "deny":
            execution_meta["session_state"] = "plan_ready"
            return intent, f"当前不能进入该流程：{plan['policy']['reason']}。本次没有创建草稿或写入业务数据。", [], None
        draft_preview = plan["parameters"].get("draft_preview")
        if isinstance(draft_preview, dict) and draft_preview.get("status") == "ready":
            execution_meta["session_state"] = "draft_preview"
            return intent, "已保留当前草稿预览。若确认创建待提交草稿，请明确输入“确认保存草稿”；这一步不会提交审批或扣减库存。", [], None
        execution_meta["session_state"] = "collecting_form"
        return (
            intent,
            "已确认进入表单准备阶段。请补充：耗材名称、数量，以及可选的部门和用途。\n"
            "示例：耗材：A4纸；数量：10；部门：行政部；用途：日常办公。\n"
            "当前只会生成草稿预览，不会提交审批。",
            [],
            None,
        )

    if intent == "flow_details":
        form = plan["parameters"]["draft_form"]
        preview = _draft_preview(user, form)
        execution_meta.update({"session_state": "draft_preview", "draft_form": form, "draft_preview": preview})
        return intent, _draft_answer(preview, "已按你的信息生成耗材申请草稿预览。"), [], None

    if intent == "draft_save":
        if plan["policy"]["decision"] == "deny":
            execution_meta["session_state"] = "draft_preview"
            return intent, f"当前不能保存草稿：{plan['policy']['reason']}。本次没有写入业务数据。", [], None
        preview = plan["parameters"].get("draft_preview") or {}
        if preview.get("status") != "ready":
            execution_meta["session_state"] = "collecting_form"
            return intent, _draft_answer(preview, "当前还不能保存草稿。"), [], None
        try:
            draft = _save_draft(user, preview)
        except serializers.ValidationError as exc:
            execution_meta["session_state"] = "draft_preview"
            detail = exc.detail if hasattr(exc, "detail") else str(exc)
            return intent, f"草稿未保存：{detail}。当前不会提交审批或扣减库存。", [], None
        execution_meta.update({"session_state": "draft_created", "draft_preview": {"status": "saved", "draft": draft}, "draft": draft})
        cards = [{"kind": "draft", "id": draft["id"], "title": f"耗材领用申请草稿 {draft['requisition_no']}", "status_label": draft["status"], "target": draft["target"]}]
        return intent, f"已创建耗材领用申请草稿：{draft['requisition_no']}（{draft['status']}）。未提交审批，也未扣减库存。", cards, None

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
        "我目前可以帮你查询待办、查看个人部门归属、搜索门户应用和公告、查看 SSO 及系统能力，或发起受控的耗材领用流程。你可以直接输入“我有哪些待办”“查看我属于哪个部门”或“发起耗材领用”。",
        [],
        None,
    )


def execute_portal_assistant(run: AgentRun, user, message: str) -> AgentRun:
    """Execute a permission-scoped assistant request and persist stream events."""
    try:
        context = run.session.context if run.session and isinstance(run.session.context, dict) else {}
        plan = plan_assistant_request(message, context, user=user)
        intent = plan["intent"]
        if plan.get("planner"):
            append_event(run, "planning.intent_route", plan["planner"])
            tool_request = plan["planner"].get("tool_request") or {}
            if tool_request.get("accepted"):
                append_event(run, "tool.authorized", tool_request)
        append_event(run, "plan.created", plan)
        append_event(run, "policy.evaluated", plan["policy"])
        if plan["policy"]["decision"] in {"preview_only", "deny"}:
            append_event(run, "policy.blocked", {"intent": intent, "reason": plan["policy"]["reason"]})
        tool_calls = []
        tool_batch_started = time.perf_counter()
        for step in plan.get("steps", []):
            call_id = f"{run.run_id}:{len(tool_calls) + 1}"
            record = {
                "call_id": call_id,
                "tool": step["tool"],
                "intent": intent,
                "status": "started",
                "input": step.get("input", {}),
            }
            tool_calls.append(record)
            append_event(run, "tool.call", record)

        execution_meta: dict[str, Any] = {"command_id": run.request_id or str(run.run_id)}
        try:
            intent, answer, cards, task_tab = _execute_intent(user, message, plan, execution_meta, run=run)
        except Exception as exc:
            duration_ms = round((time.perf_counter() - tool_batch_started) * 1000)
            for record in tool_calls:
                record.update({"status": "failed", "duration_ms": duration_ms, "error_code": "ASSISTANT_TOOL_FAILED"})
                append_event(run, "tool.result", {**record, "error_message": str(exc)[:256]})
            execution_meta["tool_calls"] = tool_calls
            raise
        duration_ms = round((time.perf_counter() - tool_batch_started) * 1000)
        for record in tool_calls:
            tool_status = "completed"
            upstream_status = ""
            if record["tool"].startswith("ragflow_"):
                knowledge_meta = (
                    execution_meta.get("knowledge")
                    or execution_meta.get("knowledge_catalog")
                    or execution_meta.get("knowledge_document_preview")
                    or execution_meta.get("knowledge_chat")
                    or {}
                )
                upstream_status = str(knowledge_meta.get("status") or "")
                if upstream_status == "denied":
                    tool_status = "denied"
                elif upstream_status and upstream_status != "ok":
                    tool_status = "failed"
            record.update({"status": tool_status, "duration_ms": duration_ms, "card_count": len(cards)})
            if upstream_status:
                record["upstream_status"] = upstream_status
            if task_tab and record["tool"] == "dms_task_center_list":
                record["tab"] = task_tab
            append_event(run, "tool.result", record)
        execution_meta["tool_calls"] = tool_calls
        answer_synthesis = {"status": "disabled"}
        if plan["policy"]["decision"] == "allow" and (intent in READ_ONLY_INTENTS or intent == "help" or intent == "process_action_execute") and intent != "navigation":
            answer_synthesis = synthesize_assistant_answer(message, answer, cards, plan, context)
            if answer_synthesis.get("status") == "ok" and answer_synthesis.get("answer"):
                answer = answer_synthesis["answer"]
                append_event(
                    run,
                    "output.model",
                    {
                        "provider": answer_synthesis.get("provider"),
                        "model": answer_synthesis.get("model"),
                        "fallback_used": answer_synthesis.get("fallback_used", False),
                    },
                )
        if run.session:
            session_context = dict(run.session.context or {})
            recent = list(session_context.get("recent_requests") or [])
            recent.append({"message": message[:2000], "intent": intent, "risk_level": plan["policy"]["risk_level"]})
            session_context["last_request"] = {
                "message": message[:2000],
                "intent": intent,
                "action_plan": plan["parameters"].get("action_plan"),
            }
            session_context.update(execution_meta)
            session_context["recent_requests"] = recent[-6:]
            run.session.context = session_context
            run.session.save(update_fields=["context", "last_activity_at", "update_datetime"])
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
                "action_plan": plan["parameters"].get("action_plan") if intent in {"flow_start", "safety_plan"} else None,
                "draft_preview": execution_meta.get("draft_preview"),
                "draft": execution_meta.get("draft"),
                "capability_probe": execution_meta.get("capability_probe"),
                "submission": execution_meta.get("submission"),
                "action_execution": execution_meta.get("action_execution"),
                "pending_action": execution_meta.get("pending_action"),
                "command_id": execution_meta.get("command_id"),
                "session_state": execution_meta.get("session_state"),
                "action_authorization": plan["parameters"].get("action_authorization"),
                "execution": execution_meta,
                "answer_source": "model" if answer_synthesis.get("status") == "ok" else "deterministic",
                "answer_synthesis": {
                    key: answer_synthesis.get(key)
                    for key in ("status", "provider", "model", "fallback_used")
                    if key in answer_synthesis
                },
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
