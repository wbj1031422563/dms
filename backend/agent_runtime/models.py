from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models

from dvadmin.utils.models import CoreModel, table_prefix


class AgentSessionStatus(models.TextChoices):
    ACTIVE = "active", "进行中"
    ARCHIVED = "archived", "已归档"


class AgentRunStatus(models.TextChoices):
    QUEUED = "queued", "排队中"
    RUNNING = "running", "运行中"
    COMPLETED = "completed", "已完成"
    INTERRUPTED = "interrupted", "已中断"
    FAILED = "failed", "已失败"


class AgentRuntimeMaintenanceStatus(models.TextChoices):
    RUNNING = "running", "执行中"
    COMPLETED = "completed", "已完成"
    FAILED = "failed", "已失败"


class AgentActionExecutionStatus(models.TextChoices):
    QUEUED = "queued", "排队中"
    RUNNING = "running", "执行中"
    COMPLETED = "completed", "已完成"
    INTERRUPTED = "interrupted", "已中断"
    FAILED = "failed", "已失败"


class AgentSession(CoreModel):
    """面向用户的上下文容器；一次会话可以包含多次独立运行。"""

    session_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        db_constraint=False,
        related_name="agent_runtime_sessions",
        verbose_name="所属用户",
    )
    scene = models.CharField(max_length=64, db_index=True, verbose_name="业务场景")
    title = models.CharField(max_length=128, blank=True, default="", verbose_name="会话标题")
    status = models.CharField(
        max_length=16,
        choices=AgentSessionStatus.choices,
        default=AgentSessionStatus.ACTIVE,
        db_index=True,
        verbose_name="会话状态",
    )
    context = models.JSONField(default=dict, blank=True, verbose_name="会话上下文")
    last_activity_at = models.DateTimeField(null=True, blank=True, verbose_name="最近活动时间")

    class Meta:
        db_table = table_prefix + "agent_runtime_session"
        verbose_name = "Agent 会话"
        verbose_name_plural = verbose_name
        ordering = ("-last_activity_at", "-id")


class AgentRun(CoreModel):
    """一次可追踪、可取消、可回收的 Agent 或流式业务运行。"""

    run_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True)
    session = models.ForeignKey(
        AgentSession,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_constraint=False,
        related_name="runs",
        verbose_name="所属会话",
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        db_constraint=False,
        related_name="agent_runtime_runs",
        verbose_name="所属用户",
    )
    scene = models.CharField(max_length=64, db_index=True, verbose_name="业务场景")
    title = models.CharField(max_length=128, blank=True, default="", verbose_name="运行标题")
    status = models.CharField(
        max_length=16,
        choices=AgentRunStatus.choices,
        default=AgentRunStatus.QUEUED,
        db_index=True,
        verbose_name="运行状态",
    )
    route_code = models.CharField(max_length=96, blank=True, default="", verbose_name="业务路由")
    route_version = models.CharField(max_length=32, blank=True, default="", verbose_name="路由版本")
    provider = models.CharField(max_length=64, blank=True, default="", verbose_name="上游提供方")
    request_id = models.CharField(max_length=96, blank=True, default="", db_index=True, verbose_name="请求 ID")
    trace_id = models.CharField(max_length=96, blank=True, default="", db_index=True, verbose_name="链路追踪 ID")
    attempt = models.PositiveIntegerField(default=1, verbose_name="执行尝试")
    started_at = models.DateTimeField(null=True, blank=True, verbose_name="开始时间")
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name="结束时间")
    deadline_at = models.DateTimeField(null=True, blank=True, db_index=True, verbose_name="总截止时间")
    last_heartbeat_at = models.DateTimeField(null=True, blank=True, verbose_name="最近心跳")
    lease_expires_at = models.DateTimeField(null=True, blank=True, db_index=True, verbose_name="执行租约截止")
    termination_reason = models.CharField(max_length=64, blank=True, default="", verbose_name="终止原因")
    error_code = models.CharField(max_length=64, blank=True, default="", verbose_name="错误码")
    result = models.JSONField(default=dict, blank=True, verbose_name="结构化结果")

    class Meta:
        db_table = table_prefix + "agent_runtime_run"
        verbose_name = "Agent 运行"
        verbose_name_plural = verbose_name
        ordering = ("-create_datetime", "-id")


