"""Read-only RAGFlow HTTP-to-MCP bridge.

The bridge keeps the RAGFlow API key inside the gateway process and exposes a
small, bounded MCP surface to DMS. It intentionally omits document upload,
delete, parse, chunk mutation, and chat-history writes.
"""

from __future__ import annotations

import asyncio
import os
import time
from dataclasses import dataclass
from typing import Any, Mapping

import httpx
from fastmcp import FastMCP
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .audit import AuditSink


DEFAULT_BASE_URL = "http://127.0.0.1:9380"
DEFAULT_TIMEOUT_SECONDS = 20.0
DEFAULT_RETRY_ATTEMPTS = 1
DEFAULT_RETRY_BACKOFF_SECONDS = 0.25
MAX_PAGE_SIZE = 100
MAX_CONTENT_LENGTH = 12000


class RagflowGatewayError(RuntimeError):
    """Safe, client-facing error without upstream response body or credentials."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class RagflowSettings:
    base_url: str = DEFAULT_BASE_URL
    api_key: str = ""
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    retry_attempts: int = DEFAULT_RETRY_ATTEMPTS
    retry_backoff_seconds: float = DEFAULT_RETRY_BACKOFF_SECONDS

    @classmethod
    def from_env(cls) -> "RagflowSettings":
        raw_timeout = os.getenv("RAGFLOW_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS))
        try:
            timeout = max(1.0, min(float(raw_timeout), 60.0))
        except ValueError:
            timeout = DEFAULT_TIMEOUT_SECONDS
        raw_attempts = os.getenv("RAGFLOW_RETRY_ATTEMPTS", str(DEFAULT_RETRY_ATTEMPTS))
        try:
            retry_attempts = min(max(int(raw_attempts), 0), 3)
        except ValueError:
            retry_attempts = DEFAULT_RETRY_ATTEMPTS
        raw_backoff = os.getenv("RAGFLOW_RETRY_BACKOFF_SECONDS", str(DEFAULT_RETRY_BACKOFF_SECONDS))
        try:
            retry_backoff_seconds = min(max(float(raw_backoff), 0.0), 5.0)
        except ValueError:
            retry_backoff_seconds = DEFAULT_RETRY_BACKOFF_SECONDS
        return cls(
            base_url=os.getenv("RAGFLOW_BASE_URL", DEFAULT_BASE_URL).rstrip("/"),
            api_key=(os.getenv("RAGFLOW_API_KEY") or os.getenv("DMS_RAGFLOW_API_KEY") or "").strip(),
            timeout_seconds=timeout,
            retry_attempts=retry_attempts,
            retry_backoff_seconds=retry_backoff_seconds,
        )


def _safe_identifier(value: str, field_name: str) -> str:
    value = str(value or "").strip()
    if not value or len(value) > 128 or not all(char.isalnum() or char in "_-" for char in value):
        raise ValueError(f"{field_name} must be an alphanumeric identifier")
    return value


def _bounded_page(page: int, page_size: int) -> tuple[int, int]:
    return max(1, min(int(page), 100000)), max(1, min(int(page_size), MAX_PAGE_SIZE))


def _data(payload: dict[str, Any]) -> Any:
    return payload.get("data", payload)


def _items(data: Any, *keys: str) -> list[dict[str, Any]]:
    if isinstance(data, list):
        values = data
    elif isinstance(data, dict):
        values = []
        for key in keys:
            if isinstance(data.get(key), list):
                values = data[key]
                break
    else:
        values = []
    return [item for item in values if isinstance(item, dict)]


def _safe_content(value: Any) -> str:
    return str(value or "").strip()[:MAX_CONTENT_LENGTH]


def _safe_chunk(item: dict[str, Any]) -> dict[str, Any]:
    allowed = (
        "id", "chunk_id", "document_id", "doc_id", "document_keyword", "docnm_kwd",
        "content", "content_with_weight", "highlight", "important_keywords", "positions",
        "available", "page", "page_num", "page_number", "similarity", "score",
        "vector_similarity", "dataset_id", "dataset_name", "document_name",
    )
    result = {key: item.get(key) for key in allowed if key in item}
    for key in ("content", "content_with_weight", "highlight"):
        if key in result:
            result[key] = _safe_content(result[key])
    return result


class RagflowApiClient:
    """Small async client for the official read-only RAGFlow HTTP APIs."""

    def __init__(
        self,
        settings: RagflowSettings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or RagflowSettings.from_env()
        self._http_client = http_client

    async def close(self) -> None:
        if self._http_client is not None:
            await self._http_client.aclose()

    def _headers(self) -> dict[str, str]:
        if not self.settings.api_key:
            raise RagflowGatewayError("RAGFLOW_API_KEY_MISSING", "RAGFlow API Key 尚未注入网关环境。")
        return {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.settings.api_key}",
        }

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json_body: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        client = self._http_client
        owns_client = client is None
        try:
            retry_attempts = min(max(int(self.settings.retry_attempts), 0), 3)
        except (TypeError, ValueError):
            retry_attempts = DEFAULT_RETRY_ATTEMPTS
        try:
            retry_backoff = min(max(float(self.settings.retry_backoff_seconds), 0.0), 5.0)
        except (TypeError, ValueError):
            retry_backoff = DEFAULT_RETRY_BACKOFF_SECONDS
        if client is None:
            client = httpx.AsyncClient(
                base_url=self.settings.base_url,
                timeout=self.settings.timeout_seconds,
                follow_redirects=False,
            )
        try:
            for attempt in range(retry_attempts + 1):
                try:
                    response = await client.request(method, path, params=params, json=json_body, headers=self._headers())
                    if response.status_code in {401, 403}:
                        raise RagflowGatewayError("RAGFLOW_AUTH_FAILED", "RAGFlow API Key 无效或无权访问当前资源。")
                    if response.status_code == 429 or response.status_code >= 500:
                        raise RagflowGatewayError("RAGFLOW_UPSTREAM_RETRYABLE", f"RAGFlow 服务返回 HTTP {response.status_code}，请稍后重试。")
                    if response.status_code >= 400:
                        raise RagflowGatewayError("RAGFLOW_HTTP_ERROR", f"RAGFlow 服务返回 HTTP {response.status_code}。")
                    try:
                        payload = response.json()
                    except ValueError as exc:
                        raise RagflowGatewayError("RAGFLOW_INVALID_RESPONSE", "RAGFlow 返回了无法解析的 JSON。") from exc
                    if not isinstance(payload, dict):
                        raise RagflowGatewayError("RAGFLOW_INVALID_RESPONSE", "RAGFlow 返回的数据结构无效。")
                    code = payload.get("code")
                    if code not in (None, 0, "0"):
                        raise RagflowGatewayError("RAGFLOW_API_ERROR", "RAGFlow API 返回业务错误，请检查资源权限和配置。")
                    return payload
                except RagflowGatewayError as exc:
                    if exc.code != "RAGFLOW_UPSTREAM_RETRYABLE" or attempt >= retry_attempts:
                        raise
                except httpx.TimeoutException as exc:
                    if attempt >= retry_attempts:
                        raise RagflowGatewayError("RAGFLOW_TIMEOUT", "RAGFlow 请求超时，请检查服务健康状态。") from exc
                except httpx.HTTPError as exc:
                    if attempt >= retry_attempts:
                        raise RagflowGatewayError("RAGFLOW_UNAVAILABLE", "无法连接 RAGFlow 服务，请检查地址和网络。") from exc
                await asyncio.sleep(retry_backoff * (2**attempt))
            raise RagflowGatewayError("RAGFLOW_UNAVAILABLE", "RAGFlow 请求未完成，请稍后重试。")
        finally:
            if owns_client:
                await client.aclose()

    async def list_datasets(self, page: int, page_size: int) -> dict[str, Any]:
        page, page_size = _bounded_page(page, page_size)
        payload = await self._request(
            "GET",
            "/api/v1/datasets",
            params={"page": page, "page_size": page_size, "include_parsing_status": "true"},
        )
        data = _data(payload)
        items = _items(data)
        safe_items = [
            {
                key: item.get(key)
                for key in (
                    "id", "name", "description", "document_count", "chunk_count", "token_num", "status",
                    "permission", "create_date", "update_date", "unstart_count", "running_count",
                    "cancel_count", "done_count", "fail_count",
                )
                if key in item
            }
            for item in items
        ]
        total = data.get("total_datasets", len(safe_items)) if isinstance(data, dict) else len(safe_items)
        return {"items": safe_items, "count": len(safe_items), "total": int(total), "page": page, "page_size": page_size, "has_more": page * page_size < int(total)}

    async def list_chats(self, page: int, page_size: int) -> dict[str, Any]:
        page, page_size = _bounded_page(page, page_size)
        payload = await self._request("GET", "/api/v1/chats", params={"page": page, "page_size": page_size})
        data = _data(payload)
        items = _items(data, "chats")
        safe_items = [
            {
                key: item.get(key)
                for key in ("id", "name", "description", "dataset_ids", "kb_names", "language", "llm_id", "create_date", "update_date")
                if key in item
            }
            for item in items
        ]
        total = data.get("total_chats", len(safe_items)) if isinstance(data, dict) else len(safe_items)
        return {"items": safe_items, "count": len(safe_items), "total": int(total), "page": page, "page_size": page_size, "has_more": page * page_size < int(total)}

    async def list_documents(self, dataset_id: str, page: int, page_size: int, keywords: str = "") -> dict[str, Any]:
        dataset_id = _safe_identifier(dataset_id, "dataset_id")
        page, page_size = _bounded_page(page, page_size)
        payload = await self._request(
            "GET",
            f"/api/v1/datasets/{dataset_id}/documents",
            params={"page": page, "page_size": page_size, **({"keywords": keywords[:200]} if keywords else {})},
        )
        data = _data(payload)
        items = _items(data, "docs", "documents")
        safe_items = [
            {
                key: item.get(key)
                for key in ("id", "name", "type", "suffix", "size", "run", "progress", "chunk_count", "create_date", "update_date", "thumbnail")
                if key in item
            }
            for item in items
        ]
        total = data.get("total_docs", data.get("total_documents", len(safe_items))) if isinstance(data, dict) else len(safe_items)
        return {"dataset_id": dataset_id, "items": safe_items, "count": len(safe_items), "total": int(total), "page": page, "page_size": page_size, "has_more": page * page_size < int(total)}

    async def list_chunks(self, dataset_id: str, document_id: str, page: int, page_size: int, keywords: str = "") -> dict[str, Any]:
        dataset_id = _safe_identifier(dataset_id, "dataset_id")
        document_id = _safe_identifier(document_id, "document_id")
        page, page_size = _bounded_page(page, page_size)
        payload = await self._request(
            "GET",
            f"/api/v1/datasets/{dataset_id}/documents/{document_id}/chunks",
            params={"page": page, "page_size": page_size, **({"keywords": keywords[:500]} if keywords else {})},
        )
        data = _data(payload)
        items = _items(data, "chunks")
        safe_items = [_safe_chunk(item) for item in items]
        total = data.get("total_chunks", len(safe_items)) if isinstance(data, dict) else len(safe_items)
        return {"dataset_id": dataset_id, "document_id": document_id, "chunks": safe_items, "count": len(safe_items), "total": int(total), "page": page, "page_size": page_size, "has_more": page * page_size < int(total)}

    async def retrieval(
        self,
        question: str,
        dataset_ids: list[str],
        document_ids: list[str],
        page: int,
        page_size: int,
        top_k: int,
    ) -> dict[str, Any]:
        question = str(question or "").strip()[:2000]
        if not question:
            raise RagflowGatewayError("RAGFLOW_QUERY_INVALID", "检索问题不能为空。")
        scoped_datasets = [_safe_identifier(item, "dataset_id") for item in dataset_ids[:20]]
        scoped_documents = [_safe_identifier(item, "document_id") for item in document_ids[:20]]
        if not scoped_datasets:
            raise RagflowGatewayError("RAGFLOW_DATASET_REQUIRED", "RAGFlow 检索至少需要一个知识库 ID。")
        page, page_size = _bounded_page(page, page_size)
        top_k = max(1, min(int(top_k), 1024))
        payload = await self._request(
            "POST",
            "/api/v1/retrieval",
            json_body={
                "question": question,
                "dataset_ids": scoped_datasets,
                "document_ids": scoped_documents,
                "page": page,
                "page_size": page_size,
                "knn_top_k": top_k,
                "rerank_candidates_count": max(page * page_size, 64),
                "highlight": True,
            },
        )
        data = _data(payload)
        chunks = _items(data, "chunks")
        return {
            "question": question,
            "dataset_ids": scoped_datasets,
            "document_ids": scoped_documents,
            "chunks": [_safe_chunk(item) for item in chunks],
            "count": len(chunks),
            "total": int(data.get("total", data.get("total_chunks", len(chunks))) if isinstance(data, dict) else len(chunks)),
            "page": page,
            "page_size": page_size,
        }

    async def chat_completion(self, chat_id: str, question: str) -> dict[str, Any]:
        chat_id = _safe_identifier(chat_id, "chat_id")
        question = str(question or "").strip()[:2000]
        if not question:
            raise RagflowGatewayError("RAGFLOW_QUERY_INVALID", "问题不能为空。")
        payload = await self._request(
            "POST",
            "/api/v1/chat/completions",
            json_body={
                "chat_id": chat_id,
                "stream": False,
                "store_history_messages": False,
                "messages": [{"role": "user", "content": question}],
            },
        )
        data = _data(payload)
        if not isinstance(data, dict):
            data = payload
        answer = str(data.get("answer") or data.get("content") or "").strip()
        choices = data.get("choices") if isinstance(data.get("choices"), list) else []
        if not answer and choices and isinstance(choices[0], dict):
            message = choices[0].get("message") if isinstance(choices[0].get("message"), dict) else {}
            answer = str(message.get("content") or "").strip()
        reference = data.get("reference") if isinstance(data.get("reference"), dict) else {}
        raw_chunks = reference.get("chunks", []) if isinstance(reference, dict) else []
        if isinstance(raw_chunks, dict):
            raw_chunks = list(raw_chunks.values())
        return {
            "chat_id": chat_id,
            "answer": answer,
            "reference": {
                "chunks": [_safe_chunk(item) for item in raw_chunks if isinstance(item, dict)],
            },
        }


class PageInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page: int = Field(default=1, ge=1, le=100000)
    page_size: int = Field(default=30, ge=1, le=MAX_PAGE_SIZE)


class DatasetInput(PageInput):
    pass


class DocumentInput(PageInput):
    dataset_id: str = Field(..., min_length=1, max_length=128)
    keywords: str = Field(default="", max_length=200)

    @field_validator("dataset_id")
    @classmethod
    def validate_dataset_id(cls, value: str) -> str:
        return _safe_identifier(value, "dataset_id")


class ChunkInput(PageInput):
    dataset_id: str = Field(..., min_length=1, max_length=128)
    document_id: str = Field(..., min_length=1, max_length=128)
    keywords: str = Field(default="", max_length=500)

    @field_validator("dataset_id", "document_id")
    @classmethod
    def validate_identifier(cls, value: str, info) -> str:
        return _safe_identifier(value, info.field_name)


class RetrievalInput(PageInput):
    question: str = Field(..., min_length=1, max_length=2000)
    dataset_ids: list[str] = Field(default_factory=list, max_length=20)
    document_ids: list[str] = Field(default_factory=list, max_length=20)
    top_k: int = Field(default=64, ge=1, le=1024)

    @field_validator("dataset_ids", "document_ids")
    @classmethod
    def validate_ids(cls, value: list[str], info) -> list[str]:
        return [_safe_identifier(item, info.field_name[:-1]) for item in value]


class ChatInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chat_id: str = Field(..., min_length=1, max_length=128)
    question: str = Field(..., min_length=1, max_length=2000)

    @field_validator("chat_id")
    @classmethod
    def validate_chat_id(cls, value: str) -> str:
        return _safe_identifier(value, "chat_id")


def _safe_error(error: Exception) -> dict[str, str]:
    if isinstance(error, RagflowGatewayError):
        return {"error": error.code, "message": error.message}
    return {"error": "RAGFLOW_TOOL_ERROR", "message": "RAGFlow MCP 工具调用失败，请查看网关日志。"}


def _audit_tool_call(audit: AuditSink, tool_name: str, path: str, started_at: float, result: Mapping[str, Any]) -> None:
    audit.record({
        "event": "mcp_tool_call",
        "tool": tool_name,
        "upstream_path": path,
        "duration_ms": round((time.perf_counter() - started_at) * 1000, 2),
        "status": "error" if result.get("error") else "success",
        "error_code": result.get("error"),
        "provider": "ragflow",
    })


def create_ragflow_server(client: RagflowApiClient, auth_token: str, audit: AuditSink | None = None) -> FastMCP:
    """Create a protected, read-only MCP server backed by RAGFlow HTTP APIs."""
    if not auth_token:
        raise ValueError("MCP_AUTH_TOKEN is required for the RAGFlow gateway")
    from fastmcp.server.auth import StaticTokenVerifier

    server = FastMCP(
        "ragflow_mcp",
        auth=StaticTokenVerifier(tokens={auth_token: {"sub": "dms-ragflow-gateway", "client_id": "dms-ragflow-gateway"}}),
    )
    audit = audit or AuditSink.from_env()

    @server.tool(name="ragflow_list_datasets", annotations={"title": "List RAGFlow Datasets", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True})
    async def ragflow_list_datasets(page: int = 1, page_size: int = 30) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            params = page if isinstance(page, DatasetInput) else DatasetInput(page=page, page_size=page_size)
            result = await client.list_datasets(params.page, params.page_size)
        except Exception as error:
            result = _safe_error(error)
        _audit_tool_call(audit, "ragflow_list_datasets", "/api/v1/datasets", started, result)
        return result

    @server.tool(name="ragflow_list_chats", annotations={"title": "List RAGFlow Chat Assistants", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True})
    async def ragflow_list_chats(page: int = 1, page_size: int = 30) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            params = page if isinstance(page, DatasetInput) else DatasetInput(page=page, page_size=page_size)
            result = await client.list_chats(params.page, params.page_size)
        except Exception as error:
            result = _safe_error(error)
        _audit_tool_call(audit, "ragflow_list_chats", "/api/v1/chats", started, result)
        return result

    @server.tool(name="ragflow_list_documents", annotations={"title": "List RAGFlow Documents", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True})
    async def ragflow_list_documents(
        dataset_id: str,
        page: int = 1,
        page_size: int = 30,
        keywords: str = "",
    ) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            params = (
                dataset_id
                if isinstance(dataset_id, DocumentInput)
                else DocumentInput(dataset_id=dataset_id, page=page, page_size=page_size, keywords=keywords)
            )
            result = await client.list_documents(params.dataset_id, params.page, params.page_size, params.keywords)
        except Exception as error:
            result = _safe_error(error)
        _audit_tool_call(audit, "ragflow_list_documents", "/api/v1/datasets/{dataset_id}/documents", started, result)
        return result

    @server.tool(name="ragflow_list_document_chunks", annotations={"title": "Preview RAGFlow Document Chunks", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True})
    async def ragflow_list_document_chunks(
        dataset_id: str,
        document_id: str,
        page: int = 1,
        page_size: int = 30,
        keywords: str = "",
    ) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            params = (
                dataset_id
                if isinstance(dataset_id, ChunkInput)
                else ChunkInput(
                    dataset_id=dataset_id,
                    document_id=document_id,
                    page=page,
                    page_size=page_size,
                    keywords=keywords,
                )
            )
            result = await client.list_chunks(params.dataset_id, params.document_id, params.page, params.page_size, params.keywords)
        except Exception as error:
            result = _safe_error(error)
        _audit_tool_call(audit, "ragflow_list_document_chunks", "/api/v1/datasets/{dataset_id}/documents/{document_id}/chunks", started, result)
        return result

    @server.tool(name="ragflow_retrieval", annotations={"title": "Retrieve RAGFlow Knowledge Chunks", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True})
    async def ragflow_retrieval(
        question: str,
        dataset_ids: list[str],
        document_ids: list[str] | None = None,
        page: int = 1,
        page_size: int = 6,
        top_k: int = 64,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            params = (
                question
                if isinstance(question, RetrievalInput)
                else RetrievalInput(
                    question=question,
                    dataset_ids=dataset_ids,
                    document_ids=document_ids or [],
                    page=page,
                    page_size=page_size,
                    top_k=top_k,
                )
            )
            result = await client.retrieval(params.question, params.dataset_ids, params.document_ids, params.page, params.page_size, params.top_k)
        except Exception as error:
            result = _safe_error(error)
        _audit_tool_call(audit, "ragflow_retrieval", "/api/v1/retrieval", started, result)
        return result

    @server.tool(name="ragflow_chat_completion", annotations={"title": "Ask RAGFlow Chat Assistant", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True})
    async def ragflow_chat_completion(chat_id: str, question: str) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            params = question if isinstance(question, ChatInput) else ChatInput(chat_id=chat_id, question=question)
            result = await client.chat_completion(params.chat_id, params.question)
        except Exception as error:
            result = _safe_error(error)
        _audit_tool_call(audit, "ragflow_chat_completion", "/api/v1/chat/completions", started, result)
        return result

    return server
