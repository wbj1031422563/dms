"""Command-line entry point for the read-only RAGFlow MCP bridge."""

from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - deployment may inject env directly
    load_dotenv = None

from .audit import AuditSink
from .ragflow import RagflowApiClient, RagflowSettings, create_ragflow_server


def main() -> None:
    # 允许本机从项目根目录 .env 启动；容器/生产环境仍可只使用注入的环境变量。
    if load_dotenv is not None:
        load_dotenv(Path(__file__).resolve().parents[3] / ".env", override=False)
    settings = RagflowSettings.from_env()
    if not settings.api_key:
        raise SystemExit(
            "RAGFLOW_API_KEY (or DMS_RAGFLOW_API_KEY) is required. "
            "Do not place an unnamed token line in .env."
        )
    auth_token = (
        os.getenv("MCP_AUTH_TOKEN")
        or os.getenv("RAGFLOW_MCP_AUTH_TOKEN")
        or os.getenv("DMS_RAGFLOW_MCP_AUTH_TOKEN")
        or ""
    ).strip()
    if not auth_token:
        raise SystemExit("MCP_AUTH_TOKEN is required to protect the RAGFlow MCP gateway.")
    server = create_ragflow_server(RagflowApiClient(settings), auth_token=auth_token, audit=AuditSink.from_env())
    host = os.getenv("MCP_HOST", "127.0.0.1")
    port = int(os.getenv("MCP_PORT", "8200"))
    path = os.getenv("MCP_PATH", "/mcp")
    server.run(transport="http", host=host, port=port, path=path)


if __name__ == "__main__":
    main()
