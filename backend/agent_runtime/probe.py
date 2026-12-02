"""Deterministic Agent capability discovery and dry-run simulation.

The probe deliberately describes what the runtime *could* do without invoking
business write tools or making open-world network calls.  It is the first
integration point for the four Agent layers:

* perception: permission-scoped DMS/MCP signals;
* signal purification: normalization, deduplication and policy filtering;
* memory: short-lived AgentSession context only;
* planning: deterministic intent and tool-plan construction.

The result is suitable for the portal UI today and can later be exposed as an
MCP read-only tool without leaking endpoints, credentials or upstream payloads.
"""

from __future__ import annotations

from typing import Any

from django.db.utils import OperationalError, ProgrammingError

from agent_registry.models import AgentDefinition, McpServer, McpTool
from integration_core.source_registry import build_source_registry

from .route_registry import build_assistant_route_catalog


LAYER_DEFINITIONS = {
    "perception": {"label": "感知模块", "description": "接收门户、任务、统一身份和 MCP 信号"},
    "signal_purification": {"label": "信号提纯", "description": "做权限过滤、标准化、去重和风险分级"},
    "memory": {"label": "记忆模块", "description": "保留会话状态、草稿快照和可审计上下文"},
    "planning": {"label": "规划模块", "description": "将意图拆成可观察、可回放的业务步骤"},
}

STATUS_LABELS = {
    "available": "已可用",
    "guarded": "受控可用",
    "planned": "规划中",
    "blocked": "当前阻断",
}


def _capability(
    code: str,
    layer: str,
    name: str,
    status: str,
    risk_level: str,
    interface: str,
    source: str,
    description: str,
    next_step: str,
    **extra: Any,
) -> dict[str, Any]:
    return {
        "code": code,
        "layer": layer,
        "layer_label": LAYER_DEFINITIONS[layer]["label"],
        "name": name,
        "status": status,
        "status_label": STATUS_LABELS[status],
        "risk_level": risk_level,
        "interface": interface,
        "source": source,
        "description": description,
        "next_step": next_step,
        **extra,
    }


def _registered_capabilities() -> list[dict[str, Any]]:
    """Return non-sensitive registry observations, never endpoint URLs."""
    capabilities: list[dict[str, Any]] = []
    try:
        agents = list(
            AgentDefinition.objects.filter(status="published", is_enabled=True).values(
                "code", "name", "scene", "route_code", "provider", "stream_protocol"
            )
        )
        for agent in agents:
            capabilities.append(
                _capability(
                    f"agent.{agent['code']}",
                    "planning",
                    agent["name"],
                    "available",
                    "readonly",
                    "agent_runtime",
                    "Agent Registry",
                    f"已发布 Agent，场景：{agent['scene']}，流式协议：{agent['stream_protocol']}。",
                    "由规划路由根据业务意图选择",
                    route_code=agent["route_code"],
                    provider=agent["provider"],
                )
            )

        servers = list(McpServer.objects.filter(status="active").prefetch_related("tools"))
        for server in servers:
            enabled_tools = [tool for tool in server.tools.all() if tool.status == "enabled"]
            capabilities.append(
                _capability(
                    f"mcp.{server.server_code}",
                    "perception",
                    server.name,
                    "available" if server.health_status == "healthy" else "guarded",
                    "readonly" if all(tool.risk_level == "readonly" for tool in enabled_tools) else "guarded",
                    "mcp",
                    "MCP Registry",
                    f"已登记 MCP 服务，当前可见工具 {len(enabled_tools)} 个；探测不会连接其外部地址。",
                    "先为工具补充 schema、健康检查和用户权限映射",
                    server_code=server.server_code,
                    transport=server.transport,
                    tool_count=len(enabled_tools),
                )
            )
    except (OperationalError, ProgrammingError):
        # A partially migrated environment should still be able to explain the
        # built-in DMS capabilities. The runtime itself remains observable.
        return capabilities
    return capabilities


