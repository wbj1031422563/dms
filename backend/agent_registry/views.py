import json
import os
import time
from pathlib import Path

from django.conf import settings
from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from dvadmin.utils.json_response import DetailResponse, ErrorResponse

from agent_runtime.models import AgentRun
from sso_apps.capability_catalog import build_capability_catalog_summary

from .models import AgentDefinition, McpInvocation, McpServer, McpTool, ProcessAction, ProcessActionGrant, ProcessActionGrantAudit
from sso_apps.models import SsoAppCapabilityInvocation
from .mcp_client import McpClientError, call_registered_mcp_tool, mcp_circuit_status, probe_mcp_server
from .management.commands.check_control_plane_manifest import build_sync_plan, compare_manifest
from .management.commands.export_control_plane_manifest import build_manifest
from .permissions import AgentRegistryAdminPermission
from .serializers import (
    AgentDefinitionSerializer,
    McpServerSerializer,
    McpInvocationSerializer,
    McpToolSerializer,
    ProcessActionGrantSerializer,
    ProcessActionGrantAuditSerializer,
    ProcessActionSerializer,
)


def _server_serializer(server):
    data = McpServerSerializer(server, context={"request": None}).data
    data["tools"] = McpToolSerializer(server.tools.all(), many=True).data
    data["tool_count"] = len(data["tools"])
    data["circuit"] = mcp_circuit_status(server)
    return data


def _action_serializer(action):
    data = ProcessActionSerializer(action).data
    data["grants"] = ProcessActionGrantSerializer(action.grants.all(), many=True).data
    return data


def _grant_snapshot(grant):
    return {
        "action_code": grant.action.action_code if grant.action_id and grant.action else "",
        "action_name": grant.action.name if grant.action_id and grant.action else "",
        "subject_type": grant.subject_type,
        "subject_key": grant.subject_key,
        "effect": grant.effect,
        "scope": grant.scope or {},
        "status": grant.status,
        "expires_at": grant.expires_at.isoformat() if grant.expires_at else None,
        "description": grant.description or "",
    }


def _record_grant_audit(grant, actor, event, before=None):
    snapshot = _grant_snapshot(grant)
    before = before or {}
    changes = {
        field: {"before": before.get(field), "after": snapshot.get(field)}
        for field in ("subject_type", "subject_key", "effect", "scope", "status", "expires_at", "description")
        if field in before and before.get(field) != snapshot.get(field)
    }
    ProcessActionGrantAudit.objects.create(
        action=grant.action if grant.action_id else None,
        grant=grant,
        creator=actor,
        event=event,
        status_before=str(before.get("status") or ""),
        status_after=grant.status,
        changes=changes,
        snapshot=snapshot,
    )


def _remote_tool_policy(remote_tool):
    annotations = remote_tool.get("annotations") if isinstance(remote_tool.get("annotations"), dict) else {}
    if annotations.get("destructiveHint") is True:
        return "write", False
    if annotations.get("readOnlyHint") is True:
        return "readonly", True
    # An unannotated remote tool is not safe to expose to a model by default.
    return "confirm", False


def _sync_remote_tools(server, remote_tools, user):
    """Synchronize a probed MCP catalog without changing existing policies."""

    synced = []
    skipped = []
    for remote_tool in remote_tools:
        tool_code = str(remote_tool.get("name") or "").strip()
        if not tool_code or len(tool_code) > 96 or any(char.isupper() or char in " /\\:" for char in tool_code):
            skipped.append({"name": tool_code, "reason": "工具名不符合 DMS 工具标识规范"})
            continue
        inferred_risk, inferred_allow_agent = _remote_tool_policy(remote_tool)
        tool, created = McpTool.objects.update_or_create(
            server=server,
            tool_code=tool_code,
            defaults={
                "name": str(remote_tool.get("title") or remote_tool.get("name") or tool_code)[:128],
                "input_schema": remote_tool.get("inputSchema") if isinstance(remote_tool.get("inputSchema"), dict) else {},
                "remote_annotations": remote_tool.get("annotations") if isinstance(remote_tool.get("annotations"), dict) else {},
                "last_synced_at": timezone.now(),
                "description": str(remote_tool.get("description") or "")[:255],
            },
        )
        if created:
            tool.risk_level = inferred_risk
            tool.allow_agent = inferred_allow_agent
            tool.save(update_fields=("risk_level", "allow_agent", "update_datetime"))
            # Existing admin-edited policies are intentionally preserved.
            if tool.creator_id != user.id:
                tool.creator = user
                tool.save(update_fields=("creator", "update_datetime"))
        synced.append({"id": tool.id, "tool_code": tool.tool_code, "created": created, "risk_level": tool.risk_level, "allow_agent": tool.allow_agent})
    return synced, skipped


