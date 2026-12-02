"""Command-line entry point for the read-only RAGFlow MCP bridge."""

from __future__ import annotations

import os

from .audit import AuditSink
from .ragflow import RagflowApiClient, RagflowSettings, create_ragflow_server


def main() -> None:
    settings = RagflowSettings.from_env()
    if not settings.api_key:
        raise SystemExit(
            "RAGFLOW_API_KEY (or DMS_RAGFLOW_API_KEY) is required. "
            "Do not place an unnamed token line in .env."
        )
    auth_token = os.getenv("MCP_AUTH_TOKEN", "").strip()
    if not auth_token:
        raise SystemExit("MCP_AUTH_TOKEN is required to protect the RAGFlow MCP gateway.")
    server = create_ragflow_server(RagflowApiClient(settings), auth_token=auth_token, audit=AuditSink.from_env())
    host = os.getenv("MCP_HOST", "127.0.0.1")
    port = int(os.getenv("MCP_PORT", "8200"))
    path = os.getenv("MCP_PATH", "/mcp")
    server.run(transport="http", host=host, port=port, path=path)


if __name__ == "__main__":
    main()
