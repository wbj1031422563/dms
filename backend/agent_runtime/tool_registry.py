"""The small, auditable tool catalog exposed to the Agent planner."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class RuntimeToolSpec:
    code: str
    skill: str
    risk_level: str
    executor_type: str
    action_code: str = ""
    description: str = ""


RUNTIME_TOOL_SPECS = (
    RuntimeToolSpec("dms_task_center_list", "task_center", "readonly", "domain_service", description="查询当前用户任务中心"),
    RuntimeToolSpec("dms_portal_search", "portal_search", "readonly", "domain_service", description="搜索当前用户可见的门户应用和公告"),
    RuntimeToolSpec("dms_source_registry_list", "source_registry", "readonly", "domain_service", description="查询统一身份、SSO 和能力目录"),
    RuntimeToolSpec("dms_capability_probe", "capability_probe", "readonly", "domain_service", description="盘点当前用户可用能力"),
    RuntimeToolSpec("dms_internal_navigation", "navigation", "readonly", "domain_service", description="打开已登记的 DMS 内部页面，不接受外部 URL"),
    RuntimeToolSpec("dms_page_capability_catalog", "page_capability", "readonly", "domain_service", description="解释当前页面已观察到的控件、权限范围和可用能力"),
    RuntimeToolSpec("dms_user_profile", "profile", "readonly", "domain_service", description="查询当前用户组织归属"),
    RuntimeToolSpec("dms_office_supply_catalog_lookup", "office_supply_catalog", "readonly", "domain_service", description="查询耗材目录和库存"),
    RuntimeToolSpec("dms_office_supply_requisition_list", "office_supply_requisitions", "readonly", "domain_service", description="查询当前用户耗材申请记录"),
    RuntimeToolSpec("ragflow_retrieval", "knowledge_query", "readonly", "mcp_tool", description="通过已登记的 RAGFlow MCP 检索知识片段和来源"),
    RuntimeToolSpec("ragflow_list_datasets", "knowledge_datasets", "readonly", "mcp_tool", description="查看当前 RAGFlow MCP 令牌可访问的知识库目录"),
    RuntimeToolSpec("ragflow_list_chats", "knowledge_chats", "readonly", "mcp_tool", description="查看当前 RAGFlow MCP 令牌可访问的对话助手目录"),
    RuntimeToolSpec("ragflow_list_documents", "knowledge_documents", "readonly", "mcp_tool", description="查看选定 RAGFlow 知识库中的文档目录和解析状态"),
    RuntimeToolSpec("ragflow_list_document_chunks", "knowledge_document_preview", "readonly", "mcp_tool", description="只读预览选定 RAGFlow 文档的解析片段和引用位置"),
    RuntimeToolSpec("ragflow_chat_completion", "knowledge_chat_query", "readonly", "mcp_tool", description="通过选定的 RAGFlow 对话助手执行无历史写入的知识问答"),
    RuntimeToolSpec("dms_gallery_search", "gallery_search", "readonly", "domain_service", description="在当前可见的公开图库中搜索相册和图片，并提供安全的图库跳转入口"),
    RuntimeToolSpec("dms_subsystem_api_readonly", "subsystem_api_query", "readonly", "subsystem_api", description="调用已审核、已启用的子系统 GET 只读 API"),
    RuntimeToolSpec("dms_process_action_catalog", "action_catalog", "readonly", "domain_service", description="查询当前用户已获授权的 Agent 流程动作"),
    RuntimeToolSpec("dms_process_action_execute", "process_action_execute", "confirm", "process_action", description="执行一个已经授权、经过参数校验和确认的流程动作"),
    RuntimeToolSpec(
        "dms_process_action_start",
        "flow_start",
        "confirm",
        "domain_service",
        action_code="office_supply.requisition.start",
        description="进入已授权的耗材领用填报流程，不创建业务草稿",
    ),
    RuntimeToolSpec(
        "dms_office_supply_requisition_create_draft",
        "draft_save",
        "confirm",
        "domain_service",
        action_code="office_supply.requisition.draft.create",
        description="创建当前用户的可撤回耗材申请草稿",
    ),
    RuntimeToolSpec(
        "dms_office_supply_requisition_submit",
        "flow_submit_confirm",
        "write",
        "domain_service",
        action_code="office_supply.requisition.submit",
        description="提交当前会话中用户自己的待提交申请",
    ),
)
TOOL_SPEC_BY_CODE = {item.code: item for item in RUNTIME_TOOL_SPECS}


def tool_codes() -> list[str]:
    return list(TOOL_SPEC_BY_CODE)


def tool_catalog() -> list[dict[str, Any]]:
    return [asdict(item) for item in RUNTIME_TOOL_SPECS]


def validate_tool_request(tool_code: str, *, expected_tool: str = "", policy: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate a model proposal without granting it execution authority."""
    spec = TOOL_SPEC_BY_CODE.get(str(tool_code or ""))
    if spec is None:
        return {"accepted": False, "reason": "工具不在 DMS Runtime allowlist 中"}
    policy = policy or {}
    if expected_tool and spec.code != expected_tool:
        return {"accepted": False, "reason": "模型工具提议与已验证的业务步骤不匹配", "tool": asdict(spec)}
    if spec.risk_level != "readonly" and policy.get("decision") != "allow":
        return {"accepted": False, "reason": "该工具需要动作授权和当前运行的允许决策", "tool": asdict(spec)}
    return {"accepted": True, "reason": "工具在 allowlist 中且满足当前策略", "tool": asdict(spec)}