def _probe_server_catalog(server, user, *, sync_tools=True):
    started = time.monotonic()
    try:
        probe = probe_mcp_server(server)
    except McpClientError as exc:
        server.health_status = "unhealthy"
        server.last_health_checked_at = timezone.now()
        server.save(update_fields=("health_status", "last_health_checked_at", "update_datetime"))
        return {
            "ok": False,
            "error_code": exc.code,
            "error_message": exc.message,
            "duration_ms": max(0, int((time.monotonic() - started) * 1000)),
            "remote_tools": [],
            "synced_tools": [],
            "skipped_tools": [],
        }

    remote_tools = probe.get("tools", [])
    synced, skipped = _sync_remote_tools(server, remote_tools, user) if sync_tools else ([], [])
    server.health_status = "healthy"
    server.last_health_checked_at = timezone.now()
    server.save(update_fields=("health_status", "last_health_checked_at", "update_datetime"))
    return {
        "ok": True,
        "probe": {key: value for key, value in probe.items() if key != "tools"},
        "error_code": "",
        "error_message": "",
        "duration_ms": max(0, int((time.monotonic() - started) * 1000)),
        "remote_tools": remote_tools,
        "synced_tools": synced,
        "skipped_tools": skipped,
    }


class AgentRegistryCatalogView(APIView):
    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def get(self, request):
        agents = AgentDefinition.objects.all()
        servers = McpServer.objects.annotate(tool_count=Count("tools")).prefetch_related("tools")
        server_rows = list(servers)
        tools = McpTool.objects.select_related("server").all()
        actions = ProcessAction.objects.annotate(grant_count=Count("grants")).select_related("agent", "mcp_tool").prefetch_related("grants")
        running = AgentRun.objects.filter(status__in=("queued", "running")).count()
        active_servers = [server for server in server_rows if server.status == "active"]
        health_summary = {
            "total": len(server_rows),
            "active": len(active_servers),
            "healthy": sum(server.health_status == "healthy" for server in active_servers),
            "unknown": sum(server.health_status == "unknown" for server in active_servers),
            "unhealthy": sum(server.health_status == "unhealthy" for server in active_servers),
            "discoverable_readonly_tools": tools.filter(
                server__status="active",
                server__health_status="healthy",
                status="enabled",
                risk_level="readonly",
                allow_agent=True,
            ).count(),
        }
        subsystem_api_summary = build_capability_catalog_summary()
        subsystem_api_summary.update({
            "invocations_total": SsoAppCapabilityInvocation.objects.count(),
            "invocations_running": SsoAppCapabilityInvocation.objects.filter(status="running").count(),
            "invocations_failed": SsoAppCapabilityInvocation.objects.filter(status__in=("failed", "timeout")).count(),
        })
        return DetailResponse(
            data={
                "summary": {
                    "agents": agents.count(),
                    "published_agents": agents.filter(status="published", is_enabled=True).count(),
                    "mcp_servers": servers.count(),
                    "enabled_tools": tools.filter(status="enabled").count(),
                    "process_actions": actions.count(),
                    "published_actions": actions.filter(status="published", is_enabled=True).count(),
                    "running_runs": running,
                    "mcp_healthy": health_summary["healthy"],
                    "mcp_unknown": health_summary["unknown"],
                    "mcp_unhealthy": health_summary["unhealthy"],
                },
                "agents": AgentDefinitionSerializer(agents, many=True).data,
                "servers": [_server_serializer(server) for server in server_rows],
                "tools": McpToolSerializer(tools, many=True).data,
                "actions": [_action_serializer(action) for action in actions],
                "subsystem_api": subsystem_api_summary,
                "policy": {
                    "secrets_in_ui": False,
                    "write_tools_require_confirmation": True,
                    "process_actions_require_grants": True,
                    "streaming_runtime": "agent_runtime",
                    "mcp_allowed_hosts_configured": bool(getattr(settings, "MCP_CLIENT_ALLOWED_HOSTS", ())),
                    "rest_allowed_hosts_configured": bool(getattr(settings, "AGENT_ACTION_REST_ALLOWED_HOSTS", ())),
                    "mcp_require_https": bool(getattr(settings, "MCP_CLIENT_REQUIRE_HTTPS", False)),
                    "mcp_audit_fail_closed": bool(getattr(settings, "MCP_AUDIT_FAIL_CLOSED", True)),
                    "health_summary": health_summary,
                },
            }
        )


