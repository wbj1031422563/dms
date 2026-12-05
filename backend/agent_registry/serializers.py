import re

from rest_framework import serializers

from .models import AgentDefinition, McpInvocation, McpServer, McpTool, ProcessAction, ProcessActionGrant, ProcessActionGrantAudit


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
        read_only_fields = ("id", "endpoint_host", "health_status", "last_health_checked_at", "tool_count", "create_datetime", "update_datetime")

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
        fields = (
            "id", "server", "server_id", "tool_code", "name", "risk_level", "status", "allow_agent",
            "input_schema", "remote_annotations", "last_synced_at", "description",
        )
        extra_kwargs = {"server": {"write_only": True}}
        read_only_fields = ("remote_annotations", "last_synced_at")

    def validate_tool_code(self, value):
        return _validate_code(value, "工具标识")


class McpInvocationSerializer(serializers.ModelSerializer):
    server_code = serializers.SerializerMethodField()
    server_name = serializers.SerializerMethodField()
    tool_code = serializers.SerializerMethodField()
    tool_name = serializers.SerializerMethodField()
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = McpInvocation
        fields = (
            "id", "invocation_id", "server_code", "server_name", "tool_code", "tool_name", "actor_name",
            "source", "run_id", "action_code", "request_id", "trace_id", "status", "arguments", "result",
            "error_code", "error_message", "started_at", "completed_at", "duration_ms", "create_datetime",
        )
        read_only_fields = fields

    def get_server_code(self, obj):
        return obj.server.server_code if obj.server_id and obj.server else "—"

    def get_server_name(self, obj):
        return obj.server.name if obj.server_id and obj.server else "已删除服务"

    def get_tool_code(self, obj):
        return obj.tool.tool_code if obj.tool_id and obj.tool else "—"

    def get_tool_name(self, obj):
        return obj.tool.name if obj.tool_id and obj.tool else "已删除工具"

    def get_actor_name(self, obj):
        if not obj.actor_id or not obj.actor:
            return "系统"
        return getattr(obj.actor, "name", None) or getattr(obj.actor, "username", None) or str(obj.actor_id)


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


class ProcessActionGrantAuditSerializer(serializers.ModelSerializer):
    action_id = serializers.IntegerField(source="action.id", read_only=True)
    action_code = serializers.CharField(source="action.action_code", read_only=True, allow_null=True)
    action_name = serializers.CharField(source="action.name", read_only=True, allow_null=True)
    grant_id = serializers.IntegerField(source="grant.id", read_only=True, allow_null=True)
    actor_name = serializers.SerializerMethodField()
    event_label = serializers.SerializerMethodField()

    class Meta:
        model = ProcessActionGrantAudit
        fields = (
            "id", "action_id", "action_code", "action_name", "grant_id", "event", "event_label",
            "status_before", "status_after", "changes", "snapshot", "actor_name", "create_datetime",
        )
        read_only_fields = fields

    def get_actor_name(self, obj):
        if not obj.creator_id or not obj.creator:
            return "系统"
        return getattr(obj.creator, "name", None) or getattr(obj.creator, "username", None) or str(obj.creator_id)

    def get_event_label(self, obj):
        return dict(ProcessActionGrantAudit.EVENT_CHOICES).get(obj.event, obj.event)


class ProcessActionSerializer(serializers.ModelSerializer):
    grants = ProcessActionGrantSerializer(many=True, read_only=True)
    grant_count = serializers.SerializerMethodField()
    agent_code = serializers.SerializerMethodField()
    agent_name = serializers.SerializerMethodField()
    mcp_tool_code = serializers.SerializerMethodField()
    mcp_tool_name = serializers.SerializerMethodField()

    class Meta:
        model = ProcessAction
        fields = (
            "id", "action_code", "name", "scene", "system_code", "flow_code", "action_kind", "status", "risk_level",
            "executor_type", "executor_ref", "route_code", "route_version", "input_schema", "output_schema",
            "confirmation_policy", "authorization_policy", "allow_agent", "idempotent", "is_enabled",
            "agent", "agent_code", "agent_name", "mcp_tool", "mcp_tool_code", "mcp_tool_name",
            "owner_name", "owner_department", "grant_count", "grants", "description", "create_datetime", "update_datetime",
        )
        read_only_fields = (
            "id", "agent_code", "agent_name", "mcp_tool_code", "mcp_tool_name", "grant_count", "grants",
            "create_datetime", "update_datetime",
        )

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

    def validate(self, attrs):
        attrs = super().validate(attrs)
        executor_type = attrs.get("executor_type", getattr(self.instance, "executor_type", None))
        mcp_tool = attrs.get("mcp_tool", getattr(self.instance, "mcp_tool", None))
        if executor_type == "mcp_tool" and mcp_tool is None:
            raise serializers.ValidationError({"mcp_tool": "执行方式为 MCP 工具时必须绑定具体工具"})
        if mcp_tool is not None and mcp_tool.status != "enabled":
            raise serializers.ValidationError({"mcp_tool": "只能绑定已启用的 MCP 工具"})
        agent = attrs.get("agent", getattr(self.instance, "agent", None))
        if agent is not None and (agent.status != "published" or not agent.is_enabled):
            raise serializers.ValidationError({"agent": "只能绑定已发布且启用的 Agent"})
        return attrs

    def get_grant_count(self, obj):
        annotated = getattr(obj, "grant_count", None)
        return annotated if annotated is not None else obj.grants.count()

    def get_agent_code(self, obj):
        return obj.agent.code if obj.agent_id and obj.agent else None

    def get_agent_name(self, obj):
        return obj.agent.name if obj.agent_id and obj.agent else None

    def get_mcp_tool_code(self, obj):
        return obj.mcp_tool.tool_code if obj.mcp_tool_id and obj.mcp_tool else None

    def get_mcp_tool_name(self, obj):
        return obj.mcp_tool.name if obj.mcp_tool_id and obj.mcp_tool else None
