import uuid

from django.conf import settings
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
        ("api_key", "X-API-Key"),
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
    risk_level = models.CharField(max_length=16, choices=RISK_CHOICES, default="confirm", verbose_name="风险等级")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="enabled", verbose_name="状态")
    allow_agent = models.BooleanField(default=False, verbose_name="允许 Agent 调用")
    input_schema = models.JSONField(default=dict, blank=True, verbose_name="输入结构")
    remote_annotations = models.JSONField(default=dict, blank=True, verbose_name="远端工具注解")
    last_synced_at = models.DateTimeField(null=True, blank=True, verbose_name="最近同步时间")

    class Meta:
        db_table = table_prefix + "mcp_tool"
        verbose_name = "MCP 工具"
        verbose_name_plural = verbose_name
        ordering = ("server_id", "name", "id")
        constraints = [
            models.UniqueConstraint(fields=("server", "tool_code"), name="mcp_tool_server_code_unique"),
        ]


class McpInvocation(CoreModel):
    """A redacted, queryable audit record for every registered MCP call."""

    STATUS_CHOICES = (
        ("running", "执行中"),
        ("completed", "已完成"),
        ("failed", "已失败"),
        ("denied", "已拒绝"),
        ("timeout", "已超时"),
    )
    SOURCE_CHOICES = (
        ("admin_invoke", "管理员验证"),
        ("agent_runtime", "Agent Runtime"),
        ("process_action", "流程动作"),
    )

    invocation_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True, verbose_name="调用标识")
    server = models.ForeignKey(
        McpServer,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_constraint=False,
        related_name="invocations",
        verbose_name="MCP 服务",
    )
    tool = models.ForeignKey(
        McpTool,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_constraint=False,
        related_name="invocations",
        verbose_name="MCP 工具",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_constraint=False,
        related_name="agent_mcp_invocations",
        verbose_name="调用人",
    )
    source = models.CharField(max_length=32, choices=SOURCE_CHOICES, default="agent_runtime", db_index=True, verbose_name="调用来源")
    run_id = models.CharField(max_length=64, blank=True, default="", db_index=True, verbose_name="运行标识")
    action_code = models.CharField(max_length=96, blank=True, default="", db_index=True, verbose_name="流程动作")
    request_id = models.CharField(max_length=96, blank=True, default="", db_index=True, verbose_name="请求标识")
    trace_id = models.CharField(max_length=96, blank=True, default="", db_index=True, verbose_name="链路追踪标识")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="running", db_index=True, verbose_name="状态")
    arguments = models.JSONField(default=dict, blank=True, verbose_name="脱敏输入")
    result = models.JSONField(default=dict, blank=True, verbose_name="脱敏结果")
    error_code = models.CharField(max_length=64, blank=True, default="", verbose_name="错误编码")
    error_message = models.CharField(max_length=512, blank=True, default="", verbose_name="错误说明")
    started_at = models.DateTimeField(null=True, blank=True, db_index=True, verbose_name="开始时间")
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name="完成时间")
    duration_ms = models.PositiveIntegerField(null=True, blank=True, verbose_name="耗时毫秒")

    class Meta:
        db_table = table_prefix + "mcp_invocation"
        verbose_name = "MCP 调用审计"
        verbose_name_plural = verbose_name
        ordering = ("-create_datetime", "-id")