def _control_plane_manifest_path() -> Path | None:
    configured = str(
        os.getenv("DMS_CONTROL_PLANE_MANIFEST_PATH")
        or getattr(settings, "CONTROL_PLANE_MANIFEST_PATH", "")
        or ""
    ).strip()
    if configured:
        path = Path(configured).expanduser()
        if not path.is_absolute():
            path = Path(settings.BASE_DIR) / path
        return path

    # Local development can use the latest redacted snapshot tracked in Git;
    # production deployments should explicitly mount/configure one instead.
    inventory_dir = Path(settings.BASE_DIR).parent / "docs" / "database"
    candidates = sorted(inventory_dir.glob("dms-control-plane-inventory-*.json"))
    return candidates[-1] if candidates else None


def _read_control_plane_baseline() -> tuple[dict | None, dict]:
    path = _control_plane_manifest_path()
    if path is None:
        return None, {"available": False, "reason": "未配置脱敏控制面清单。"}
    if not path.is_file():
        return None, {"available": False, "reason": "脱敏控制面清单文件不存在。"}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None, {"available": False, "reason": "脱敏控制面清单无法读取或格式无效。"}
    if not isinstance(payload, dict):
        return None, {"available": False, "reason": "脱敏控制面清单格式无效。"}
    return payload, {
        "available": True,
        "file_name": path.name,
        "generated_at": str(payload.get("generated_at") or ""),
    }


class AgentRegistryControlPlaneView(APIView):
    """Expose a safe, read-only control-plane drift view for administrators."""

    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def get(self, request):
        expected, baseline = _read_control_plane_baseline()
        actual = build_manifest()
        if expected is None:
            return DetailResponse(
                data={
                    "status": "unconfigured",
                    "strict": True,
                    "baseline": baseline,
                    "current": {"generated_at": actual.get("generated_at", ""), "counts": actual.get("counts", {}), "missing_tables": actual.get("missing_tables", [])},
                    "comparison": None,
                    "sync_plan": {
                        "schema_version": "1.0",
                        "mode": "dry_run",
                        "write_enabled": False,
                        "requires_admin_confirmation": True,
                        "operations": [],
                    },
                }
            )
        strict = str(request.query_params.get("strict", "true")).strip().lower() not in {"0", "false", "no"}
        comparison = compare_manifest(expected, actual, strict=strict)
        return DetailResponse(
            data={
                "status": "healthy" if comparison["ok"] else "drift",
                "strict": strict,
                "baseline": baseline,
                "current": {"generated_at": actual.get("generated_at", ""), "counts": actual.get("counts", {}), "missing_tables": actual.get("missing_tables", [])},
                "comparison": comparison,
                "sync_plan": build_sync_plan(comparison),
            }
        )


class AgentDefinitionCollectionView(APIView):
    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def post(self, request):
        serializer = AgentDefinitionSerializer(data=request.data)
        if not serializer.is_valid():
            return ErrorResponse(msg=str(serializer.errors), code=4000, status=400)
        return DetailResponse(data=AgentDefinitionSerializer(serializer.save(creator=request.user)).data, msg="Agent 已登记")


