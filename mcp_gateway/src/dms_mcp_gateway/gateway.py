"""MCP tools and DMS API adapter.

The gateway deliberately keeps the first release read-only. It delegates
authorization and data filtering to the DMS APIs instead of accepting a user
identifier, role, or department as a tool argument.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any, Mapping

import httpx
from fastmcp import FastMCP
from fastmcp.server.auth import AccessToken, TokenVerifier
from fastmcp.server.dependencies import get_access_token
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .audit import AuditSink


DEFAULT_DMS_BASE_URL = "http://127.0.0.1:8000"
DEFAULT_TIMEOUT_SECONDS = 15.0
MAX_SEARCH_LIMIT = 8
MAX_TASK_LIMIT = 100
MAX_CATALOG_LIMIT = 80
MAX_REQUISITION_LIMIT = 50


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
    auth_mode: str = "service"
    iam_exchange_path: str = "/api/iam/auth/token-login/"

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
            auth_mode=os.getenv("DMS_AUTH_MODE", "service").strip().lower() or "service",
            iam_exchange_path=os.getenv("DMS_IAM_EXCHANGE_PATH", "/api/iam/auth/token-login/").strip()
            or "/api/iam/auth/token-login/",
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

    @staticmethod
    def _error_from_response(response: httpx.Response) -> DmsGatewayError | None:
        if response.status_code in {401, 403}:
            return DmsGatewayError(
                "DMS_AUTH_REQUIRED",
                "DMS API requires an authenticated token; check the MCP identity or DMS API token configuration.",
            )
        if response.status_code >= 400:
            return DmsGatewayError(
                "DMS_UPSTREAM_ERROR",
                f"DMS API request failed with HTTP {response.status_code}; check the gateway configuration.",
            )
        return None

    def _headers(self, api_token: str | None = None) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        token = self.settings.api_token if api_token is None else api_token
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    async def _request(
        self,
        method: str,
        path: str,
        params: Mapping[str, Any] | None = None,
        json_body: Mapping[str, Any] | None = None,
        api_token: str | None = None,
    ) -> dict[str, Any]:
        client = self._http_client
        owns_client = client is None
        if client is None:
            client = httpx.AsyncClient(
                base_url=self.settings.base_url,
                timeout=self.settings.timeout_seconds,
                follow_redirects=False,
            )
        try:
            response = await client.request(
                method,
                path,
                params=params,
                json=json_body,
                headers=self._headers(api_token),
            )
            error = self._error_from_response(response)
            if error is not None:
                raise error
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

    async def _get(
        self,
        path: str,
        params: Mapping[str, Any] | None = None,
        api_token: str | None = None,
    ) -> dict[str, Any]:
        return await self._request("GET", path, params=params, api_token=api_token)

    async def _post_json(
        self,
        path: str,
        json_body: Mapping[str, Any],
        api_token: str | None = None,
    ) -> dict[str, Any]:
        return await self._request("POST", path, json_body=json_body, api_token=api_token)

    @staticmethod
    def _data(payload: dict[str, Any]) -> dict[str, Any]:
        data = payload.get("data", payload)
        if not isinstance(data, dict):
            raise DmsGatewayError("DMS_INVALID_RESPONSE", "DMS API returned an unexpected data shape.")
        return data

    async def search_workspace(self, query: str, api_token: str | None = None) -> dict[str, Any]:
        payload = await self._get("/api/portal/workspace/search/", {"q": query}, api_token)
        return self._data(payload)

    async def list_tasks(
        self,
        tab: str,
        source: str,
        limit: int,
        offset: int,
        api_token: str | None = None,
    ) -> dict[str, Any]:
        payload = await self._get(
            "/api/portal/task-center/",
            {"tab": tab, "source": source, "limit": limit, "offset": offset},
            api_token,
        )
        return self._data(payload)

    async def list_sources(self, api_token: str | None = None) -> dict[str, Any]:
        payload = await self._get("/api/sso_app_links/source-registry/", api_token=api_token)
        return self._data(payload)

    async def capability_probe(self, query: str = "", api_token: str | None = None) -> dict[str, Any]:
        payload = await self._post_json(
            "/api/agent-runtime/capability-probe/",
            {"query": query, "mode": "dry_run"},
            api_token=api_token,
        )
        return self._data(payload)

    async def list_supply_catalog(
        self,
        query: str,
        limit: int,
        api_token: str | None = None,
    ) -> dict[str, Any]:
        payload = await self._get(
            "/api/office-supplies/catalog/options/",
            {"search": query, "limit": limit},
            api_token,
        )
        data = payload.get("data", payload)
        if not isinstance(data, list):
            raise DmsGatewayError("DMS_INVALID_RESPONSE", "DMS API returned an unexpected data shape.")
        return {"items": data, "count": len(data), "has_more": len(data) >= limit}

    async def list_requisitions(
        self,
        limit: int,
        offset: int,
        api_token: str | None = None,
    ) -> dict[str, Any]:
        page = offset // limit + 1
        payload = await self._get(
            "/api/office-supplies/requisitions/",
            {"page": page, "limit": limit},
            api_token,
        )
        data = payload.get("data", payload)
        if isinstance(data, list):
            items = data
            total = int(payload.get("total", len(items)))
        elif isinstance(data, dict):
            items = data.get("items", data.get("results", []))
            total = int(data.get("total", data.get("count", payload.get("total", len(items)))))
        else:
            raise DmsGatewayError("DMS_INVALID_RESPONSE", "DMS API returned an unexpected data shape.")
        if not isinstance(items, list):
            raise DmsGatewayError("DMS_INVALID_RESPONSE", "DMS API returned an unexpected item shape.")
        return {
            "offset": offset,
            "limit": limit,
            "total": total,
            "count": len(items),
            "has_more": offset + len(items) < total,
            "next_offset": offset + len(items) if offset + len(items) < total else None,
            "items": items,
        }

    async def get_current_user(self, api_token: str) -> dict[str, Any]:
        """Validate a caller token against DMS and return its low-sensitivity identity."""
        payload = await self._get("/api/system/user/user_info/", api_token=api_token)
        return self._data(payload)

    async def exchange_iam_token(self, iam_token: str) -> dict[str, Any]:
        """Exchange an existing IAM ticket for a short-lived DMS JWT."""
        payload = await self._post_json(
            self.settings.iam_exchange_path,
            {"tokenId": iam_token},
            api_token="",
        )
        data = self._data(payload)
        access = str(data.get("access") or "").strip()
        if not access:
            raise DmsGatewayError("DMS_TOKEN_EXCHANGE_FAILED", "DMS IAM exchange returned no access token.")
        return {"access_token": access, "user": data.get("user") or {}}


def _build_access_token(token: str, user: dict[str, Any], auth_source: str) -> AccessToken | None:
    user_id = user.get("id")
    if not user_id:
        return None
    username = str(user.get("username") or user.get("name") or user_id)
    return AccessToken(
        token=token,
        client_id=f"dms-user:{user_id}",
        resource_owner=username,
        scopes=["dms:read"],
        claims={
            "sub": str(user_id),
            "dms_user_id": user_id,
            "username": user.get("username"),
            "dept_id": user.get("dept"),
            "role_ids": list(user.get("role") or []),
            "auth_source": auth_source,
        },
    )


class DmsUserTokenVerifier(TokenVerifier):
    """Validate MCP bearer tokens by asking DMS to resolve the current user."""

    def __init__(self, client: DmsApiClient) -> None:
        super().__init__(required_scopes=["dms:read"])
        self.client = client

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            user = await self.client.get_current_user(token)
        except DmsGatewayError:
            return None
        return _build_access_token(token, user, "dms_jwt")


class IamTokenVerifier(TokenVerifier):
    """Exchange an opaque IAM ticket for a DMS JWT before tool execution."""

    def __init__(self, client: DmsApiClient) -> None:
        super().__init__(required_scopes=["dms:read"])
        self.client = client

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            exchange = await self.client.exchange_iam_token(token)
            dms_token = exchange["access_token"]
            user = await self.client.get_current_user(dms_token)
        except DmsGatewayError:
            return None
        return _build_access_token(dms_token, user, "iam_token")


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


class CapabilityProbeInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    query: str = Field(default="", max_length=200, description="Optional capability focus, such as 'RAGFlow' or '四层 Agent'.")


class OfficeSupplyCatalogInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    query: str = Field(default="", max_length=80, description="Optional name, brand, or specification keyword.")
    limit: int = Field(default=20, ge=1, le=MAX_CATALOG_LIMIT, description="Maximum rows to return.")


class OfficeSupplyRequisitionListInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    limit: int = Field(default=20, ge=1, le=MAX_REQUISITION_LIMIT, description="Maximum rows to return.")
    offset: int = Field(default=0, ge=0, description="Number of rows to skip.")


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


def _supply_result(data: dict[str, Any]) -> dict[str, Any]:
    allowed = ("id", "name", "category", "category_display", "brand", "spec", "quantity", "unit")
    items = []
    for item in data.get("items", []):
        if isinstance(item, dict):
            items.append({key: item.get(key) for key in allowed if key in item})
    return {"count": len(items), "has_more": bool(data.get("has_more")), "items": items}


def _requisition_result(data: dict[str, Any]) -> dict[str, Any]:
    allowed = (
        "id", "requisition_no", "applicant_name", "dept_name", "purpose",
        "status", "status_display", "stock_deducted", "flow_data_status", "create_datetime",
    )
    items = []
    for item in data.get("items", []):
        if isinstance(item, dict):
            items.append({key: item.get(key) for key in allowed if key in item})
    return {
        "offset": data.get("offset", 0),
        "limit": data.get("limit"),
        "total": data.get("total", len(items)),
        "count": len(items),
        "has_more": bool(data.get("has_more")),
        "next_offset": data.get("next_offset"),
        "items": items,
    }


def _safe_error(error: Exception) -> dict[str, str]:
    if isinstance(error, DmsGatewayError):
        return {"error": error.code, "message": error.message}
    return {"error": "MCP_TOOL_ERROR", "message": "The DMS MCP tool could not complete; check gateway logs."}


def _request_token(client: DmsApiClient) -> str | None:
    """Use the authenticated MCP token only in forwarded identity mode."""
    if client.settings.auth_mode != "forwarded":
        return client.settings.api_token or None
    access_token = get_access_token()
    return access_token.token if access_token else None


def _principal() -> dict[str, Any]:
    access_token = get_access_token()
    if access_token is None:
        return {"subject": None, "client_id": None}
    claims = access_token.claims or {}
    return {
        "subject": claims.get("sub") or access_token.resource_owner,
        "client_id": access_token.client_id,
        "dms_user_id": claims.get("dms_user_id"),
        "username": claims.get("username"),
    }


def _audit_tool_call(
    audit: AuditSink,
    tool_name: str,
    upstream_path: str,
    started_at: float,
    result: Mapping[str, Any],
) -> None:
    error_code = result.get("error")
    audit.record(
        {
            "event": "mcp_tool_call",
            "tool": tool_name,
            "upstream_path": upstream_path,
            "duration_ms": round((time.perf_counter() - started_at) * 1000, 2),
            "status": "error" if error_code else "success",
            "error_code": error_code,
            "principal": _principal(),
        }
    )


def create_server(
    client: DmsApiClient,
    auth_token: str = "",
    audit: AuditSink | None = None,
) -> FastMCP:
    """Create a FastMCP server with the read-only DMS tool set."""
    audit = audit or AuditSink.from_env()
    if auth_token:
        from fastmcp.server.auth import StaticTokenVerifier

        auth = StaticTokenVerifier(
            tokens={auth_token: {"sub": "dms-mcp-client", "client_id": "dms-mcp-client"}}
        )
        server = FastMCP("dms_mcp", auth=auth)
    elif client.settings.auth_mode == "iam_token":
        server = FastMCP("dms_mcp", auth=IamTokenVerifier(client))
    elif client.settings.auth_mode == "forwarded":
        server = FastMCP("dms_mcp", auth=DmsUserTokenVerifier(client))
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
        started_at = time.perf_counter()
        try:
            result = _portal_result(await client.search_workspace(params.query, _request_token(client)))
        except Exception as error:
            result = _safe_error(error)
        _audit_tool_call(audit, "dms_portal_search", "/api/portal/workspace/search/", started_at, result)
        return result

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
        started_at = time.perf_counter()
        try:
            data = await client.list_tasks(
                params.tab,
                params.source,
                params.limit,
                params.offset,
                _request_token(client),
            )
            result = _task_result(data, params)
        except Exception as error:
            result = _safe_error(error)
        _audit_tool_call(audit, "dms_task_center_list", "/api/portal/task-center/", started_at, result)
        return result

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
        started_at = time.perf_counter()
        try:
            result = await client.list_sources(_request_token(client))
        except Exception as error:
            result = _safe_error(error)
        _audit_tool_call(audit, "dms_source_registry_list", "/api/sso_app_links/source-registry/", started_at, result)
        return result

    @server.tool(
        name="dms_capability_probe",
        annotations={
            "title": "Probe DMS Agent Capabilities",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    )
    async def dms_capability_probe(params: CapabilityProbeInput) -> dict[str, Any]:
        """Inspect DMS Agent layers and registered capabilities in dry-run mode.

        The probe reads DMS metadata only. It does not call external MCP
        servers, submit business forms, or create durable memory.
        """
        started_at = time.perf_counter()
        try:
            result = await client.capability_probe(params.query, _request_token(client))
        except Exception as error:
            result = _safe_error(error)
        _audit_tool_call(audit, "dms_capability_probe", "/api/agent-runtime/capability-probe/", started_at, result)
        return result

    @server.tool(
        name="dms_office_supply_catalog_lookup",
        annotations={
            "title": "Lookup DMS Office Supply Catalog",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    )
    async def dms_office_supply_catalog_lookup(params: OfficeSupplyCatalogInput) -> dict[str, Any]:
        """Read a bounded, permission-scoped office supply catalog view."""
        started_at = time.perf_counter()
        try:
            result = _supply_result(await client.list_supply_catalog(params.query, params.limit, _request_token(client)))
        except Exception as error:
            result = _safe_error(error)
        _audit_tool_call(audit, "dms_office_supply_catalog_lookup", "/api/office-supplies/catalog/options/", started_at, result)
        return result

    @server.tool(
        name="dms_office_supply_requisition_list",
        annotations={
            "title": "List Permission-Scoped DMS Office Supply Requisitions",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    )
    async def dms_office_supply_requisition_list(params: OfficeSupplyRequisitionListInput) -> dict[str, Any]:
        """Read requisitions visible to the current DMS identity without mutation."""
        started_at = time.perf_counter()
        try:
            result = _requisition_result(
                await client.list_requisitions(params.limit, params.offset, _request_token(client))
            )
        except Exception as error:
            result = _safe_error(error)
        _audit_tool_call(audit, "dms_office_supply_requisition_list", "/api/office-supplies/requisitions/", started_at, result)
        return result

    return server