class ProcessAction(CoreModel):
    """A reusable, policy-controlled business action exposed to Agents and portals."""

    STATUS_CHOICES = (
        ("draft", "草稿"),
        ("testing", "测试中"),
        ("published", "已发布"),
        ("disabled", "已停用"),
    )
    RISK_CHOICES = (
        ("readonly", "只读"),
        ("confirm", "需确认"),
        ("write", "业务写入"),
    )
    EXECUTOR_CHOICES = (
        ("domain_service", "DMS 领域服务"),
        ("rest_api", "DMS REST API"),
        ("mcp_tool", "MCP 工具"),
        ("agent_route", "Agent 路由"),
    )
    ACTION_KIND_CHOICES = (
        ("start", "发起流程"),
        ("draft", "创建草稿"),
        ("submit", "提交审批"),
        ("approve", "审批通过"),
        ("reject", "审批驳回"),
        ("cancel", "撤销流程"),
        ("query", "查询"),
    )

    action_code = models.CharField(max_length=96, unique=True, db_index=True, verbose_name="动作标识")
    name = models.CharField(max_length=128, verbose_name="动作名称")
    scene = models.CharField(max_length=64, db_index=True, verbose_name="业务场景")
    system_code = models.CharField(max_length=64, db_index=True, verbose_name="子系统标识")
    flow_code = models.CharField(max_length=96, blank=True, default="", db_index=True, verbose_name="子流程标识")
    action_kind = models.CharField(max_length=16, choices=ACTION_KIND_CHOICES, default="submit", db_index=True, verbose_name="动作阶段")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="draft", db_index=True, verbose_name="状态")
    risk_level = models.CharField(max_length=16, choices=RISK_CHOICES, default="confirm", verbose_name="风险等级")
    executor_type = models.CharField(max_length=24, choices=EXECUTOR_CHOICES, default="domain_service", verbose_name="执行方式")
    executor_ref = models.CharField(max_length=255, blank=True, default="", verbose_name="执行适配器")
    route_code = models.CharField(max_length=96, blank=True, default="", verbose_name="路由标识")
    route_version = models.CharField(max_length=32, blank=True, default="1", verbose_name="路由版本")
    input_schema = models.JSONField(default=dict, blank=True, verbose_name="输入结构")
    output_schema = models.JSONField(default=dict, blank=True, verbose_name="输出结构")
    confirmation_policy = models.JSONField(default=dict, blank=True, verbose_name="确认策略")
    authorization_policy = models.JSONField(default=dict, blank=True, verbose_name="授权策略")
    allow_agent = models.BooleanField(default=True, verbose_name="允许 Agent 调用")
    idempotent = models.BooleanField(default=False, verbose_name="是否幂等")
    is_enabled = models.BooleanField(default=True, verbose_name="是否启用")
    agent = models.ForeignKey(
        AgentDefinition,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_constraint=False,
        related_name="process_actions",
        verbose_name="绑定 Agent",
    )
    mcp_tool = models.ForeignKey(
        McpTool,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_constraint=False,
        related_name="process_actions",
        verbose_name="绑定 MCP 工具",
    )
    owner_name = models.CharField(max_length=64, blank=True, default="", verbose_name="负责人")
    owner_department = models.CharField(max_length=128, blank=True, default="", verbose_name="责任部门")

    class Meta:
        db_table = table_prefix + "process_action"
        verbose_name = "流程动作"
        verbose_name_plural = verbose_name
        ordering = ("system_code", "flow_code", "name", "id")


class ProcessActionGrant(CoreModel):
    """Allow/deny rules for a process action at user, role, department or global scope."""

    SUBJECT_CHOICES = (
        ("all", "所有登录用户"),
        ("user", "用户"),
        ("role", "角色"),
        ("dept", "部门"),
    )
    EFFECT_CHOICES = (
        ("allow", "允许"),
        ("deny", "禁止"),
    )
    STATUS_CHOICES = (("enabled", "启用"), ("disabled", "停用"))

    action = models.ForeignKey(
        ProcessAction,
        on_delete=models.CASCADE,
        related_name="grants",
        db_constraint=False,
        verbose_name="流程动作",
    )
    subject_type = models.CharField(max_length=16, choices=SUBJECT_CHOICES, default="all", verbose_name="授权主体")
    subject_key = models.CharField(max_length=128, default="*", verbose_name="主体标识")
    effect = models.CharField(max_length=8, choices=EFFECT_CHOICES, default="allow", verbose_name="授权效果")
    scope = models.JSONField(default=dict, blank=True, verbose_name="数据范围")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="enabled", verbose_name="状态")
    expires_at = models.DateTimeField(null=True, blank=True, verbose_name="失效时间")

    class Meta:
        db_table = table_prefix + "process_action_grant"
        verbose_name = "流程动作授权"
        verbose_name_plural = verbose_name
        ordering = ("action_id", "subject_type", "subject_key", "id")
        constraints = [
            models.UniqueConstraint(
                fields=("action", "subject_type", "subject_key", "effect"),
                name="process_action_grant_unique",
            ),
        ]


class ProcessActionGrantAudit(CoreModel):
    """Immutable history for every administrator change to a process grant."""

    EVENT_CHOICES = (
        ("created", "新增"),
        ("updated", "编辑"),
        ("enabled", "启用"),
        ("disabled", "停用"),
    )

    action = models.ForeignKey(
        ProcessAction,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_constraint=False,
        related_name="grant_audits",
        verbose_name="流程动作",
    )
    grant = models.ForeignKey(
        ProcessActionGrant,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_constraint=False,
        related_name="audits",
        verbose_name="流程动作授权",
    )
    event = models.CharField(max_length=16, choices=EVENT_CHOICES, db_index=True, verbose_name="变更事件")
    status_before = models.CharField(max_length=16, blank=True, default="", verbose_name="变更前状态")
    status_after = models.CharField(max_length=16, blank=True, default="", verbose_name="变更后状态")
    changes = models.JSONField(default=dict, blank=True, verbose_name="变更内容")
    snapshot = models.JSONField(default=dict, blank=True, verbose_name="授权快照")

    class Meta:
        db_table = table_prefix + "process_action_grant_audit"
        verbose_name = "流程动作授权审计"
        verbose_name_plural = verbose_name
        ordering = ("-create_datetime", "-id")