class AgentDefinitionDetailView(APIView):
    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def patch(self, request, pk):
        instance = get_object_or_404(AgentDefinition, pk=pk)
        serializer = AgentDefinitionSerializer(instance, data=request.data, partial=True)
        if not serializer.is_valid():
            return ErrorResponse(msg=str(serializer.errors), code=4000, status=400)
        return DetailResponse(data=AgentDefinitionSerializer(serializer.save()).data, msg="Agent 已更新")

    def delete(self, request, pk):
        instance = get_object_or_404(AgentDefinition, pk=pk)
        instance.status = "disabled"
        instance.is_enabled = False
        instance.save(update_fields=["status", "is_enabled", "update_datetime"])
        return DetailResponse(data=AgentDefinitionSerializer(instance).data, msg="Agent 已停用")


class McpServerCollectionView(APIView):
    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def post(self, request):
        serializer = McpServerSerializer(data=request.data)
        if not serializer.is_valid():
            return ErrorResponse(msg=str(serializer.errors), code=4000, status=400)
        return DetailResponse(data=_server_serializer(serializer.save(creator=request.user)), msg="MCP 服务已登记")


class McpServerDetailView(APIView):
    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def patch(self, request, pk):
        instance = get_object_or_404(McpServer, pk=pk)
        serializer = McpServerSerializer(instance, data=request.data, partial=True)
        if not serializer.is_valid():
            return ErrorResponse(msg=str(serializer.errors), code=4000, status=400)
        server = serializer.save()
        if set(request.data).intersection({"endpoint_url", "transport", "auth_mode", "status"}):
            server.health_status = "unknown"
            server.last_health_checked_at = None
            server.save(update_fields=("health_status", "last_health_checked_at", "update_datetime"))
        return DetailResponse(data=_server_serializer(server), msg="MCP 服务已更新，连接配置变更后需重新健康探测")

    def delete(self, request, pk):
        instance = get_object_or_404(McpServer, pk=pk)
        instance.status = "disabled"
        instance.save(update_fields=["status", "update_datetime"])
        return DetailResponse(data=_server_serializer(instance), msg="MCP 服务已停用")


class McpServerProbeView(APIView):
    """Connect to one registered Streamable HTTP MCP and sync its tool catalog."""

    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def post(self, request, pk):
        server = get_object_or_404(McpServer, pk=pk)
        sync_tools = request.data.get("sync_tools", True)
        if isinstance(sync_tools, str):
            sync_tools = sync_tools.lower() in {"1", "true", "yes", "on"}
        result = _probe_server_catalog(server, request.user, sync_tools=sync_tools)
        if not result["ok"]:
            return ErrorResponse(msg=f"{result['error_code']}: {result['error_message']}", code=4000, status=400)
        return DetailResponse(
            data={
                "server": _server_serializer(server),
                "probe": result["probe"],
                "remote_tools": result["remote_tools"],
                "synced_tools": result["synced_tools"],
                "skipped_tools": result["skipped_tools"],
            },
            msg="MCP 服务连接成功，工具目录已同步" if sync_tools else "MCP 服务连接成功",
        )


class McpServerBulkProbeView(APIView):
    """Probe enabled/testing MCP servers without invoking business tools."""

    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def post(self, request):
        sync_tools = request.data.get("sync_tools", True)
        if isinstance(sync_tools, str):
            sync_tools = sync_tools.lower() in {"1", "true", "yes", "on"}
        server_ids = request.data.get("server_ids")
        queryset = McpServer.objects.filter(status__in=("active", "testing")).order_by("id")
        if isinstance(server_ids, list):
            valid_ids = [item for item in server_ids if isinstance(item, int) and item > 0]
            queryset = queryset.filter(pk__in=valid_ids)

        servers = list(queryset[:50])
        items = []
        for server in servers:
            result = _probe_server_catalog(server, request.user, sync_tools=sync_tools)
            items.append(
                {
                    "id": server.id,
                    "server_code": server.server_code,
                    "name": server.name,
                    "status": server.status,
                    "health_status": server.health_status,
                    "ok": result["ok"],
                    "error_code": result["error_code"],
                    "error_message": result["error_message"],
                    "duration_ms": result["duration_ms"],
                    "remote_tool_count": len(result["remote_tools"]),
                    "synced_tool_count": len(result["synced_tools"]),
                    "skipped_tool_count": len(result["skipped_tools"]),
                }
            )

        failed = sum(not item["ok"] for item in items)
        return DetailResponse(
            data={
                "items": items,
                "summary": {
                    "total": len(items),
                    "healthy": len(items) - failed,
                    "failed": failed,
                    "sync_tools": bool(sync_tools),
                    "limited": queryset.count() > len(items),
                },
            },
            msg="批量 MCP 健康探测完成" if not failed else f"批量探测完成，其中 {failed} 个服务异常",
        )


