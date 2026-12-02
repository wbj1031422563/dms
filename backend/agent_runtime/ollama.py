"""Small, provider-neutral Ollama adapter for Agent Runtime.

The model is an upstream planner only. It may propose a tool call, but this
module never executes MCP tools or DMS business actions. Agent Runtime remains
responsible for intent validation, ProcessAction authorization, confirmation,
idempotency, audit and the final domain-service call.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

import requests
from django.conf import settings


DEFAULT_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_CHAT_MODEL = "qwen3.5:4b"
DEFAULT_PLANNER_MODEL = "qwen3.5:4b"
DEFAULT_EMBEDDING_MODEL = "bge-m3:latest"
DEFAULT_NUM_CTX = 40960
LEGACY_CHAT_MODELS = frozenset({"qwen:14b", "qwen2:7b", "qwen2:14b", "qwen2.5:7b"})
CHAT_MODEL_CANDIDATES = (
    "qwen3.5:4b",
    "qwen3:4b",
    "qwen3:14b",
    "qwen3:8b",
    "qwen3:latest",
)


class OllamaError(RuntimeError):
    """A safe, user-facing error from the local provider."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class OllamaSettings:
    enabled: bool
    base_url: str
    chat_model: str
    planner_model: str
    embedding_model: str
    timeout_seconds: float
    num_ctx: int = DEFAULT_NUM_CTX

    @classmethod
    def from_django(cls) -> "OllamaSettings":
        return cls(
            enabled=bool(getattr(settings, "OLLAMA_ENABLED", False)),
            base_url=str(getattr(settings, "OLLAMA_BASE_URL", DEFAULT_BASE_URL)).rstrip("/"),
            chat_model=str(getattr(settings, "OLLAMA_CHAT_MODEL", DEFAULT_CHAT_MODEL)),
            planner_model=str(getattr(settings, "OLLAMA_PLANNER_MODEL", DEFAULT_PLANNER_MODEL)),
            embedding_model=str(getattr(settings, "OLLAMA_EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL)),
            timeout_seconds=float(getattr(settings, "OLLAMA_TIMEOUT_SECONDS", 30)),
            num_ctx=int(getattr(settings, "OLLAMA_NUM_CTX", DEFAULT_NUM_CTX)),
        )


def _model_name(item: dict[str, Any]) -> str:
    return str(item.get("name") or item.get("model") or "").strip()


def _model_base_name(name: str) -> str:
    return name.split(":", 1)[0].lower()


class OllamaClient:
    def __init__(self, config: OllamaSettings | None = None):
        self.config = config or OllamaSettings.from_django()

    def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        kwargs.setdefault("timeout", self.config.timeout_seconds)
        try:
            response = requests.request(method, f"{self.config.base_url}{path}", **kwargs)
        except requests.RequestException as exc:
            raise OllamaError("OLLAMA_UNAVAILABLE", "无法连接本机 Ollama 服务。") from exc
        if response.status_code >= 400:
            detail = ""
            try:
                detail = str(response.json().get("error") or "")
            except ValueError:
                detail = response.text[:200]
            raise OllamaError("OLLAMA_HTTP_ERROR", detail or f"Ollama HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise OllamaError("OLLAMA_INVALID_RESPONSE", "Ollama 返回了无法解析的响应。") from exc
        if not isinstance(payload, dict):
            raise OllamaError("OLLAMA_INVALID_RESPONSE", "Ollama 返回的数据结构不正确。")
        return payload

    def version(self) -> str:
        return str(self._request("GET", "/api/version").get("version") or "")

    def tags(self) -> list[dict[str, Any]]:
        payload = self._request("GET", "/api/tags")
        models = payload.get("models", [])
        return [item for item in models if isinstance(item, dict)]

    def available_model_names(self) -> list[str]:
        return [_model_name(item) for item in self.tags() if _model_name(item)]

    def resolve_chat_model(self, available: Iterable[str] | None = None) -> tuple[str, str]:
        names = list(available if available is not None else self.available_model_names())
        requested = self.config.chat_model.strip()
        if requested and requested in names and requested not in LEGACY_CHAT_MODELS:
            return requested, "configured"
        for candidate in CHAT_MODEL_CANDIDATES:
            if candidate in names:
                return candidate, "newer_local_fallback"
        if requested:
            return requested, "configured_unverified"
        return DEFAULT_CHAT_MODEL, "default_unverified"

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        stream: bool = False,
        think: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": model or self.resolve_chat_model()[0],
            "messages": messages,
            "stream": stream,
            "think": think,
            "options": {"num_ctx": self.config.num_ctx},
        }
        if tools:
            payload["tools"] = tools
        return self._request("POST", "/api/chat", json=payload)


READ_ONLY_TASK_TOOL = {
    "type": "function",
    "function": {
        "name": "dms_task_center_list",
        "description": "查询当前用户可见的任务中心列表，不执行审批或业务写入。",
        "parameters": {
            "type": "object",
            "properties": {"tab": {"type": "string", "enum": ["pending", "initiated", "completed"]}},
            "required": ["tab"],
        },
    },
}


def _safe_tool_call(message: dict[str, Any]) -> dict[str, Any] | None:
    calls = message.get("tool_calls")
    if not isinstance(calls, list) or not calls:
        return None
    first = calls[0]
    if not isinstance(first, dict):
        return None
    function = first.get("function")
    if not isinstance(function, dict):
        return None
    arguments = function.get("arguments", {})
    if isinstance(arguments, str):
        import json

        try:
            arguments = json.loads(arguments)
        except ValueError:
            arguments = {"_raw": arguments[:500]}
    if not isinstance(arguments, dict):
        arguments = {"_raw": str(arguments)[:500]}
    return {
        "id": str(first.get("id") or ""),
        "name": str(function.get("name") or ""),
        "arguments": arguments,
    }


def probe_ollama() -> dict[str, Any]:
    """Return a bounded local capability report without executing a DMS tool."""
    from .planner import planner_status

    client = OllamaClient()
    config = client.config
    result: dict[str, Any] = {
        "provider": "ollama",
        "enabled": config.enabled,
        "base_url": config.base_url,
        "configured_models": {
            "chat": config.chat_model,
            "planner": config.planner_model,
            "embedding": config.embedding_model,
        },
        "legacy_chat_models": sorted(LEGACY_CHAT_MODELS),
        "planner": planner_status(),
    }
    try:
        names = client.available_model_names()
        selected, source = client.resolve_chat_model(names)
        result.update(
            {
                "status": "healthy",
                "version": client.version(),
                "models": names,
                "selected_chat_model": selected,
                "selection": source,
                "native_tool_calling": selected.startswith("qwen3") or selected.startswith("qwen3."),
                "legacy_configured": config.chat_model in LEGACY_CHAT_MODELS,
            }
        )
    except OllamaError as exc:
        result.update({"status": "unavailable", "error": {"code": exc.code, "message": exc.message}})
    return result


def probe_native_tool_call(prompt: str = "查询我的待办") -> dict[str, Any]:
    """Ask the selected model for a read-only tool proposal only.

    The returned tool call is intentionally not executed here. This endpoint
    is for provider verification and contract testing.
    """
    client = OllamaClient()
    model, source = client.resolve_chat_model()
    response = client.chat(
        [
            {"role": "system", "content": "你是 DMS 规划器，只能提出只读工具调用；不要执行工具。"},
            {"role": "user", "content": prompt},
        ],
        model=model,
        tools=[READ_ONLY_TASK_TOOL],
        think=False,
    )
    message = response.get("message") if isinstance(response.get("message"), dict) else {}
    return {
        "model": model,
        "selection": source,
        "done_reason": response.get("done_reason"),
        "tool_call": _safe_tool_call(message),
        "content": str(message.get("content") or "")[:1000],
    }
