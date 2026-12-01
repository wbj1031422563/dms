"""Command-line entry point for the DMS MCP Gateway."""

from __future__ import annotations

import os

from .gateway import DmsApiClient, DmsGatewaySettings, create_server


def main() -> None:
    settings = DmsGatewaySettings.from_env()
    mcp_auth_mode = os.getenv("MCP_AUTH_MODE", "static").strip().lower() or "static"
    if mcp_auth_mode not in {"static", "dms_jwt", "iam_token"}:
        raise SystemExit("MCP_AUTH_MODE must be 'static', 'dms_jwt', or 'iam_token'.")
    settings = DmsGatewaySettings(
        base_url=settings.base_url,
        api_token=settings.api_token,
        timeout_seconds=settings.timeout_seconds,
        iam_exchange_path=settings.iam_exchange_path,
        auth_mode=(
            "forwarded" if mcp_auth_mode == "dms_jwt"
            else "iam_token" if mcp_auth_mode == "iam_token"
            else "service"
        ),
    )
    auth_token = os.getenv("MCP_AUTH_TOKEN", "").strip()
    if mcp_auth_mode == "static" and not auth_token:
        raise SystemExit(
            "MCP_AUTH_TOKEN is required for the HTTP gateway. "
            "Set a local development token before starting the server."
        )
    if mcp_auth_mode in {"dms_jwt", "iam_token"} and settings.api_token:
        raise SystemExit(
            "DMS_API_TOKEN must be empty when MCP_AUTH_MODE is dms_jwt or iam_token; "
            "the caller identity must be validated per request."
        )
    server = create_server(DmsApiClient(settings), auth_token=auth_token if mcp_auth_mode == "static" else "")
    host = os.getenv("MCP_HOST", "127.0.0.1")
    port = int(os.getenv("MCP_PORT", "8100"))
    path = os.getenv("MCP_PATH", "/mcp")
    server.run(transport="http", host=host, port=port, path=path)


if __name__ == "__main__":
    main()