class McpToolCollectionView(APIView):
    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def post(self, request, server_id):
        data = dict(request.data)
        data["server"] = server_id
        serializer = McpToolSerializer(data=data)
        if not serializer.is_valid():
            return ErrorResponse(msg=str(serializer.errors), code=4000, status=400)
        return DetailResponse(data=McpToolSerializer(serializer.save(creator=request.user)).data, msg="MCP 工具已登记")


class McpToolDetailView(APIView):
    """管理员调整 MCP 工具的风险边界或启用状态。"""

    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def patch(self, request, pk):
        unsupported_fields = set(request.data.keys()) - {"risk_level", "status", "allow_agent"}
        if unsupported_fields:
            return ErrorResponse(
                msg=f"策略编辑仅允许修改 risk_level、status、allow_agent，不允许修改：{', '.join(sorted(unsupported_fields))}",
                code=4000,
                status=400,
            )
        tool = get_object_or_404(McpTool.objects.select_related("server"), pk=pk)
        serializer = McpToolSerializer(tool, data=request.data, partial=True)
        if not serializer.is_valid():
            return ErrorResponse(msg=str(serializer.errors), code=4000, status=400)
        tool = serializer.save()
        return DetailResponse(data=McpToolSerializer(tool).data, msg="MCP 工具策略已更新")


class McpToolInvokeView(APIView):
    """Admin verification endpoint for registered read-only MCP tools."""

    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def post(self, request, pk):
        tool = get_object_or_404(McpTool.objects.select_related("server"), pk=pk)
        if tool.risk_level != "readonly":
            return ErrorResponse(msg="验证入口只允许调用只读 MCP 工具；写入工具必须绑定 ProcessAction。", code=4000, status=400)
        arguments = request.data.get("arguments", {})
        if not isinstance(arguments, dict):
            return ErrorResponse(msg="arguments 必须是 JSON 对象。", code=4000, status=400)
        try:
            result = call_registered_mcp_tool(
                tool,
                arguments,
                user=request.user,
                request_id=str(request.headers.get("X-Request-ID") or "")[:96],
                trace_id=str(request.headers.get("X-Trace-ID") or "")[:96],
            )
        except McpClientError as exc:
            return ErrorResponse(msg=f"{exc.code}: {exc.message}", code=4000, status=400)
        return DetailResponse(
            data={"tool": McpToolSerializer(tool).data, "result": result},
            msg="只读 MCP 工具调用成功",
        )


class McpInvocationCollectionView(APIView):
    """Admin-only, redacted MCP invocation history for troubleshooting and governance."""

    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def get(self, request):
        try:
            limit = min(max(int(request.query_params.get("limit", 100)), 1), 200)
        except (TypeError, ValueError):
            limit = 100
        queryset = McpInvocation.objects.select_related("server", "tool", "actor").order_by("-id")
        status = str(request.query_params.get("status") or "").strip()
        source = str(request.query_params.get("source") or "").strip()
        trace_id = str(request.query_params.get("trace_id") or "").strip()
        run_id = str(request.query_params.get("run_id") or "").strip()
        if status:
            queryset = queryset.filter(status=status)
        if source:
            queryset = queryset.filter(source=source)
        if trace_id:
            queryset = queryset.filter(trace_id=trace_id[:96])
        if run_id:
            queryset = queryset.filter(run_id=run_id[:64])
        items = list(queryset[:limit])
        return DetailResponse(data={"items": McpInvocationSerializer(items, many=True).data, "count": len(items), "limit": limit, "filters": {"status": status, "source": source, "trace_id": trace_id, "run_id": run_id}})


