from django.db.models import Count
from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from dvadmin.utils.json_response import DetailResponse, ErrorResponse

from agent_runtime.models import AgentRun

from .models import AgentDefinition, McpServer, McpTool
from .permissions import AgentRegistryAdminPermission
from .serializers import AgentDefinitionSerializer, McpServerSerializer, McpToolSerializer


def _server_serializer(server):
    data = McpServerSerializer(server, context={"request": None}).data
    data["tools"] = McpToolSerializer(server.tools.all(), many=True).data
    data["tool_count"] = len(data["tools"])
    return data


class AgentRegistryCatalogView(APIView):
    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def get(self, request):
        agents = AgentDefinition.objects.all()
        servers = McpServer.objects.annotate(tool_count=Count("tools")).prefetch_related("tools")
        tools = McpTool.objects.select_related("server").all()
        running = AgentRun.objects.filter(status__in=("queued", "running")).count()
        return DetailResponse(
            data={
                "summary": {
                    "agents": agents.count(),
                    "published_agents": agents.filter(status="published", is_enabled=True).count(),
                    "mcp_servers": servers.count(),
                    "enabled_tools": tools.filter(status="enabled").count(),
                    "running_runs": running,
                },
                "agents": AgentDefinitionSerializer(agents, many=True).data,
                "servers": [_server_serializer(server) for server in servers],
                "tools": McpToolSerializer(tools, many=True).data,
                "policy": {
                    "secrets_in_ui": False,
                    "write_tools_require_confirmation": True,
                    "streaming_runtime": "agent_runtime",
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
        return DetailResponse(data=_server_serializer(serializer.save()), msg="MCP 服务已更新")

    def delete(self, request, pk):
        instance = get_object_or_404(McpServer, pk=pk)
        instance.status = "disabled"
        instance.save(update_fields=["status", "update_datetime"])
        return DetailResponse(data=_server_serializer(instance), msg="MCP 服务已停用")


class McpToolCollectionView(APIView):
    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def post(self, request, server_id):
        data = dict(request.data)
        data["server"] = server_id
        serializer = McpToolSerializer(data=data)
        if not serializer.is_valid():
            return ErrorResponse(msg=str(serializer.errors), code=4000, status=400)
        return DetailResponse(data=McpToolSerializer(serializer.save(creator=request.user)).data, msg="MCP 工具已登记")
