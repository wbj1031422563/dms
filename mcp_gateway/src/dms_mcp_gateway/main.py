"""Command-line entry point for the DMS MCP Gateway."""

from __future__ import annotations

import os

from .gateway import DmsApiClient, DmsGatewaySettings, create_server


def main() -> None:
    settings = DmsGatewaySettings.from_env()
    auth_token = os.getenv("MCP_AUTH_TOKEN", "").strip()
    if not auth_token:
        raise SystemExit(
            "MCP_AUTH_TOKEN is required for the HTTP gateway. "
            "Set a local development token before starting the server."
        )
    server = create_server(DmsApiClient(settings), auth_token=auth_token)
    host = os.getenv("MCP_HOST", "127.0.0.1")
    port = int(os.getenv("MCP_PORT", "8100"))
    path = os.getenv("MCP_PATH", "/mcp")
    server.run(transport="http", host=host, port=port, path=path)


if __name__ == "__main__":
    main()
