from django.db import models

from dvadmin.utils.models import CoreModel, table_prefix


class AgentDefinition(CoreModel):
    STATUS_CHOICES = (
        ("draft", "草稿"),
        ("testing", "测试中"),
        ("published", "已发布"),
        ("disabled", "已停用"),
    )
    STREAM_PROTOCOL_CHOICES = (
        ("sse", "SSE"),
        ("ndjson", "NDJSON"),
        ("websocket", "WebSocket"),
        ("internal", "内部事件"),
    )

    code = models.CharField(max_length=64, unique=True, db_index=True, verbose_name="Agent 标识")
    name = models.CharField(max_length=128, verbose_name="Agent 名称")
    scene = models.CharField(max_length=64, db_index=True, verbose_name="业务场景")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="draft", db_index=True, verbose_name="状态")
    route_code = models.CharField(max_length=96, blank=True, default="", verbose_name="业务路由")
    route_version = models.CharField(max_length=32, blank=True, default="", verbose_name="路由版本")
    provider = models.CharField(max_length=64, blank=True, default="", verbose_name="上游提供方")
    stream_protocol = models.CharField(max_length=16, choices=STREAM_PROTOCOL_CHOICES, default="sse", verbose_name="流式协议")
    default_timeout_seconds = models.PositiveIntegerField(default=120, verbose_name="默认超时秒数")
    tool_policy = models.JSONField(default=dict, blank=True, verbose_name="工具策略")
    owner_name = models.CharField(max_length=64, blank=True, default="", verbose_name="负责人")
    owner_department = models.CharField(max_length=128, blank=True, default="", verbose_name="责任部门")
    is_enabled = models.BooleanField(default=True, verbose_name="是否启用")

    class Meta:
        db_table = table_prefix + "agent_definition"
        verbose_name = "Agent 定义"
        verbose_name_plural = verbose_name
        ordering = ("name", "id")


class McpServer(CoreModel):
    TRANSPORT_CHOICES = (
        ("streamable_http", "Streamable HTTP"),
        ("sse", "SSE"),
        ("stdio", "STDIO"),
    )
    AUTH_MODE_CHOICES = (
        ("none", "无认证"),
        ("token", "Token"),
        ("oauth2", "OAuth2"),
        ("iam", "统一身份认证"),
    )
    STATUS_CHOICES = (
        ("draft", "草稿"),
        ("testing", "测试中"),
        ("active", "已启用"),
        ("disabled", "已停用"),
    )
    HEALTH_CHOICES = (
        ("unknown", "待检查"),
        ("healthy", "正常"),
        ("unhealthy", "异常"),
    )

    server_code = models.CharField(max_length=64, unique=True, db_index=True, verbose_name="MCP 标识")
    name = models.CharField(max_length=128, verbose_name="MCP 服务名称")
    transport = models.CharField(max_length=24, choices=TRANSPORT_CHOICES, default="streamable_http", verbose_name="传输方式")
    endpoint_url = models.CharField(max_length=512, blank=True, default="", verbose_name="服务地址")
    auth_mode = models.CharField(max_length=16, choices=AUTH_MODE_CHOICES, default="none", verbose_name="认证方式")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="draft", db_index=True, verbose_name="状态")
    owner_name = models.CharField(max_length=64, blank=True, default="", verbose_name="负责人")
    owner_department = models.CharField(max_length=128, blank=True, default="", verbose_name="责任部门")
    health_status = models.CharField(max_length=16, choices=HEALTH_CHOICES, default="unknown", verbose_name="健康状态")
    last_health_checked_at = models.DateTimeField(null=True, blank=True, verbose_name="最近检查时间")

    class Meta:
        db_table = table_prefix + "mcp_server"
        verbose_name = "MCP 服务"
        verbose_name_plural = verbose_name
        ordering = ("name", "id")


class McpTool(CoreModel):
    RISK_CHOICES = (
        ("readonly", "只读"),
        ("confirm", "需确认"),
        ("write", "业务写入"),
    )
    STATUS_CHOICES = (("enabled", "已启用"), ("disabled", "已停用"))

    server = models.ForeignKey(McpServer, on_delete=models.CASCADE, db_constraint=False, related_name="tools", verbose_name="所属 MCP")
    tool_code = models.CharField(max_length=96, verbose_name="工具标识")
    name = models.CharField(max_length=128, verbose_name="工具名称")
    risk_level = models.CharField(max_length=16, choices=RISK_CHOICES, default="readonly", verbose_name="风险等级")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="enabled", verbose_name="状态")
    input_schema = models.JSONField(default=dict, blank=True, verbose_name="输入结构")

    class Meta:
        db_table = table_prefix + "mcp_tool"
        verbose_name = "MCP 工具"
        verbose_name_plural = verbose_name
        ordering = ("server_id", "name", "id")
        constraints = [
            models.UniqueConstraint(fields=("server", "tool_code"), name="mcp_tool_server_code_unique"),
        ]