class ProcessActionCollectionView(APIView):
    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def post(self, request):
        serializer = ProcessActionSerializer(data=request.data)
        if not serializer.is_valid():
            return ErrorResponse(msg=str(serializer.errors), code=4000, status=400)
        action = serializer.save(creator=request.user)
        return DetailResponse(data=_action_serializer(action), msg="流程动作已登记")


class ProcessActionDetailView(APIView):
    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def patch(self, request, pk):
        action = get_object_or_404(ProcessAction, pk=pk)
        serializer = ProcessActionSerializer(action, data=request.data, partial=True)
        if not serializer.is_valid():
            return ErrorResponse(msg=str(serializer.errors), code=4000, status=400)
        return DetailResponse(data=_action_serializer(serializer.save()), msg="流程动作已更新")

    def delete(self, request, pk):
        action = get_object_or_404(ProcessAction, pk=pk)
        action.status = "disabled"
        action.is_enabled = False
        action.save(update_fields=("status", "is_enabled", "update_datetime"))
        return DetailResponse(data=_action_serializer(action), msg="流程动作已停用")


class ProcessActionGrantCollectionView(APIView):
    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def post(self, request, action_id):
        action = get_object_or_404(ProcessAction, pk=action_id)
        serializer = ProcessActionGrantSerializer(data=request.data)
        if not serializer.is_valid():
            return ErrorResponse(msg=str(serializer.errors), code=4000, status=400)
        grant = serializer.save(action=action, creator=request.user)
        _record_grant_audit(grant, request.user, "created")
        return DetailResponse(data=ProcessActionGrantSerializer(grant).data, msg="流程动作授权已保存")


class ProcessActionGrantDetailView(APIView):
    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def patch(self, request, pk):
        grant = get_object_or_404(ProcessActionGrant, pk=pk)
        before = _grant_snapshot(grant)
        serializer = ProcessActionGrantSerializer(grant, data=request.data, partial=True)
        if not serializer.is_valid():
            return ErrorResponse(msg=str(serializer.errors), code=4000, status=400)
        updated = serializer.save()
        event = "enabled" if before.get("status") != updated.status and updated.status == "enabled" else "disabled" if before.get("status") != updated.status else "updated"
        _record_grant_audit(updated, request.user, event, before)
        return DetailResponse(data=ProcessActionGrantSerializer(updated).data, msg="流程动作授权已更新")

    def delete(self, request, pk):
        grant = get_object_or_404(ProcessActionGrant, pk=pk)
        before = _grant_snapshot(grant)
        grant.status = "disabled"
        grant.save(update_fields=("status", "update_datetime"))
        _record_grant_audit(grant, request.user, "disabled", before)
        return DetailResponse(data=ProcessActionGrantSerializer(grant).data, msg="流程动作授权已停用")


class ProcessActionGrantAuditCollectionView(APIView):
    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def get(self, request):
        try:
            limit = min(max(int(request.query_params.get("limit", 100)), 1), 200)
        except (TypeError, ValueError):
            limit = 100
        queryset = ProcessActionGrantAudit.objects.select_related("action", "grant", "creator").order_by("-id")
        grant_id = str(request.query_params.get("grant_id") or "").strip()
        action_id = str(request.query_params.get("action_id") or "").strip()
        event = str(request.query_params.get("event") or "").strip()
        if grant_id.isdigit():
            queryset = queryset.filter(grant_id=int(grant_id))
        if action_id.isdigit():
            queryset = queryset.filter(action_id=int(action_id))
        if event:
            queryset = queryset.filter(event=event)
        items = list(queryset[:limit])
        return DetailResponse(data={"items": ProcessActionGrantAuditSerializer(items, many=True).data, "count": len(items), "limit": limit})
