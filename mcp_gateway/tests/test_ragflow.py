from __future__ import annotations

import json

import httpx
import pytest

from dms_mcp_gateway.ragflow import DatasetInput, RagflowApiClient, RagflowSettings, create_ragflow_server


def _client(handler):
    transport = httpx.MockTransport(handler)
    http_client = httpx.AsyncClient(base_url="http://ragflow.test", transport=transport)
    settings = RagflowSettings(base_url="http://ragflow.test", api_key="secret-ragflow-key")
    return RagflowApiClient(settings=settings, http_client=http_client), http_client


@pytest.mark.asyncio
async def test_list_datasets_uses_bearer_key_and_returns_parsing_status():
    async def handler(request: httpx.Request):
        assert request.url.path == "/api/v1/datasets"
        assert request.url.params["include_parsing_status"] == "true"
        assert request.headers["authorization"] == "Bearer secret-ragflow-key"
        return httpx.Response(
            200,
            json={
                "code": 0,
                "data": [{"id": "ds-1", "name": "制度库", "done_count": 3, "parser_config": {"secret": "omit"}}],
                "total_datasets": 1,
            },
        )

    client, http_client = _client(handler)
    try:
        result = await client.list_datasets(1, 30)
        assert result["total"] == 1
        assert result["items"] == [{"id": "ds-1", "name": "制度库", "done_count": 3}]
    finally:
        await http_client.aclose()


@pytest.mark.asyncio
async def test_retryable_upstream_error_is_retried_once_with_bounded_backoff():
    attempts = 0

    async def handler(request: httpx.Request):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, json={"message": "temporary outage"})
        return httpx.Response(200, json={"code": 0, "data": [], "total_datasets": 0})

    transport = httpx.MockTransport(handler)
    http_client = httpx.AsyncClient(base_url="http://ragflow.test", transport=transport)
    settings = RagflowSettings(
        base_url="http://ragflow.test",
        api_key="secret-ragflow-key",
        retry_attempts=1,
        retry_backoff_seconds=0,
    )
    client = RagflowApiClient(settings=settings, http_client=http_client)
    try:
        result = await client.list_datasets(1, 30)
        assert result["total"] == 0
        assert attempts == 2
    finally:
        await http_client.aclose()


@pytest.mark.asyncio
async def test_retrieval_is_bounded_and_redacts_unlisted_fields():
    async def handler(request: httpx.Request):
        assert request.url.path == "/api/v1/retrieval"
        body = json.loads(request.content)
        assert body["dataset_ids"] == ["ds-1"]
        assert body["knn_top_k"] == 64
        return httpx.Response(
            200,
            json={
                "code": 0,
                "data": {
                    "chunks": [{"id": "chunk-1", "content": "相关制度内容", "tenant_id": "must-not-leak"}],
                    "total": 1,
                },
            },
        )

    client, http_client = _client(handler)
    try:
        result = await client.retrieval("耗材申请要求", ["ds-1"], [], 1, 6, 64)
        assert result["chunks"] == [{"id": "chunk-1", "content": "相关制度内容"}]
        assert "tenant_id" not in str(result)
    finally:
        await http_client.aclose()


@pytest.mark.asyncio
async def test_chat_completion_disables_history_and_keeps_references():
    async def handler(request: httpx.Request):
        assert request.url.path == "/api/v1/chat/completions"
        body = json.loads(request.content)
        assert body["chat_id"] == "chat-1"
        assert body["stream"] is False
        assert body["store_history_messages"] is False
        assert body["messages"][0]["role"] == "user"
        return httpx.Response(
            200,
            json={
                "code": 0,
                "data": {
                    "answer": "请先填写申请部门。",
                    "reference": {"chunks": [{"id": "chunk-1", "content": "引用内容", "docnm_kwd": "制度.pdf"}]},
                },
            },
        )

    client, http_client = _client(handler)
    try:
        result = await client.chat_completion("chat-1", "怎么申请？")
        assert result["answer"] == "请先填写申请部门。"
        assert result["reference"]["chunks"][0]["docnm_kwd"] == "制度.pdf"
    finally:
        await http_client.aclose()


@pytest.mark.asyncio
async def test_ragflow_server_exposes_only_read_tools():
    async def handler(request: httpx.Request):
        return httpx.Response(200, json={"code": 0, "data": []})

    client, http_client = _client(handler)
    try:
        server = create_ragflow_server(client, auth_token="mcp-gateway-token")
        tools = await server.get_tools()
        assert set(tools) == {
            "ragflow_list_datasets",
            "ragflow_list_chats",
            "ragflow_list_documents",
            "ragflow_list_document_chunks",
            "ragflow_retrieval",
            "ragflow_chat_completion",
        }
    finally:
        await http_client.aclose()


@pytest.mark.asyncio
async def test_ragflow_auth_error_is_safe():
    async def handler(request: httpx.Request):
        return httpx.Response(401, json={"message": "internal tenant details"})

    client, http_client = _client(handler)
    try:
        server = create_ragflow_server(client, auth_token="mcp-gateway-token")
        tools = await server.get_tools()
        result = await tools["ragflow_list_datasets"].fn(DatasetInput())
        assert result["error"] == "RAGFLOW_AUTH_FAILED"
        assert "tenant" not in result["message"]
    finally:
        await http_client.aclose()
