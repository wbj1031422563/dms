"""Normalize upstream streaming shapes into the DMS Agent Event contract.

This module deliberately has no network or database dependency.  Provider
adapters can parse SSE, NDJSON, OpenAI-compatible chunks, or internal events
here before appending the returned ``event_type`` and ``payload`` to the
durable Agent Runtime event chain.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from typing import Any


class StreamProtocolError(ValueError):
    """The upstream stream cannot be safely interpreted."""


_CANONICAL_EVENT_TYPES = {
    "run.created",
    "run.running",
    "run.heartbeat",
    "run.completed",
    "run.interrupted",
    "run.failed",
    "planning.intent_route",
    "plan.created",
    "policy.evaluated",
    "policy.blocked",
    "tool.authorized",
    "tool.call",
    "tool.result",
    "output.model",
    "output.delta",
    "provider.message",
}

_EVENT_ALIASES = {
    "start": "run.running",
    "started": "run.running",
    "message_start": "run.running",
    "run.start": "run.running",
    "heartbeat": "run.heartbeat",
    "ping": "run.heartbeat",
    "delta": "output.delta",
    "token": "output.delta",
    "content_block_delta": "output.delta",
    "message.delta": "output.delta",
    "tool_call": "tool.call",
    "tool_use": "tool.call",
    "function_call": "tool.call",
    "tool_result": "tool.result",
    "message_stop": "run.completed",
    "done": "run.completed",
    "complete": "run.completed",
    "completed": "run.completed",
    "finish": "run.completed",
    "finish_reason": "run.completed",
    "error": "run.failed",
    "failed": "run.failed",
    "cancelled": "run.interrupted",
    "canceled": "run.interrupted",
    "interrupted": "run.interrupted",
}


def _decode_json_or_text(value: Any) -> Any:
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    if not isinstance(value, str):
        return value
    text = value.strip()
    if not text:
        return {}
    if text == "[DONE]":
        return {"type": "done"}
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"text": value}


def _canonical_event_type(value: Any) -> str:
    candidate = str(value or "").strip().lower().replace("-", "_")
    if candidate in _CANONICAL_EVENT_TYPES:
        return candidate
    return _EVENT_ALIASES.get(candidate, "provider.message")


def _openai_chunk_event(data: dict[str, Any]) -> tuple[str, dict[str, Any]] | None:
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return None
    choice = choices[0]
    delta = choice.get("delta") if isinstance(choice.get("delta"), dict) else {}
    if delta.get("content") not in (None, ""):
        return "output.delta", {"text": str(delta.get("content")), "provider": "openai_compatible"}
    if delta.get("tool_calls"):
        return "tool.call", {"tool_calls": delta.get("tool_calls"), "provider": "openai_compatible"}
    if choice.get("finish_reason"):
        return "run.completed", {"finish_reason": choice.get("finish_reason"), "provider": "openai_compatible"}
    return None


def normalize_provider_event(
    protocol: str,
    value: Any,
    *,
    event_name: str = "",
    event_id: str = "",
) -> dict[str, Any] | None:
    """Convert one provider message into a schema-versioned Agent event."""
    protocol = str(protocol or "").strip().lower()
    if protocol not in {"sse", "ndjson", "internal", "json", "streamable_http"}:
        raise StreamProtocolError(f"不支持的流式协议：{protocol or '未指定'}")
    data = _decode_json_or_text(value)
    if data == {}:
        return None
    if isinstance(data, list):
        raise StreamProtocolError("单条流式事件不能是 JSON 数组")
    if not isinstance(data, dict):
        data = {"text": str(data)}

    openai_event = _openai_chunk_event(data)
    if openai_event:
        event_type, payload = openai_event
    else:
        event_type = _canonical_event_type(data.get("event_type") or data.get("event") or data.get("type") or event_name)
        payload = data.get("payload") if isinstance(data.get("payload"), dict) else data.get("data") if isinstance(data.get("data"), dict) else data
        if event_type == "output.delta":
            text = data.get("text") or data.get("content") or payload.get("text") or payload.get("content")
            payload = {**payload, "text": str(text)} if text not in (None, "") else payload
        elif event_type == "run.completed" and data.get("finish_reason"):
            payload = {"finish_reason": data.get("finish_reason")}

    upstream = {"protocol": protocol}
    upstream_id = str(event_id or data.get("id") or "").strip()
    if upstream_id:
        upstream["event_id"] = upstream_id[:128]
    return {"schema_version": "1.0", "event_type": event_type, "payload": payload, "upstream": upstream}


def parse_sse_blocks(text: str) -> Iterator[dict[str, Any]]:
    """Parse complete SSE blocks; incomplete trailing data is caller-owned."""
    for block in re.split(r"\r?\n\r?\n", str(text or "")):
        if not block.strip():
            continue
        event_name = "message"
        event_id = ""
        data_lines: list[str] = []
        for line in block.splitlines():
            if not line or line.startswith(":"):
                continue
            field, separator, value = line.partition(":")
            value = value[1:] if separator and value.startswith(" ") else value
            if field == "event":
                event_name = value
            elif field == "id":
                event_id = value
            elif field == "data":
                data_lines.append(value)
        if data_lines:
            normalized = normalize_provider_event("sse", "\n".join(data_lines), event_name=event_name, event_id=event_id)
            if normalized:
                yield normalized


def parse_ndjson_lines(text: str) -> Iterator[dict[str, Any]]:
    """Parse newline-delimited JSON and fail with the exact bad line number."""
    for line_number, line in enumerate(str(text or "").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise StreamProtocolError(f"NDJSON 第 {line_number} 行无法解析") from exc
        normalized = normalize_provider_event("ndjson", value)
        if normalized:
            yield normalized