def build_capability_probe(user, query: str = "", context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build a user-scoped capability inventory without executing tools."""
    context = context if isinstance(context, dict) else {}
    source_payload = build_source_registry(user)
    sources = source_payload.get("sources", []) if isinstance(source_payload, dict) else []
    ready_sources = sum(
        1
        for source in sources
        if isinstance(source, dict)
        and any(
            isinstance(capability, dict) and capability.get("status") == "ready"
            for capability in source.get("capabilities", [])
        )
    )
    route_catalog = build_assistant_route_catalog(user, query=query, limit=200)
    route_summary = route_catalog.get("summary") if isinstance(route_catalog, dict) else {}

    capabilities = [
        _capability(
            "portal.search",
            "perception",
            "门户应用与公告搜索",
            "available",
            "readonly",
            "mcp:dms_portal_search",
            "DMS Workspace",
            "按当前用户菜单和数据权限搜索应用、公告，不返回未授权入口。",
            "补充排序、分页和搜索命中解释",
        ),
        _capability(
            "task.center",
            "perception",
            "任务中心查询",
            "available",
            "readonly",
            "mcp:dms_task_center_list",
            "DMS Task Center",
            "读取待办、我发起和已完成事项，处理动作仍留在任务中心。",
            "对接更多业务系统的统一任务适配器",
        ),
        _capability(
            "office_supply.catalog",
            "perception",
            "耗材目录与库存只读查询",
            "available",
            "readonly",
            "mcp:dms_office_supply_catalog_lookup",
            "Office Supply",
            "按名称、品牌或规格查询在用耗材，返回库存数量、单位和低库存状态。",
            "增加分页、更新时间和数据权限说明",
        ),
        _capability(
            "office_supply.my_requisitions",
            "perception",
            "我的耗材申请记录",
            "available",
            "readonly",
            "mcp:dms_office_supply_requisition_list",
            "Office Supply",
            "只读取当前用户作为申请人或创建人的耗材领用申请，不扩展到他人数据。",
            "增加流程节点状态和时间范围筛选",
        ),
        _capability(
            "identity.source_registry",
            "perception",
            "统一身份与能力目录",
            "available" if ready_sources or not sources else "guarded",
            "readonly",
            "mcp:dms_source_registry_list",
            "SSO / Source Registry",
            f"当前用户可见来源 {len(sources)} 个，其中 {ready_sources} 个至少有一项能力就绪。",
            "接入统一登录 launch context 和来源健康检查",
            source_count=len(sources),
            ready_source_count=ready_sources,
        ),
        _capability(
            "purification.permission_filter",
            "signal_purification",
            "权限过滤与信号标准化",
            "available",
            "readonly",
            "internal_hook",
            "DMS Permission Boundary",
            "统一过滤菜单权限、数据权限、敏感字段和来源元数据。",
            "增加字段级来源、时效和脱敏标记",
        ),
        _capability(
            "memory.session_context",
            "memory",
            "会话状态记忆",
            "available",
            "readonly",
            "agent_session.context",
            "Agent Runtime",
            "记录当前会话的意图、表单草稿、运行状态和最近请求。",
            "拆分短期上下文与可配置的长期偏好记忆",
            session_state=context.get("session_state", "new"),
        ),
        _capability(
            "memory.durable_memory",
            "memory",
            "长期记忆与用户偏好",
            "planned",
            "confirm",
            "memory_store",
            "DMS Roadmap",
            "尚未启用持久化偏好、知识记忆或跨会话事实存储。",
            "先定义保留期限、可见范围、删除和导出机制",
        ),
        _capability(
            "planning.intent_route",
            "planning",
            "意图识别与规划路由",
            "available",
            "readonly",
            "internal_planner",
            "Agent Runtime",
            "把自然语言拆成意图、参数、风险策略和可追踪工具步骤。",
            "引入流程注册表和上游协议统一适配器",
        ),
        _capability(
            "planning.process_action_registry",
            "planning",
            "流程动作注册与授权",
            "available",
            "readonly",
            "agent_registry",
            "DMS Policy",
            "统一登记子系统、子流程、执行适配器、确认策略和用户/角色/部门授权规则。",
            "增加版本发布、灰度范围和授权变更审计",
        ),
        _capability(
            "planning.assistant_route_registry",
            "planning",
            "助手路由目录",
            "available" if route_summary.get("total", 0) else "guarded",
            "readonly",
            "assistant_route_registry",
            "Agent Runtime",
            "把内置能力、已授权流程动作、门户菜单和允许 Agent 的只读 MCP 汇总成用户范围内的可发现路由。",
            "为新增能力补充输入输出 Schema、版本发布和可观测性",
            route_count=route_summary.get("total", 0),
            visible_route_count=route_catalog.get("total", 0),
        ),
        _capability(
            "planning.office_supply_draft",
            "planning",
            "耗材领用待提交草稿",
            "guarded",
            "confirm",
            "business_flow_serializer",
            "Office Supply",
            "确认后可以创建可编辑、可撤回的待提交草稿；不会提交审批或扣库存。",
            "增加幂等键、字段级校验和草稿过期回收",
        ),
        _capability(
            "planning.office_supply_submit",
            "planning",
            "确认后提交耗材领用申请",
            "guarded",
            "write",
            "business_flow_domain_adapter",
            "Office Supply",
            "仅接受当前会话中用户自己的待提交草稿；明确确认后复用现有业务提交逻辑，并校验明细、库存和流程状态。",
            "补齐 command_id、幂等键、确认摘要哈希和标准命令接口",
        ),
        _capability(
            "planning.business_submit",
            "planning",
            "其他业务流程提交与审批",
            "blocked",
            "write",
            "business_api",
            "DMS Policy",
            "除耗材领用外，当前助手不会直接提交流程、审批、删除或修改已提交数据。",
            "先接入二次确认、幂等、增强认证和审计回放",
        ),
        _capability(
            "perception.ragflow",
            "perception",
            "RAGFlow 知识检索",
            "planned",
            "readonly",
            "mcp_or_http_adapter",
            "Integration Roadmap",
            "当前未配置 RAGFlow 连接和知识库权限映射，探测不会尝试连接。",
            "登记网段、知识库、用户映射和引用回传协议",
        ),
    ]
    capabilities.extend(_registered_capabilities())

    counts = {status: sum(item["status"] == status for item in capabilities) for status in STATUS_LABELS}
    layer_counts = {
        layer: sum(item["layer"] == layer for item in capabilities)
        for layer in LAYER_DEFINITIONS
    }
    trace = [
        {"step": "perception", "label": "盘点输入与连接器", "status": "completed", "detail": "读取 DMS 内建能力和已登记的 Agent/MCP 元数据"},
        {"step": "signal_purification", "label": "提纯信号", "status": "completed", "detail": "应用当前用户权限和风险等级，不读取外部原始响应"},
        {"step": "memory", "label": "检查记忆边界", "status": "completed", "detail": "仅观察当前 AgentSession，上下文不升级为长期记忆"},
        {"step": "planning", "label": "生成模拟计划", "status": "completed", "detail": "输出能力状态和下一步接入建议，不调用写入工具"},
    ]
    return {
        "mode": "dry_run",
        "query": query[:200],
        "summary": {
            "total": len(capabilities),
            **counts,
            "layers": layer_counts,
        },
        "layers": [
            {"code": code, "label": meta["label"], "description": meta["description"], "capability_count": layer_counts[code]}
            for code, meta in LAYER_DEFINITIONS.items()
        ],
        "capabilities": capabilities,
        "trace": trace,
        "assistant_routes": route_catalog,
        "simulation": {
            "status": "safe",
            "tools_called": 0,
            "writes": 0,
            "external_requests": 0,
            "memory_writes": 0,
            "notes": [
                "这是能力盘点和规划模拟，不代表已完成外部连接健康检查。",
                "所有业务写入能力仍需显式确认、幂等校验和审计后才能进入下一阶段。",
            ],
        },
    }
