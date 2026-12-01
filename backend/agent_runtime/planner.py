"""Provider-neutral intent planning for the portal assistant.

The planner may propose an intent, but it never executes a tool or decides
whether a business action is allowed. The deterministic assistant planner
continues to build the auditable action plan and policy decision.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import requests
from django.conf import settings

from .ollama import OllamaClient, OllamaError, _safe_tool_call
from .tool_registry import tool_catalog, tool_codes


PLANNER_INTENTS = (
    "help",
    "profile",
    "task_center",
    "portal_search",
    "source_registry",
    "capability",
    "capability_probe",
    "office_supply_catalog",
    "office_supply_requisitions",
    "flow_start",
    "safety_plan",
    "flow_submit_request",
    "flow_submit_confirm",
    "flow_confirm",
    "flow_details",
    "draft_save",
    "approval_action",
    "business_write",
)
GUARDED_INTENTS = frozenset(
    {
        "flow_start",
        "safety_plan",
        "flow_submit_request",
        "flow_submit_confirm",
        "flow_confirm",
        "flow_details",
        "draft_save",
        "approval_action",
        "business_write",
    }
)
PLANNER_MODES = frozenset({"off", "shadow", "hybrid", "llm"})

PLANNER_TOOL = {
    "type": "function",
    "function": {
        "name": "dms_plan_portal_request",
        "description": "为 DMS 门户请求选择一个意图。只做路由提议，不执行查询、写入或审批。",
        "parameters": {
            "type": "object",
            "properties": {
                "intent": {"type": "string", "enum": list(PLANNER_INTENTS)},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                "tool_code": {"type": "string", "enum": tool_codes(), "description": "可选的 DMS Skill/MCP 工具提议"},
                "arguments": {"type": "object", "description": "工具参数提议；Runtime 会重新校验"},
                "query": {"type": "string", "description": "门户、公告或耗材查询关键词，没有则为空"},
                "tab": {"type": "string", "enum": ["pending", "initiated", "completed"]},
                "action_code": {"type": "string", "description": "如果涉及流程，只能提出动作标识，不代表已授权"},
            },
            "required": ["intent", "confidence"],
        },
    },
}


class PlannerProviderError(RuntimeError):
    """A provider error that should degrade to the deterministic router."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class PlannerSettings:
    enabled: bool
    mode: str
    provider: str
    model: str
    base_url: str
    api_key: str
    timeout_seconds: float

    @classmethod
    def from_django(cls) -> "PlannerSettings":
        provider = str(getattr(settings, "AGENT_PLANNER_PROVIDER", "ollama") or "ollama").strip().lower()
        if provider in {"openai", "openai-compatible", "openai_compatible"}:
            provider = "openai_compatible"
        else:
            provider = "ollama"
        configured_model = str(getattr(settings, "AGENT_PLANNER_MODEL", "") or "").strip()
        if provider == "ollama":
            model = configured_model or str(getattr(settings, "OLLAMA_CHAT_MODEL", "qwen3.5:4b"))
            base_url = str(
                getattr(settings, "AGENT_PLANNER_BASE_URL", "")
                or getattr(settings, "OLLAMA_BASE_URL", "http://127.0.0.1:11434")
            ).rstrip("/")
            api_key = ""
        else:
            model = configured_model or str(getattr(settings, "AGENT_OPENAI_COMPATIBLE_MODEL", "") or "qwen3.5:4b")
            base_url = str(
                getattr(settings, "AGENT_PLANNER_BASE_URL", "")
                or getattr(settings, "AGENT_OPENAI_COMPATIBLE_BASE_URL", "http://127.0.0.1:8001/v1")
            ).rstrip("/")
            api_key = str(
                getattr(settings, "AGENT_PLANNER_API_KEY", "")
                or getattr(settings, "AGENT_OPENAI_COMPATIBLE_API_KEY", "")
            )
        mode = str(getattr(settings, "AGENT_PLANNER_MODE", "hybrid") or "hybrid").strip().lower()
        return cls(
            enabled=bool(getattr(settings, "AGENT_PLANNER_ENABLED", False)),
            mode=mode if mode in PLANNER_MODES else "hybrid",
            provider=provider,
            model=model,
            base_url=base_url,
            api_key=api_key,
            timeout_seconds=float(getattr(settings, "AGENT_PLANNER_TIMEOUT_SECONDS", 30)),
        )


def planner_status() -> dict[str, Any]:
    """Expose safe provider metadata without returning credentials."""
    config = PlannerSettings.from_django()
    return {
        "enabled": config.enabled,
        "mode": config.mode,
        "provider": config.provider,
        "model": config.model,
        "base_url": config.base_url,
        "fallback": "deterministic_rules",
        "supported_providers": ["ollama", "openai_compatible"],
        "tool_allowlist": tool_catalog(),
    }


