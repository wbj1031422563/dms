import re

from rest_framework import serializers

from .models import AgentDefinition, McpServer, McpTool


CODE_PATTERN = re.compile(r"^[a-z][a-z0-9._-]{2,63}$")


def _validate_code(value, label):
    if not CODE_PATTERN.fullmatch(str(value or "").strip()):
        raise serializers.ValidationError(f"{label}只能使用小写字母、数字、点、下划线和连字符")
    return value


class AgentDefinitionSerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentDefinition
        fields = (
            "id", "code", "name", "scene", "status", "route_code", "route_version", "provider",
            "stream_protocol", "default_timeout_seconds", "tool_policy", "owner_name", "owner_department",
            "is_enabled", "description", "create_datetime", "update_datetime",
        )
        read_only_fields = ("id", "create_datetime", "update_datetime")

    def validate_code(self, value):
        return _validate_code(value, "Agent 标识")


class McpServerSerializer(serializers.ModelSerializer):
    endpoint_host = serializers.SerializerMethodField()
    endpoint_url = serializers.CharField(write_only=True, required=False, allow_blank=True)
    tool_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = McpServer
        fields = (
            "id", "server_code", "name", "transport", "endpoint_url", "endpoint_host", "auth_mode", "status",
            "owner_name", "owner_department", "health_status", "last_health_checked_at", "tool_count",
            "description", "create_datetime", "update_datetime",
        )
        read_only_fields = ("id", "endpoint_host", "last_health_checked_at", "tool_count", "create_datetime", "update_datetime")

    def validate_server_code(self, value):
        return _validate_code(value, "MCP 标识")

    def get_endpoint_host(self, obj):
        endpoint = str(obj.endpoint_url or "")
        if not endpoint:
            return "未配置"
        return endpoint.split("/", 3)[2] if "://" in endpoint and len(endpoint.split("/", 3)) > 2 else "已配置"


class McpToolSerializer(serializers.ModelSerializer):
    server_id = serializers.IntegerField(source="server.id", read_only=True)

    class Meta:
        model = McpTool
        fields = ("id", "server", "server_id", "tool_code", "name", "risk_level", "status", "input_schema", "description")
        extra_kwargs = {"server": {"write_only": True}}

    def validate_tool_code(self, value):
        return _validate_code(value, "工具标识")
