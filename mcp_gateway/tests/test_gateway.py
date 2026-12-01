from __future__ import annotations

import httpx
import pytest

from dms_mcp_gateway.gateway import (
    DmsApiClient,
    DmsGatewaySettings,
    PortalSearchInput,
    TaskCenterListInput,
    create_server,
)


def _client(handler):
    transport = httpx.MockTransport(handler)
    http_client = httpx.AsyncClient(base_url="http://dms.test", transport=transport)
    settings = DmsGatewaySettings(base_url="http://dms.test", api_token="service-token")
    return DmsApiClient(settings=settings, http_client=http_client), http_client


@pytest.mark.asyncio
async def test_portal_search_redacts_launch_urls():
    async def handler(request: httpx.Request):
        assert request.url.path == "/api/portal/workspace/search/"
        assert request.headers["authorization"] == "Bearer service-token"
        return httpx.Response(
            200,
            json={
                "code": 2000,
                "data": {
                    "apps": [{"id": 1, "name": "采购", "url": "https://secret.test", "system_code": "purchase"}],
                    "bulletins": [{"id": 2, "title": "通知", "publish_at": "2026-12-01T00:00:00Z"}],
                },
            },
        )

    client, http_client = _client(handler)
    try:
        server = create_server(client)
        tools = await server.get_tools()
        result = await tools["dms_portal_search"].fn(PortalSearchInput(query="采购"))
        assert result["apps"] == [{"id": 1, "name": "采购", "system_code": "purchase"}]
        assert "url" not in result["apps"][0]
    finally:
        await http_client.aclose()


@pytest.mark.asyncio
async def test_task_center_returns_pagination_metadata():
    async def handler(request: httpx.Request):
        assert request.url.params["tab"] == "pending"
        assert request.url.params["limit"] == "20"
        return httpx.Response(200, json={"data": {"items": [{"id": "flow:1"}], "total": 3, "counts": {"pending": 3}}})

    client, http_client = _client(handler)
    try:
        server = create_server(client)
        tools = await server.get_tools()
        result = await tools["dms_task_center_list"].fn(TaskCenterListInput())
        assert result["count"] == 1
        assert result["has_more"] is True
        assert result["next_offset"] == 1
    finally:
        await http_client.aclose()


@pytest.mark.asyncio
async def test_upstream_auth_error_is_safe():
    async def handler(request: httpx.Request):
        return httpx.Response(401, json={"detail": "sensitive internal detail"})

    client, http_client = _client(handler)
    try:
        server = create_server(client)
        tools = await server.get_tools()
        result = await tools["dms_source_registry_list"].fn()
        assert result["error"] == "DMS_AUTH_REQUIRED"
        assert "sensitive" not in result["message"]
    finally:
        await http_client.aclose()
