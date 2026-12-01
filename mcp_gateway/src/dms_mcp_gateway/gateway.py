"""MCP tools and DMS API adapter.

The gateway deliberately keeps the first release read-only. It delegates
authorization and data filtering to the DMS APIs instead of accepting a user
identifier, role, or department as a tool argument.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Mapping

import httpx
from fastmcp import FastMCP
from pydantic import BaseModel, ConfigDict, Field, field_validator


DEFAULT_DMS_BASE_URL = "http://127.0.0.1:8000"
DEFAULT_TIMEOUT_SECONDS = 15.0
MAX_SEARCH_LIMIT = 8
MAX_TASK_LIMIT = 100


class DmsGatewayError(RuntimeError):
    """Safe, client-facing error that does not expose upstream response data."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class DmsGatewaySettings:
    base_url: str = DEFAULT_DMS_BASE_URL
    api_token: str = ""
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS

    @classmethod
    def from_env(cls) -> "DmsGatewaySettings":
        raw_timeout = os.getenv("DMS_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS))
        try:
            timeout = max(1.0, min(float(raw_timeout), 60.0))
        except ValueError:
            timeout = DEFAULT_TIMEOUT_SECONDS
        return cls(
            base_url=os.getenv("DMS_BASE_URL", DEFAULT_DMS_BASE_URL).rstrip("/"),
            api_token=os.getenv("DMS_API_TOKEN", "").strip(),
            timeout_seconds=timeout,
        )


class DmsApiClient:
    """Small async client for permission-scoped DMS read APIs."""

    def __init__(
        self,
        settings: DmsGatewaySettings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or DmsGatewaySettings.from_env()
        self._http_client = http_client

    async def close(self) -> None:
        if self._http_client is not None:
            await self._http_client.aclose()

    async def _get(self, path: str, params: Mapping[str, Any] | None = None) -> dict[str, Any]:
        headers = {"Accept": "application/json"}
        if self.settings.api_token:
            headers["Authorization"] = f"Bearer {self.settings.api_token}"
        client = self._http_client
        owns_client = client is None
        if client is None:
            client = httpx.AsyncClient(
                base_url=self.settings.base_url,
                timeout=self.settings.timeout_seconds,
                follow_redirects=False,
            )
        try:
            response = await client.get(path, params=params, headers=headers)
            if response.status_code in {401, 403}:
                raise DmsGatewayError(
                    "DMS_AUTH_REQUIRED",
                    "DMS API requires an authenticated service token; configure DMS_API_TOKEN or the SSO token bridge.",
                )
            if response.status_code >= 400:
                raise DmsGatewayError(
                    "DMS_UPSTREAM_ERROR",
                    f"DMS API request failed with HTTP {response.status_code}; check the gateway configuration.",
                )
            payload = response.json()
            if not isinstance(payload, dict):
                raise DmsGatewayError("DMS_INVALID_RESPONSE", "DMS API returned an unexpected response shape.")
            return payload
        except DmsGatewayError:
            raise
        except httpx.TimeoutException as exc:
            raise DmsGatewayError("DMS_TIMEOUT", "DMS API request timed out; retry the operation.") from exc
        except httpx.HTTPError as exc:
            raise DmsGatewayError("DMS_NETWORK_ERROR", "DMS API could not be reached; check the base URL.") from exc
        except ValueError as exc:
            raise DmsGatewayError("DMS_INVALID_RESPONSE", "DMS API returned invalid JSON.") from exc
        finally:
            if owns_client:
                await client.aclose()

    @staticmethod
    def _data(payload: dict[str, Any]) -> dict[str, Any]:
        data = payload.get("data", payload)
        if not isinstance(data, dict):
            raise DmsGatewayError("DMS_INVALID_RESPONSE", "DMS API returned an unexpected data shape.")
        return data

    async def search_workspace(self, query: str) -> dict[str, Any]:
        payload = await self._get("/api/portal/workspace/search/", {"q": query})
        return self._data(payload)

    async def list_tasks(self, tab: str, source: str, limit: int, offset: int) -> dict[str, Any]:
        payload = await self._get(
            "/api/portal/task-center/",
            {"tab": tab, "source": source, "limit": limit, "offset": offset},
        )
        return self._data(payload)

    async def list_sources(self) -> dict[str, Any]:
        payload = await self._get("/api/sso_app_links/source-registry/")
        return self._data(payload)


class PortalSearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    query: str = Field(
        ..., min_length=1, max_length=80,
        description="Portal search words, such as '耗材' or '采购审批'.",
    )

    @field_validator("query")
    @classmethod
    def validate_query(cls, value: str) -> str:
        if not value:
            raise ValueError("query cannot be blank")
        return value


class TaskCenterListInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    tab: str = Field(default="pending", description="Task tab: pending, initiated, or completed.")
    source: str = Field(default="", max_length=64, description="Optional source/system filter.")
    limit: int = Field(default=20, ge=1, le=MAX_TASK_LIMIT, description="Page size, maximum 100.")
    offset: int = Field(default=0, ge=0, description="Number of tasks to skip.")

    @field_validator("tab")
    @classmethod
    def validate_tab(cls, value: str) -> str:
        if value not in {"pending", "initiated", "completed"}:
            raise ValueError("tab must be pending, initiated, or completed")
        return value


def _portal_result(data: dict[str, Any]) -> dict[str, Any]:
    """Return low-sensitivity portal search fields; do not expose launch URLs."""
    apps = []
    for item in data.get("apps", []):
        if not isinstance(item, dict):
            continue
        apps.append(
            {
                key: item.get(key)
                for key in (
                    "id", "name", "system_code", "access_mode",
                    "release_state", "verification_status", "iam_target_system_id",
                )
                if key in item
            }
        )
    bulletins = [
        {key: item.get(key) for key in ("id", "title", "publish_at") if key in item}
        for item in data.get("bulletins", [])
        if isinstance(item, dict)
    ]
    return {"apps": apps[:MAX_SEARCH_LIMIT], "bulletins": bulletins[:MAX_SEARCH_LIMIT]}


def _task_result(data: dict[str, Any], input_data: TaskCenterListInput) -> dict[str, Any]:
    items = data.get("items", [])
    total = int(data.get("total", len(items)))
    count = len(items) if isinstance(items, list) else 0
    return {
        "tab": input_data.tab,
        "source": input_data.source,
        "offset": input_data.offset,
        "limit": input_data.limit,
        "total": total,
        "count": count,
        "has_more": bool(data.get("has_more", input_data.offset + count < total)),
        "next_offset": input_data.offset + count if input_data.offset + count < total else None,
        "counts": data.get("counts", {}),
        "items": items,
    }


def _safe_error(error: Exception) -> dict[str, str]:
    if isinstance(error, DmsGatewayError):
        return {"error": error.code, "message": error.message}
    return {"error": "MCP_TOOL_ERROR", "message": "The DMS MCP tool could not complete; check gateway logs."}


def create_server(client: DmsApiClient, auth_token: str = "") -> FastMCP:
    """Create a FastMCP server with the read-only DMS tool set."""
    if auth_token:
        from fastmcp.server.auth import StaticTokenVerifier

        auth = StaticTokenVerifier(
            tokens={auth_token: {"sub": "dms-mcp-client", "client_id": "dms-mcp-client"}}
        )
        server = FastMCP("dms_mcp", auth=auth)
    else:
        server = FastMCP("dms_mcp")

    @server.tool(
        name="dms_portal_search",
        annotations={
            "title": "Search DMS Portal",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    )
    async def dms_portal_search(params: PortalSearchInput) -> dict[str, Any]:
        """Search permission-scoped portal applications and bulletins.

        The search is evaluated by DMS using the gateway service identity. The
        result intentionally excludes application launch URLs; use the portal
        UI for navigation after the user has confirmed the destination.
        """
        try:
            return _portal_result(await client.search_workspace(params.query))
        except Exception as error:
            return _safe_error(error)

    @server.tool(
        name="dms_task_center_list",
        annotations={
            "title": "List DMS Tasks",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    )
    async def dms_task_center_list(params: TaskCenterListInput) -> dict[str, Any]:
        """List permission-scoped pending, initiated, or completed DMS tasks.

        This is a read-only aggregation. It does not approve, reject, submit,
        or mutate a business document.
        """
        try:
            data = await client.list_tasks(params.tab, params.source, params.limit, params.offset)
            return _task_result(data, params)
        except Exception as error:
            return _safe_error(error)

    @server.tool(
        name="dms_source_registry_list",
        annotations={
            "title": "List DMS Source Capabilities",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    )
    async def dms_source_registry_list() -> dict[str, Any]:
        """List low-sensitivity applications and their registered capabilities."""
        try:
            return await client.list_sources()
        except Exception as error:
            return _safe_error(error)

    return server