def _openai_compatible_chat(config: PlannerSettings, messages: list[dict[str, Any]]) -> dict[str, Any]:
    base_url = config.base_url
    if not base_url.endswith("/v1"):
        base_url = f"{base_url}/v1"
    headers = {"Content-Type": "application/json"}
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"
    payload = {
        "model": config.model,
        "messages": messages,
        "tools": [PLANNER_TOOL],
        "temperature": 0,
        "stream": False,
    }
    try:
        response = requests.post(
            f"{base_url}/chat/completions",
            headers=headers,
            json=payload,
            timeout=config.timeout_seconds,
        )
    except requests.RequestException as exc:
        raise PlannerProviderError("PLANNER_UNAVAILABLE", "无法连接配置的 OpenAI 兼容模型服务。") from exc
    if response.status_code >= 400:
        raise PlannerProviderError("PLANNER_HTTP_ERROR", f"模型服务返回 HTTP {response.status_code}。")
    try:
        data = response.json()
    except ValueError as exc:
        raise PlannerProviderError("PLANNER_INVALID_RESPONSE", "模型服务返回了无法解析的响应。") from exc
    choices = data.get("choices") if isinstance(data, dict) else None
    message = choices[0].get("message", {}) if isinstance(choices, list) and choices else {}
    return {"message": message, "model": data.get("model") if isinstance(data, dict) else config.model}


def _provider_chat(config: PlannerSettings, messages: list[dict[str, Any]]) -> dict[str, Any]:
    try:
        if config.provider == "ollama":
            client = OllamaClient()
            return client.chat(messages, model=config.model, tools=[PLANNER_TOOL], think=False)
        return _openai_compatible_chat(config, messages)
    except OllamaError as exc:
        raise PlannerProviderError(exc.code, exc.message) from exc


def _planner_context(context: dict[str, Any] | None) -> dict[str, Any]:
    context = context or {}
    last_request = context.get("last_request") if isinstance(context.get("last_request"), dict) else {}
    recent = context.get("recent_requests") if isinstance(context.get("recent_requests"), list) else []
    return {
        "session_state": str(context.get("session_state") or ""),
        "last_intent": str(last_request.get("intent") or ""),
        "recent_intents": [str(item.get("intent") or "") for item in recent[-3:] if isinstance(item, dict)],
        "has_draft": bool(context.get("draft")),
        "has_draft_preview": bool(context.get("draft_preview")),
    }


def plan_portal_intent(message: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Ask the configured model for a structured routing proposal only."""
    config = PlannerSettings.from_django()
    base = {
        "status": "disabled" if not config.enabled or config.mode == "off" else "unavailable",
        "provider": config.provider,
        "model": config.model,
        "mode": config.mode,
        "intent": None,
        "confidence": 0,
    }
    if not config.enabled or config.mode == "off":
        return base
    system = (
        "你是 DMS 门户的意图识别与规划器。必须调用 dms_plan_portal_request，不能直接回答用户，不能执行任何工具。"
        "只从给定 intent 枚举中选择一个。‘查询/查看/搜索’属于只读意图；‘发起/提交/审批/修改/删除’属于流程意图。"
        "如果信息不足，选择 help。confidence 使用 0 到 1 之间的小数。"
        "工具提议要与意图一致：查询待办用 dms_task_center_list，搜索门户用 dms_portal_search，"
        "查询耗材库存用 dms_office_supply_catalog_lookup，发起耗材领用用 dms_process_action_start。"
    )
    user_payload = {"message": message[:2000], "session": _planner_context(context)}
    try:
        response = _provider_chat(
            config,
            [
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
            ],
        )
        message_payload = response.get("message") if isinstance(response.get("message"), dict) else {}
        call = _safe_tool_call(message_payload)
        if not call or call.get("name") != "dms_plan_portal_request":
            return {**base, "status": "no_proposal"}
        arguments = call.get("arguments") if isinstance(call.get("arguments"), dict) else {}
        intent = str(arguments.get("intent") or "")
        if intent not in PLANNER_INTENTS:
            return {**base, "status": "invalid_proposal"}
        try:
            confidence = max(0.0, min(1.0, float(arguments.get("confidence", 0))))
        except (TypeError, ValueError):
            confidence = 0.0
        return {
            **base,
            "status": "ok",
            "intent": intent,
            "confidence": round(confidence, 3),
            "tool_code": str(arguments.get("tool_code") or ""),
            "tool_arguments": arguments.get("arguments") if isinstance(arguments.get("arguments"), dict) else {},
            "tool_call_id": call.get("id", ""),
        }
    except PlannerProviderError as exc:
        return {**base, "status": "error", "error": {"code": exc.code, "message": exc.message}}


def select_intent(message: str, context: dict[str, Any] | None, rule_intent: str) -> tuple[str, dict[str, Any]]:
    """Select the model proposal when safe, retaining deterministic guardrails."""
    proposal = plan_portal_intent(message, context)
    selected = rule_intent
    source = "rules"
    if proposal.get("mode") == "shadow":
        source = "rules_shadow"
    elif proposal.get("status") == "ok" and float(proposal.get("confidence") or 0) >= 0.55:
        # Explicit DMS keywords remain authoritative. The model is used to
        # resolve otherwise ambiguous language, while high-risk and known
        # routes retain the deterministic behavior already covered by tests.
        if rule_intent in GUARDED_INTENTS or (context and rule_intent != "help" and _planner_context(context).get("has_draft")):
            source = "rules_guard"
        elif proposal.get("mode") == "llm" and proposal.get("intent") and proposal.get("intent") != "help":
            selected = str(proposal["intent"])
            source = "model"
        elif rule_intent == "help" and proposal.get("intent") and proposal.get("intent") != "help":
            selected = str(proposal["intent"])
            source = "model"
        elif proposal.get("intent") == rule_intent:
            source = "model_agrees"
    proposal["selected_intent"] = selected
    proposal["intent_source"] = source
    return selected, proposal
