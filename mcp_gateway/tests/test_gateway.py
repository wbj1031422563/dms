from __future__ import annotations

import httpx
import pytest

from dms_mcp_gateway.audit import AuditSink
from dms_mcp_gateway.gateway import (
    DmsApiClient,
    DmsGatewaySettings,
    DmsUserTokenVerifier,
    IamTokenVerifier,
    CapabilityProbeInput,
    OfficeSupplyCatalogInput,
    OfficeSupplyRequisitionListInput,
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
async def test_capability_probe_is_dry_run():
    async def handler(request: httpx.Request):
        assert request.method == "POST"
        assert request.url.path == "/api/agent-runtime/capability-probe/"
        assert request.read() == b'{"query":"RAGFlow","mode":"dry_run"}'
        return httpx.Response(200, json={"data": {"mode": "dry_run", "simulation": {"writes": 0}}})

    client, http_client = _client(handler)
    try:
        server = create_server(client)
        tools = await server.get_tools()
        result = await tools["dms_capability_probe"].fn(CapabilityProbeInput(query="RAGFlow"))
        assert result["mode"] == "dry_run"
        assert result["simulation"]["writes"] == 0
    finally:
        await http_client.aclose()


@pytest.mark.asyncio
async def test_office_supply_catalog_is_bounded_and_redacted():
    async def handler(request: httpx.Request):
        assert request.url.path == "/api/office-supplies/catalog/options/"
        assert request.url.params["search"] == "签字笔"
        assert request.url.params["limit"] == "2"
        return httpx.Response(
            200,
            json={"data": [{"id": 1, "name": "签字笔", "quantity": 12, "unit": "支", "secret": "hidden"}]},
        )

    client, http_client = _client(handler)
    try:
        server = create_server(client)
        tools = await server.get_tools()
        result = await tools["dms_office_supply_catalog_lookup"].fn(
            OfficeSupplyCatalogInput(query="签字笔", limit=2)
        )
        assert result["items"] == [{"id": 1, "name": "签字笔", "quantity": 12, "unit": "支"}]
        assert "secret" not in result["items"][0]
    finally:
        await http_client.aclose()


@pytest.mark.asyncio
async def test_office_supply_requisition_list_keeps_pagination_and_safe_fields():
    async def handler(request: httpx.Request):
        assert request.url.path == "/api/office-supplies/requisitions/"
        assert request.url.params["page"] == "2"
        assert request.url.params["limit"] == "5"
        return httpx.Response(
            200,
            json={
                "data": [{"id": 7, "requisition_no": "REQ-7", "purpose": "办公", "description": "private"}],
                "total": 8,
            },
        )

    client, http_client = _client(handler)
    try:
        server = create_server(client)
        tools = await server.get_tools()
        result = await tools["dms_office_supply_requisition_list"].fn(
            OfficeSupplyRequisitionListInput(limit=5, offset=5)
        )
        assert result["total"] == 8
        assert result["items"] == [{"id": 7, "requisition_no": "REQ-7", "purpose": "办公"}]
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


@pytest.mark.asyncio
async def test_user_token_verifier_resolves_dms_identity():
    async def handler(request: httpx.Request):
        assert request.url.path == "/api/system/user/user_info/"
        assert request.headers["authorization"] == "Bearer user-token"
        return httpx.Response(
            200,
            json={"data": {"id": 42, "username": "alice", "dept": 7, "role": [3, 5]}},
        )

    client, http_client = _client(handler)
    try:
        token = await DmsUserTokenVerifier(client).verify_token("user-token")
        assert token is not None
        assert token.client_id == "dms-user:42"
        assert token.claims["dms_user_id"] == 42
        assert token.scopes == ["dms:read"]
    finally:
        await http_client.aclose()


@pytest.mark.asyncio
async def test_iam_token_verifier_exchanges_ticket_then_reads_dms_identity():
    async def handler(request: httpx.Request):
        if request.method == "POST":
            assert request.url.path == "/api/iam/auth/token-login/"
            assert request.headers.get("authorization") is None
            assert request.read() == b'{"tokenId":"iam-ticket"}'
            return httpx.Response(200, json={"data": {"access": "dms-access", "user": {"id": 42}}})
        assert request.method == "GET"
        assert request.url.path == "/api/system/user/user_info/"
        assert request.headers["authorization"] == "Bearer dms-access"
        return httpx.Response(200, json={"data": {"id": 42, "username": "alice", "dept": 7, "role": [3]}})

    client, http_client = _client(handler)
    client.settings = DmsGatewaySettings(
        base_url="http://dms.test",
        auth_mode="iam_token",
        iam_exchange_path="/api/iam/auth/token-login/",
    )
    try:
        token = await IamTokenVerifier(client).verify_token("iam-ticket")
        assert token is not None
        assert token.token == "dms-access"
        assert token.client_id == "dms-user:42"
        assert token.claims["auth_source"] == "iam_token"
    finally:
        await http_client.aclose()


@pytest.mark.asyncio
async def test_iam_token_verifier_rejects_failed_exchange():
    async def handler(request: httpx.Request):
        return httpx.Response(401, json={"detail": "invalid IAM ticket"})

    client, http_client = _client(handler)
    try:
        assert await IamTokenVerifier(client).verify_token("expired-ticket") is None
    finally:
        await http_client.aclose()


@pytest.mark.asyncio
async def test_forwarded_user_token_is_used_for_portal_api():
    async def handler(request: httpx.Request):
        assert request.headers["authorization"] == "Bearer user-token"
        return httpx.Response(200, json={"data": {"apps": [], "bulletins": []}})

    client, http_client = _client(handler)
    client.settings = DmsGatewaySettings(base_url="http://dms.test", auth_mode="forwarded")
    try:
        result = await client.search_workspace("采购", "user-token")
        assert result == {"apps": [], "bulletins": []}
    finally:
        await http_client.aclose()


def test_audit_sink_does_not_write_tokens(tmp_path):
    target = tmp_path / "audit.jsonl"
    AuditSink(str(target)).record(
        {
            "event": "mcp_tool_call",
            "principal": {"subject": "42"},
            "status": "success",
        }
    )
    content = target.read_text(encoding="utf-8")
    assert '"event":"mcp_tool_call"' in content
    assert "access_token" not in content
    assert "user-token" not in content
