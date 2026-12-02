from django.conf import settings
from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from dvadmin.utils.json_response import DetailResponse, ErrorResponse

from agent_runtime.models import AgentRun

from .models import AgentDefinition, McpInvocation, McpServer, McpTool, ProcessAction, ProcessActionGrant
from .mcp_client import McpClientError, call_registered_mcp_tool, mcp_circuit_status, probe_mcp_server
from .permissions import AgentRegistryAdminPermission
from .serializers import (
    AgentDefinitionSerializer,
    McpServerSerializer,
    McpInvocationSerializer,
    McpToolSerializer,
    ProcessActionGrantSerializer,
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


def _remote_tool_policy(remote_tool):
    annotations = remote_tool.get("annotations") if isinstance(remote_tool.get("annotations"), dict) else {}
    if annotations.get("destructiveHint") is True:
        return "write", False
    if annotations.get("readOnlyHint") is True:
        return "readonly", True
    # An unannotated remote tool is not safe to expose to a model by default.
    return "confirm", False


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
        try:
            probe = probe_mcp_server(server)
        except McpClientError as exc:
            server.health_status = "unhealthy"
            server.last_health_checked_at = timezone.now()
            server.save(update_fields=("health_status", "last_health_checked_at", "update_datetime"))
            return ErrorResponse(msg=f"{exc.code}: {exc.message}", code=4000, status=400)

        synced = []
        skipped = []
        if sync_tools:
            for remote_tool in probe.get("tools", []):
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
                # update_or_create cannot use a conditional creator in defaults;
                # only newly registered metadata is attributed to the probing admin.
                if created and tool.creator_id != request.user.id:
                    tool.creator = request.user
                    tool.save(update_fields=("creator", "update_datetime"))
                synced.append({"id": tool.id, "tool_code": tool.tool_code, "created": created, "risk_level": tool.risk_level, "allow_agent": tool.allow_agent})

        server.health_status = "healthy"
        server.last_health_checked_at = timezone.now()
        server.save(update_fields=("health_status", "last_health_checked_at", "update_datetime"))
        return DetailResponse(
            data={
                "server": _server_serializer(server),
                "probe": {key: value for key, value in probe.items() if key != "tools"},
                "remote_tools": probe.get("tools", []),
                "synced_tools": synced,
                "skipped_tools": skipped,
            },
            msg="MCP 服务连接成功，工具目录已同步" if sync_tools else "MCP 服务连接成功",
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
            result = call_registered_mcp_tool(tool, arguments, user=request.user)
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
        if status:
            queryset = queryset.filter(status=status)
        if source:
            queryset = queryset.filter(source=source)
        items = list(queryset[:limit])
        return DetailResponse(data={"items": McpInvocationSerializer(items, many=True).data, "count": len(items), "limit": limit})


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
        return DetailResponse(data=ProcessActionGrantSerializer(grant).data, msg="流程动作授权已保存")


class ProcessActionGrantDetailView(APIView):
    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def patch(self, request, pk):
        grant = get_object_or_404(ProcessActionGrant, pk=pk)
        serializer = ProcessActionGrantSerializer(grant, data=request.data, partial=True)
        if not serializer.is_valid():
            return ErrorResponse(msg=str(serializer.errors), code=4000, status=400)
        return DetailResponse(data=ProcessActionGrantSerializer(serializer.save()).data, msg="流程动作授权已更新")

    def delete(self, request, pk):
        grant = get_object_or_404(ProcessActionGrant, pk=pk)
        grant.status = "disabled"
        grant.save(update_fields=("status", "update_datetime"))
        return DetailResponse(data=ProcessActionGrantSerializer(grant).data, msg="流程动作授权已停用")