class AgentEvent(models.Model):
    """统一下游事件；seq 在单个 run 内严格递增，支持断线续读。"""

    id = models.BigAutoField(primary_key=True)
    event_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    run = models.ForeignKey(
        AgentRun,
        on_delete=models.CASCADE,
        db_constraint=False,
        related_name="events",
        verbose_name="运行",
    )
    seq = models.PositiveIntegerField(verbose_name="运行内序号")
    event_type = models.CharField(max_length=64, verbose_name="事件类型")
    run_status = models.CharField(max_length=16, choices=AgentRunStatus.choices, verbose_name="事件时状态")
    schema_version = models.CharField(max_length=16, default="1.0", verbose_name="事件版本")
    payload = models.JSONField(default=dict, blank=True, verbose_name="事件负载")
    occurred_at = models.DateTimeField(auto_now_add=True, verbose_name="发生时间")

    class Meta:
        db_table = table_prefix + "agent_runtime_event"
        verbose_name = "Agent 运行事件"
        verbose_name_plural = verbose_name
        ordering = ("run_id", "seq")
        constraints = [
            models.UniqueConstraint(fields=("run", "seq"), name="agent_runtime_event_run_seq"),
        ]


class AgentRuntimeMaintenanceAudit(CoreModel):
    """Audit envelope for administrator-triggered runtime maintenance."""

    operation = models.CharField(max_length=32, default="cleanup", db_index=True, verbose_name="维护操作")
    status = models.CharField(
        max_length=16,
        choices=AgentRuntimeMaintenanceStatus.choices,
        default=AgentRuntimeMaintenanceStatus.RUNNING,
        db_index=True,
        verbose_name="执行状态",
    )
    dry_run = models.BooleanField(default=False, verbose_name="是否试运行")
    summary = models.JSONField(default=dict, blank=True, verbose_name="结果摘要")
    error_code = models.CharField(max_length=64, blank=True, default="", verbose_name="错误编码")
    error_message = models.CharField(max_length=512, blank=True, default="", verbose_name="错误信息")
    started_at = models.DateTimeField(null=True, blank=True, verbose_name="开始时间")
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name="结束时间")

    class Meta:
        db_table = table_prefix + "agent_runtime_maintenance_audit"
        verbose_name = "Agent Runtime 维护审计"
        verbose_name_plural = verbose_name
        ordering = ("-create_datetime", "-id")


class AgentActionExecution(CoreModel):
    """One durable execution record for a ProcessAction.

    The model is intentionally owned by Agent Runtime instead of a business
    module. It gives domain services, REST adapters and MCP tools the same
    lifecycle, idempotency and audit envelope.
    """

    execution_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True)
    action_code = models.CharField(max_length=96, db_index=True, verbose_name="动作标识")
    executor_type = models.CharField(max_length=24, default="", verbose_name="执行方式")
    risk_level = models.CharField(max_length=16, default="confirm", verbose_name="风险等级")
    status = models.CharField(
        max_length=16,
        choices=AgentActionExecutionStatus.choices,
        default=AgentActionExecutionStatus.QUEUED,
        db_index=True,
        verbose_name="执行状态",
    )
    idempotency_key = models.CharField(max_length=128, blank=True, default="", db_index=True, verbose_name="幂等键")
    input_payload = models.JSONField(default=dict, blank=True, verbose_name="输入参数")
    output_payload = models.JSONField(default=dict, blank=True, verbose_name="输出结果")
    error_code = models.CharField(max_length=64, blank=True, default="", verbose_name="错误码")
    error_message = models.CharField(max_length=512, blank=True, default="", verbose_name="错误信息")
    started_at = models.DateTimeField(null=True, blank=True, verbose_name="开始时间")
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name="结束时间")
    dry_run = models.BooleanField(default=False, verbose_name="是否试运行")
    trace_id = models.CharField(max_length=96, blank=True, default="", db_index=True, verbose_name="链路追踪 ID")
    run = models.ForeignKey(
        "AgentRun",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_constraint=False,
        related_name="action_executions",
        verbose_name="Agent 运行",
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        db_constraint=False,
        related_name="agent_action_executions",
        verbose_name="所属用户",
    )

    class Meta:
        db_table = table_prefix + "agent_action_execution"
        verbose_name = "Agent 动作执行"
        verbose_name_plural = verbose_name
        ordering = ("-create_datetime", "-id")
