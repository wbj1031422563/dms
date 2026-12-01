"""Minimal structured audit sink for MCP tool calls.

The sink records operation metadata only. Access tokens and upstream response
bodies are intentionally never written to the audit stream.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


LOGGER = logging.getLogger("dms_mcp.audit")


@dataclass(frozen=True)
class AuditSink:
    """Write compact JSON audit events to logs and optionally a JSONL file."""

    path: str = ""

    @classmethod
    def from_env(cls) -> "AuditSink":
        return cls(path=os.getenv("MCP_AUDIT_LOG_PATH", "").strip())

    def record(self, event: Mapping[str, Any]) -> None:
        payload = {
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            **dict(event),
        }
        line = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=str)
        LOGGER.info(line)
        if not self.path:
            return
        target = Path(self.path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")
