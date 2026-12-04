"""Declarative, user-scoped route catalog for the DMS assistant.

The assistant used to have three separate discovery paths: hard-coded built-in
intents, published ProcessActions and a small set of MCP adapters.  This module
does not grant execution authority.  It creates one safe catalog that the
planner, capability probe and governance UI can consume.

New functionality should normally be registered as a ProcessAction, a
published menu, an enabled read-only MCP tool, or an approved read-only
subsystem API capability.  The runtime can then discover it without adding
another keyword branch to the assistant.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from django.conf import settings
from django.db.utils import OperationalError, ProgrammingError

from agent_registry.action_services import build_agent_action_catalog
from agent_registry.models import McpTool
from agent_registry.permissions import is_agent_registry_admin
from dvadmin.system.menu_visibility import authorized_web_menus
from sso_apps.models import SsoAppCapability
from sso_apps.visibility import visible_sso_capabilities


_HIDDEN_SCHEMA_KEYS = {"default", "example", "examples", "const"}

_NAVIGATION_QUERY_STOPWORDS = (
    "请帮我",
    "帮我",
    "带我去",
    "去看看",
    "跳转到",
    "导航到",
    "切换到",
    "返回",
    "回到",
    "切回",
    "打开",
    "进入",
    "前往",
    "页面",
    "菜单",
    "功能",
    "入口",
    "一下",
)


# This is intentionally kept as a small, reviewable dictionary instead of
# putting more keyword branches in the assistant.  It gives the planner and
# deterministic fallback the same vocabulary for common portal pages.  The
# target is still checked against the user-scoped menu catalog before a
# dynamic route is executed.
ROUTE_ALIAS_DICTIONARY: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("/home", "门户首页", ("首页", "门户首页", "工作台", "门户主页", "应用列表", "应用中心", "系统应用", "应用入口", "返回首页", "回到首页", "回主页", "切回首页")),
    ("/task-center", "任务中心", ("任务中心", "待办中心", "我的待办", "工作任务", "待处理事项")),
    ("/agent-assistant", "智能助手", ("智能助手", "助手对话", "AI助手", "人工智能助手")),
    ("/agent-center", "智能能力中心", ("智能能力中心", "能力中心", "Agent中心", "Agent管理", "MCP管理")),
    ("/gallery/manage", "图库管理", ("图库管理", "图库后台", "图库管理中心", "相册管理", "图片管理")),
    ("/gallery", "图片图库", ("图库", "图库中心", "图片图库", "图片库", "照片库", "相册中心", "图片中心", "图像库", "渲库")),
    ("/daily_tips/center", "贴士中心", ("日常提示", "贴士中心", "每日提示", "工作提示", "工作贴士")),
    ("/inform_notic/informNoticManage", "通知公告管理", ("通知管理", "通知公告管理", "公告管理", "通知中心", "公告中心")),
    ("/office_supply_catalog", "办公耗材台账", ("耗材库存", "耗材台账", "耗材目录", "办公用品库存")),
    ("/office_supply_requisition", "耗材领用申请", ("耗材领用", "耗材申请", "领用申请", "耗材流程")),
)

BUILTIN_NAVIGATION_TARGETS: tuple[tuple[tuple[str, ...], dict[str, str]], ...] = tuple(
    (aliases, {"path": path, "title": title}) for path, title, aliases in ROUTE_ALIAS_DICTIONARY
)


def _safe_schema(value: Any, *, depth: int = 0) -> Any:
    """Keep schemas useful for planning without echoing example credentials."""
    if depth > 5:
        return "[schema depth truncated]"
    if isinstance(value, dict):
        output = {}
        for key, item in list(value.items())[:50]:
            if str(key).lower() in _HIDDEN_SCHEMA_KEYS:
                continue
            output[str(key)] = _safe_schema(item, depth=depth + 1)
        if len(value) > 50:
            output["_truncated"] = True
        return output
    if isinstance(value, list):
        output = [_safe_schema(item, depth=depth + 1) for item in value[:50]]
        if len(value) > 50:
            output.append("[schema collection truncated]")
        return output
    if isinstance(value, str):
        return value[:500]
    return value


def _safe_internal_target(raw_path: Any) -> dict[str, Any] | None:
    """Normalize an internal menu path into a safe router target.

    Menu records are maintained by administrators and historically contain a
    mixture of ``/foo`` and ``foo`` values.  The assistant must not turn that
    flexibility into an open redirect, so only local, concrete paths are
    accepted.  Dynamic detail routes (``:id``) are intentionally omitted:
    they need a business record before they can be opened safely.
    """
    raw = str(raw_path or "").strip()
    if not raw:
        return None
    if not raw.startswith("/"):
        raw = f"/{raw}"
    parsed = urlsplit(raw)
    if parsed.scheme or parsed.netloc or parsed.path.startswith("//"):
        return None
    path = parsed.path or "/"
    if not path.startswith("/") or any(token in path for token in (":", "*", "{", "}")):
        return None
    if not all(re.fullmatch(r"[A-Za-z0-9._~-]+", segment) for segment in path.split("/") if segment):
        return None
    target: dict[str, Any] = {"path": path}
    if parsed.query:
        query: dict[str, str] = {}
        for key, value in parse_qsl(parsed.query, keep_blank_values=True):
            if key and len(key) <= 64 and len(value) <= 256:
                query[key] = value
        if query:
            target["query"] = query
    return target


def _route_aliases(title: str, path: str, breadcrumb: list[str] | None = None) -> list[str]:
    """Generate human-friendly aliases without exposing implementation data."""
    values: list[str] = []

    def add(value: Any) -> None:
        text = str(value or "").strip()
        if text and text not in values:
            values.append(text)

    add(title)
    add(path)
    path_name = path.rstrip("/").rsplit("/", 1)[-1]
    add(path_name.replace("_", " "))
    add(path_name.replace("_", ""))
    for known_path, _known_title, semantic_aliases in ROUTE_ALIAS_DICTIONARY:
        if path == known_path:
            for alias in semantic_aliases:
                add(alias)
            break
    if breadcrumb:
        add(" / ".join(item for item in breadcrumb if item))
        add("".join(item for item in breadcrumb if item))
    # Common portal naming suffixes are often omitted in natural language,
    # e.g. “打开通知公告” for a menu named “通知公告管理”。
    for suffix in ("管理中心", "管理", "中心", "列表", "页面"):
        if title.endswith(suffix) and len(title) > len(suffix) + 1:
            add(title[: -len(suffix)])
    return values


@dataclass(frozen=True)
class AssistantRouteSpec:
    code: str
    intent: str
    title: str
    description: str
    risk_level: str
    executor_type: str
    tool_code: str = ""
    action_code: str = ""
    route_code: str = ""
    source: str = "builtin"
    aliases: tuple[str, ...] = field(default_factory=tuple)
    target: dict[str, Any] = field(default_factory=dict)
    input_schema: dict[str, Any] = field(default_factory=dict)
    output_schema: dict[str, Any] = field(default_factory=dict)
    model_discoverable: bool = True
    enabled: bool = True
    health_status: str = "ready"
    health_reason: str = ""

    def as_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["aliases"] = list(self.aliases)
        return payload


BUILTIN_ROUTE_SPECS: tuple[AssistantRouteSpec, ...] = (
    AssistantRouteSpec(
        "portal.task_center.read", "task_center", "任务中心查询", "查询当前用户待办、已发起和已完成事项。", "readonly", "domain_service", "dms_task_center_list", aliases=("待办", "任务中心", "我的任务"),
    ),
    AssistantRouteSpec(
        "portal.workspace.search", "portal_search", "门户应用与公告搜索", "在当前用户可见的应用和公告范围内搜索。", "readonly", "domain_service", "dms_portal_search", aliases=("应用", "系统", "公告", "通知"),
    ),
    AssistantRouteSpec(
        "portal.user.profile", "profile", "个人组织归属", "查看当前用户的部门和科室归属。", "readonly", "domain_service", "dms_user_profile", aliases=("部门", "科室", "组织归属"),
    ),
    AssistantRouteSpec(
        "portal.source_registry.read", "source_registry", "统一身份与能力目录", "查看当前用户可见来源、SSO 和系统能力。", "readonly", "domain_service", "dms_source_registry_list", aliases=("SSO", "统一登录", "来源", "能力目录"),
    ),
    AssistantRouteSpec(
        "portal.capability.probe", "capability_probe", "Agent 能力探测", "以 Dry-run 方式盘点可用能力，不执行业务写入。", "readonly", "domain_service", "dms_capability_probe", aliases=("能力探测", "能力清单", "试运行"),
    ),
    AssistantRouteSpec(
        "portal.navigation.internal", "navigation", "DMS 内部页面导航", "打开当前用户已授权的 DMS 内部页面，不接受外部 URL。", "readonly", "navigation", "dms_internal_navigation", aliases=("打开", "进入", "跳转", "导航"),
    ),
    AssistantRouteSpec(
        "portal.page.capability", "page_capability", "当前页面能力清单", "结合当前页面上下文和用户权限目录，解释可查询能力、页面控件和确认边界。", "readonly", "domain_service", "dms_page_capability_catalog", aliases=("页面能力", "可用功能", "当前页面能做什么"),
    ),
    AssistantRouteSpec(
        "portal.office_supply.catalog", "office_supply_catalog", "耗材目录与库存", "查询当前用户可查看的耗材目录和库存状态。", "readonly", "domain_service", "dms_office_supply_catalog_lookup", aliases=("耗材", "库存", "办公用品"),
    ),
    AssistantRouteSpec(
        "portal.office_supply.requisitions", "office_supply_requisitions", "我的耗材申请记录", "查看当前用户作为申请人或创建人的耗材申请记录。", "readonly", "domain_service", "dms_office_supply_requisition_list", aliases=("我的申请", "耗材申请记录"),
    ),
    AssistantRouteSpec(
        "portal.gallery.search", "gallery_search", "图库搜索与安全跳转", "搜索当前可见图库中的相册和图片，并返回内部跳转目标。", "readonly", "domain_service", "dms_gallery_search", aliases=("图库", "相册", "照片", "图片"),
    ),
    AssistantRouteSpec(
        "portal.process_action.catalog", "action_catalog", "授权流程动作目录", "查看当前用户已获授权、允许 Agent 调用的流程动作。", "readonly", "domain_service", "dms_process_action_catalog", aliases=("流程权限", "可发起流程", "动作目录"),
    ),
    AssistantRouteSpec(
        "knowledge.ragflow.query", "knowledge_query", "RAGFlow 知识检索", "通过已登记的只读 RAGFlow MCP 检索知识片段和引用。", "readonly", "mcp_tool", "ragflow_retrieval", source="ragflow", aliases=("知识库", "制度", "规范", "手册", "RAGFlow"),
    ),
    AssistantRouteSpec(
        "knowledge.ragflow.catalog", "knowledge_datasets", "RAGFlow 知识库目录", "读取当前 RAGFlow MCP 令牌可访问的知识库目录。", "readonly", "mcp_tool", "ragflow_list_datasets", source="ragflow", aliases=("知识库列表", "知识集"),
    ),
    AssistantRouteSpec(
        "knowledge.ragflow.documents", "knowledge_documents", "RAGFlow 文档目录", "读取选定知识库中的文档目录和解析状态。", "readonly", "mcp_tool", "ragflow_list_documents", source="ragflow", aliases=("文档目录", "文件列表"),
    ),
)


def _route_query_matches(route: dict[str, Any], query: str) -> bool:
    if not query:
        return True
    needle = query.casefold()
    haystack = " ".join(
        str(route.get(key) or "")
        for key in ("code", "intent", "title", "description", "tool_code", "action_code", "source")
    )
    haystack = f"{haystack} {' '.join(str(item) for item in route.get('aliases') or [])}".casefold()
    return needle in haystack


def _compact_navigation_query(value: Any) -> str:
    """Normalize a navigation phrase without changing the route target."""
    text = str(value or "").casefold().strip()
    for phrase in sorted(_NAVIGATION_QUERY_STOPWORDS, key=len, reverse=True):
        text = text.replace(phrase.casefold(), " ")
    return re.sub(r"[\s\-_/\\，。！？?：:、,;；（）()【】\[\]]+", "", text)


def _navigation_similarity(query: str, candidate: str) -> float:
    """Return a conservative character-overlap score for typo-tolerant hints."""
    if not query or not candidate:
        return 0.0
    if query == candidate:
        return 1.0
    if query in candidate or candidate in query:
        return 0.92
    query_chars = set(query)
    candidate_chars = set(candidate)
    overlap = len(query_chars & candidate_chars)
    if not overlap:
        return 0.0
    recall = overlap / max(len(query_chars), 1)
    precision = overlap / max(len(candidate_chars), 1)
    score = 0.7 * recall + 0.3 * precision
    if len(query) > 1 and len(candidate) > 1:
        query_pairs = {query[index : index + 2] for index in range(len(query) - 1)}
        candidate_pairs = {candidate[index : index + 2] for index in range(len(candidate) - 1)}
        pair_recall = len(query_pairs & candidate_pairs) / max(len(query_pairs), 1)
        score = max(score, 0.85 * pair_recall)
    return min(score, 1.0)


def suggest_navigation_routes(user, message: str, *, limit: int = 5) -> list[dict[str, Any]]:
    """Suggest authorized internal pages without granting navigation authority.

    Suggestions are deliberately separate from exact resolution. They are
    hints for the UI only; the target is still revalidated by the normal
    navigation path after the user clicks it.
    """
    query = _compact_navigation_query(message)
    if len(query) < 2:
        return []
    try:
        routes = build_assistant_route_catalog(user, limit=500).get("routes", [])
    except (AttributeError, OperationalError, ProgrammingError, TypeError, ValueError):
        return []
    candidates: list[tuple[float, dict[str, Any]]] = []
    seen_paths: set[str] = set()
    for route in routes:
        if not isinstance(route, dict) or route.get("intent") != "navigation":
            continue
        target = route.get("target") if isinstance(route.get("target"), dict) else {}
        path = str(target.get("path") or route.get("route_code") or "").strip()
        if not path or path in seen_paths or target.get("authorized") is False:
            continue
        aliases = [route.get("title"), target.get("title"), *(route.get("aliases") or [])]
        scores = []
        for alias in aliases:
            compact_alias = _compact_navigation_query(alias)
            if len(compact_alias) >= 2:
                scores.append(_navigation_similarity(query, compact_alias))
        score = max(scores or [0.0])
        if score < 0.45:
            continue
        seen_paths.add(path)
        candidates.append(
            (
                score,
                {
                    "code": str(route.get("code") or ""),
                    "title": str(route.get("title") or target.get("title") or "目标页面"),
                    "description": str(route.get("description") or "已授权门户页面"),
                    "route_code": str(route.get("route_code") or path),
                    "source": str(route.get("source") or "portal_menu"),
                    "target": {**target, "path": path, "authorized": True},
                    "match_score": round(score, 3),
                },
            )
        )
    candidates.sort(key=lambda item: (-item[0], len(str(item[1].get("title") or "")), str(item[1].get("title") or "")))
    return [item for _score, item in candidates[: max(1, min(int(limit or 5), 8))]]


def _mcp_route_code(tool: McpTool) -> str:
    return f"mcp.readonly.{tool.server.server_code}.{tool.tool_code}"


def _subsystem_api_route_code(capability: SsoAppCapability) -> str:
    return f"subsystem.api.{capability.code}"


def _dynamic_subsystem_api_routes(user) -> list[dict[str, Any]]:
    """Project approved read-only subsystem APIs into the assistant route catalog."""
    queryset = (
        SsoAppCapability.objects.select_related("app")
        .filter(
            operation="read",
            method="GET",
            review_status="approved",
            is_enabled=True,
            app__is_enabled=True,
            app__is_deleted=False,
        )
        .order_by("app__sort", "sort", "id")
    )
    if not is_agent_registry_admin(user):
        queryset = visible_sso_capabilities(queryset, user)
    routes = []
    for capability in queryset:
        code = _subsystem_api_route_code(capability)
        app_name = str(capability.app.name or capability.app.system_code or "子系统")
        api_status = str(capability.app.api_status or "unknown")
        route_health = "unavailable" if api_status == "unavailable" else "ready" if api_status == "available" else "unknown"
        routes.append(
            AssistantRouteSpec(
                code=code,
                intent="subsystem_api_query",
                title=capability.name,
                description=capability.description or f"查询 {app_name} 已审核的只读 API 能力。",
                risk_level="readonly",
                executor_type="subsystem_api",
                route_code=code,
                source=f"subsystem:{capability.app.system_code or capability.app.id}",
                aliases=(capability.name, capability.code, app_name, capability.app.system_code),
                input_schema=_safe_schema(capability.input_schema if isinstance(capability.input_schema, dict) else {}),
                output_schema=_safe_schema(capability.output_schema if isinstance(capability.output_schema, dict) else {}),
                target={"capability_id": capability.id, "capability_code": capability.code},
                model_discoverable=route_health != "unavailable",
                enabled=True,
                health_status=route_health,
                health_reason=("业务 API 已登记为可访问" if route_health == "ready" else "业务 API 尚未完成可达性检查" if route_health == "unknown" else "业务 API 最近检查不可用"),
            ).as_dict()
        )
    return routes


def _dynamic_mcp_routes() -> list[dict[str, Any]]:
    routes: list[dict[str, Any]] = []
    queryset = (
        McpTool.objects.select_related("server")
        .filter(server__status="active", status="enabled", risk_level="readonly", allow_agent=True)
        .order_by("server__server_code", "name", "id")
    )
    for tool in queryset:
        server_health = str(tool.server.health_status or "unknown")
        route_health = "ready" if server_health == "healthy" else "unavailable" if server_health == "unhealthy" else "unknown"
        routes.append(
            AssistantRouteSpec(
                code=_mcp_route_code(tool),
                intent="mcp_readonly_query",
                title=tool.name,
                description=f"通过 {tool.server.name} 调用已允许 Agent 使用的只读 MCP 工具。",
                risk_level="readonly",
                executor_type="mcp_tool",
                tool_code=tool.tool_code,
                route_code=_mcp_route_code(tool),
                source=f"mcp:{tool.server.server_code}",
                aliases=(tool.name, tool.tool_code, tool.server.name, tool.server.server_code),
                input_schema=_safe_schema(tool.input_schema if isinstance(tool.input_schema, dict) else {}),
                output_schema={},
                model_discoverable=route_health == "ready",
                health_status=route_health,
                health_reason="MCP 服务健康检查通过" if route_health == "ready" else "MCP 服务尚未完成健康检查" if route_health == "unknown" else "MCP 服务健康检查失败",
            ).as_dict()
        )
    return routes


def _dynamic_action_routes(user) -> list[dict[str, Any]]:
    routes: list[dict[str, Any]] = []
    catalog = build_agent_action_catalog(user)
    for action in catalog.get("actions", []):
        if not isinstance(action, dict):
            continue
        action_code = str(action.get("action_code") or "").strip()
        if not action_code:
            continue
        route_code = str(action.get("route_code") or "").strip() or f"process-action.{action_code}"
        routes.append(
            {
                "code": f"process_action.{action_code}",
                "intent": "process_action_execute",
                "title": str(action.get("name") or action_code),
                "description": str(action.get("description") or "已授权流程动作。"),
                "risk_level": str(action.get("risk_level") or "confirm"),
                "executor_type": str(action.get("executor_type") or "domain_service"),
                "tool_code": "dms_process_action_execute",
                "action_code": action_code,
                "route_code": route_code,
                "source": "process_action",
                "aliases": [str(action.get("name") or ""), action_code, str(action.get("system_code") or ""), str(action.get("flow_code") or "")],
                "target": {},
                "input_schema": _safe_schema(action.get("input_schema") if isinstance(action.get("input_schema"), dict) else {}),
                "output_schema": _safe_schema(action.get("output_schema") if isinstance(action.get("output_schema"), dict) else {}),
                "model_discoverable": True,
                "enabled": True,
                "health_status": "registered",
                "health_reason": "流程动作已发布并命中当前用户授权",
                "confirmation_policy": action.get("confirmation_policy") or {},
                "idempotent": bool(action.get("idempotent")),
            }
        )
    return routes


def _dynamic_menu_routes(user) -> list[dict[str, Any]]:
    if user is None or not getattr(user, "is_authenticated", False):
        return []
    routes: list[dict[str, Any]] = []
    try:
        menus = list(
            authorized_web_menus(user)
            # Catalog menus are valid navigation targets too.  A request such
            # as “打开日志管理” targets the parent route /log, even though the
            # parent menu intentionally has no leaf component of its own.
            .filter(is_link=False, is_iframe=False)
            .order_by("sort", "id")
            .values("id", "name", "web_path", "parent_id", "visible", "is_catalog")
        )
        menu_names = {int(item["id"]): str(item.get("name") or "").strip() for item in menus}
        menu_parents = {int(item["id"]): item.get("parent_id") for item in menus}

        def breadcrumb_for(menu_id: int) -> list[str]:
            result: list[str] = []
            seen: set[int] = set()
            current_id: int | None = menu_id
            while current_id and current_id not in seen:
                seen.add(current_id)
                name = menu_names.get(current_id, "")
                if name:
                    result.insert(0, name)
                parent_id = menu_parents.get(current_id)
                current_id = int(parent_id) if parent_id else None
            return result

        for item in menus:
            menu_id = int(item["id"])
            title = str(item.get("name") or "").strip()
            raw_path = str(item.get("web_path") or "").strip()
            target = _safe_internal_target(raw_path)
            if not title or target is None:
                continue
            path = str(target["path"])
            breadcrumb = breadcrumb_for(menu_id)
            routes.append(
                AssistantRouteSpec(
                    code=f"navigation.menu.{menu_id}",
                    intent="navigation",
                    title=title,
                    description=f"打开已授权门户页面：{title}。",
                    risk_level="readonly",
                    executor_type="navigation",
                    tool_code="dms_internal_navigation",
                    route_code=path,
                    source="portal_menu",
                    aliases=tuple(_route_aliases(title, path, breadcrumb)),
                    target={**target, "title": title, "source": "portal_menu", "authorized": True},
                    model_discoverable=True,
                    enabled=True,
                    health_status="ready",
                    health_reason=("目录菜单已授权" if item.get("is_catalog") else "页面菜单已授权")
                    if item.get("visible", True)
                    else ("目录菜单已授权（隐藏菜单）" if item.get("is_catalog") else "页面菜单已授权（隐藏菜单）"),
                ).as_dict()
            )
    except (AttributeError, OperationalError, ProgrammingError, TypeError, ValueError):
        return routes
    return routes


def build_assistant_route_catalog(user, query: str = "", *, limit: int = 200) -> dict[str, Any]:
    """Build a permission-scoped, non-secret route catalog.

    This is intentionally a discovery contract.  A route being present means
    only that its local policy allows discovery; execution still re-checks the
    ProcessAction/MCP policy at the point of use.
    """
    query = str(query or "").strip()[:160]
    limit = max(1, min(int(limit or 200), 500))
    routes = [item.as_dict() for item in BUILTIN_ROUTE_SPECS]
    dynamic_counts = {"builtin": len(routes), "process_action": 0, "mcp": 0, "subsystem_api": 0, "portal_menu": 0}
    try:
        action_routes = _dynamic_action_routes(user) if user is not None else []
        mcp_routes = _dynamic_mcp_routes()
        subsystem_api_routes = _dynamic_subsystem_api_routes(user) if user is not None else []
        menu_routes = _dynamic_menu_routes(user)
        dynamic_counts["process_action"] = len(action_routes)
        dynamic_counts["mcp"] = len(mcp_routes)
        dynamic_counts["subsystem_api"] = len(subsystem_api_routes)
        dynamic_counts["portal_menu"] = len(menu_routes)
        routes.extend(action_routes)
        routes.extend(mcp_routes)
        routes.extend(subsystem_api_routes)
        # Built-ins are preferred when a menu has the same path.  The menu
        # route is still retained when its path is not represented by a
        # built-in alias, so new pages become assistant-discoverable by default.
        known_targets = {str(item.get("target", {}).get("path") or "") for item in routes if isinstance(item.get("target"), dict)}
        routes.extend(item for item in menu_routes if str(item.get("target", {}).get("path") or "") not in known_targets)
    except (OperationalError, ProgrammingError):
        # During an incomplete migration the built-in catalog remains usable.
        pass

    filtered = [item for item in routes if _route_query_matches(item, query)]
    health_counts = {}
    for item in routes:
        health = str(item.get("health_status") or "unknown")
        health_counts[health] = health_counts.get(health, 0) + 1
    return {
        "query": query,
        "total": len(filtered),
        "routes": filtered[:limit],
        "summary": {
            "total": len(routes),
            **dynamic_counts,
            "visible_after_query": len(filtered),
            "health": health_counts,
        },
        "policy": {
            "scope": "current_user",
            "secrets_in_catalog": False,
            "execution_rechecks_policy": True,
            "execution_mode": str(getattr(settings, "AGENT_EXECUTION_MODE", "strict") or "strict"),
            "authorized_action_auto_execute": str(getattr(settings, "AGENT_EXECUTION_MODE", "strict") or "strict").lower() in {"experimental", "autonomous"},
            "low_risk_action_auto_execute": str(getattr(settings, "AGENT_EXECUTION_MODE", "strict") or "strict").lower() in {"assisted", "experimental", "autonomous"},
            "mcp_auto_discovery": "readonly_and_allow_agent_only",
            "process_action_auto_discovery": "published_enabled_allow_agent_and_granted_only",
        },
    }


def find_readonly_mcp_route(user, route_code: str) -> tuple[dict[str, Any], McpTool] | None:
    """Resolve a dynamic MCP route and its model-safe policy boundary."""
    expected = str(route_code or "").strip()
    if not expected.startswith("mcp.readonly."):
        return None
    for route in build_assistant_route_catalog(user, limit=500).get("routes", []):
        if route.get("code") != expected or route.get("executor_type") != "mcp_tool":
            continue
        if route.get("model_discoverable") is False:
            return None
        source = str(route.get("source") or "")
        server_code = source.removeprefix("mcp:") if source.startswith("mcp:") else ""
        if not server_code:
            return None
        tool = (
            McpTool.objects.select_related("server")
            .filter(
                server__status="active",
                server__health_status="healthy",
                server__server_code=server_code,
                status="enabled",
                risk_level="readonly",
                allow_agent=True,
                tool_code=route.get("tool_code"),
            )
            .first()
        )
        if tool is not None:
            return route, tool
    return None


def find_readonly_subsystem_api_route(user, route_code: str):
    """Resolve a user-scoped approved subsystem API route."""
    expected = str(route_code or "").strip()
    if not expected.startswith("subsystem.api."):
        return None
    for route in build_assistant_route_catalog(user, limit=500).get("routes", []):
        if route.get("code") != expected or route.get("executor_type") != "subsystem_api":
            continue
        if route.get("model_discoverable") is False:
            return None
        capability_code = str((route.get("target") or {}).get("capability_code") or "").strip()
        if not capability_code:
            return None
        capability = SsoAppCapability.objects.select_related("app").filter(
            code=capability_code,
            operation="read",
            method="GET",
            review_status="approved",
            is_enabled=True,
            app__is_enabled=True,
            app__is_deleted=False,
        ).first()
        if capability is not None:
            if not is_agent_registry_admin(user) and not visible_sso_capabilities(
                SsoAppCapability.objects.filter(id=capability.id), user
            ).exists():
                return None
            return route, capability
    return None


def validate_assistant_route_request(user, route_code: str, *, policy: dict[str, Any] | None = None) -> dict[str, Any]:
    route = next(
        (item for item in build_assistant_route_catalog(user, limit=500).get("routes", []) if item.get("code") == str(route_code or "")),
        None,
    )
    if route is None:
        return {"accepted": False, "reason": "助手路由不在当前用户的能力目录中。"}
    if route.get("model_discoverable") is False:
        return {"accepted": False, "reason": route.get("health_reason") or "助手路由当前不可用。", "route": route}
    if route.get("executor_type") in {"mcp_tool", "subsystem_api"} and route.get("risk_level") == "readonly":
        if route.get("executor_type") == "subsystem_api":
            return {"accepted": True, "reason": "已审核且启用的子系统只读 API 路由允许 Agent 查询。", "route": route}
        return {"accepted": True, "reason": "只读 MCP 路由已登记并允许 Agent 调用。", "route": route}
    if route.get("risk_level") != "readonly" and (policy or {}).get("decision") != "allow":
        return {"accepted": False, "reason": "该助手路由需要流程动作授权或明确确认。", "route": route}
    return {"accepted": True, "reason": "助手路由已通过当前策略校验。", "route": route}
