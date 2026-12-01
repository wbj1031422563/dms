import re

from rest_framework import serializers

from .models import AgentDefinition, McpServer, McpTool, ProcessAction, ProcessActionGrant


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


class ProcessActionGrantSerializer(serializers.ModelSerializer):
    action_id = serializers.IntegerField(source="action.id", read_only=True)
    subject_label = serializers.SerializerMethodField()

    class Meta:
        model = ProcessActionGrant
        fields = (
            "id", "action_id", "subject_type", "subject_key", "subject_label", "effect", "scope",
            "status", "expires_at", "description", "create_datetime", "update_datetime",
        )
        read_only_fields = ("id", "action_id", "subject_label", "create_datetime", "update_datetime")

    def get_subject_label(self, obj):
        labels = dict(ProcessActionGrant.SUBJECT_CHOICES)
        return labels.get(obj.subject_type, obj.subject_type)

    def validate_subject_key(self, value):
        subject_type = self.initial_data.get("subject_type", "all")
        value = str(value or "").strip()
        if subject_type == "all":
            return value or "*"
        if not value:
            raise serializers.ValidationError("用户、角色和部门授权必须填写主体标识")
        return value


class ProcessActionSerializer(serializers.ModelSerializer):
    grants = ProcessActionGrantSerializer(many=True, read_only=True)
    grant_count = serializers.SerializerMethodField()

    class Meta:
        model = ProcessAction
        fields = (
            "id", "action_code", "name", "scene", "system_code", "flow_code", "status", "risk_level",
            "executor_type", "executor_ref", "route_code", "route_version", "input_schema", "output_schema",
            "confirmation_policy", "authorization_policy", "allow_agent", "idempotent", "is_enabled",
            "owner_name", "owner_department", "grant_count", "grants", "description", "create_datetime", "update_datetime",
        )
        read_only_fields = ("id", "grant_count", "grants", "create_datetime", "update_datetime")

    def validate_action_code(self, value):
        return _validate_code(value, "动作标识")

    def validate_input_schema(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("输入结构必须是 JSON 对象")
        return value

    def validate_confirmation_policy(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("确认策略必须是 JSON 对象")
        return value

    def get_grant_count(self, obj):
        annotated = getattr(obj, "grant_count", None)
        return annotated if annotated is not None else obj.grants.count()
