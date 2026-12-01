import uuid

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AgentSession",
            fields=[
                ("id", models.BigAutoField(help_text="Id", primary_key=True, serialize=False, verbose_name="Id")),
                ("description", models.CharField(blank=True, help_text="描述", max_length=255, null=True, verbose_name="描述")),
                ("modifier", models.CharField(blank=True, help_text="修改人", max_length=255, null=True, verbose_name="修改人")),
                ("dept_belong_id", models.CharField(blank=True, help_text="数据归属部门", max_length=255, null=True, verbose_name="数据归属部门")),
                ("update_datetime", models.DateTimeField(auto_now=True, help_text="修改时间", null=True, verbose_name="修改时间")),
                ("create_datetime", models.DateTimeField(auto_now_add=True, help_text="创建时间", null=True, verbose_name="创建时间")),
                ("session_id", models.UUIDField(db_index=True, default=uuid.uuid4, editable=False, unique=True)),
                ("scene", models.CharField(db_index=True, max_length=64, verbose_name="业务场景")),
                ("title", models.CharField(blank=True, default="", max_length=128, verbose_name="会话标题")),
                ("status", models.CharField(choices=[("active", "进行中"), ("archived", "已归档")], db_index=True, default="active", max_length=16, verbose_name="会话状态")),
                ("context", models.JSONField(blank=True, default=dict, verbose_name="会话上下文")),
                ("last_activity_at", models.DateTimeField(blank=True, null=True, verbose_name="最近活动时间")),
                ("creator", models.ForeignKey(db_constraint=False, help_text="创建人", null=True, on_delete=django.db.models.deletion.SET_NULL, related_query_name="creator_query", to=settings.AUTH_USER_MODEL, verbose_name="创建人")),
                ("owner", models.ForeignKey(db_constraint=False, on_delete=django.db.models.deletion.PROTECT, related_name="agent_runtime_sessions", to=settings.AUTH_USER_MODEL, verbose_name="所属用户")),
            ],
            options={"db_table": "dvadmin_agent_runtime_session", "ordering": ("-last_activity_at", "-id"), "verbose_name": "Agent 会话", "verbose_name_plural": "Agent 会话"},
        ),
        migrations.CreateModel(
            name="AgentRun",
            fields=[
                ("id", models.BigAutoField(help_text="Id", primary_key=True, serialize=False, verbose_name="Id")),
                ("description", models.CharField(blank=True, help_text="描述", max_length=255, null=True, verbose_name="描述")),
                ("modifier", models.CharField(blank=True, help_text="修改人", max_length=255, null=True, verbose_name="修改人")),
                ("dept_belong_id", models.CharField(blank=True, help_text="数据归属部门", max_length=255, null=True, verbose_name="数据归属部门")),
                ("update_datetime", models.DateTimeField(auto_now=True, help_text="修改时间", null=True, verbose_name="修改时间")),
                ("create_datetime", models.DateTimeField(auto_now_add=True, help_text="创建时间", null=True, verbose_name="创建时间")),
                ("run_id", models.UUIDField(db_index=True, default=uuid.uuid4, editable=False, unique=True)),
                ("scene", models.CharField(db_index=True, max_length=64, verbose_name="业务场景")),
                ("title", models.CharField(blank=True, default="", max_length=128, verbose_name="运行标题")),
                ("status", models.CharField(choices=[("queued", "排队中"), ("running", "运行中"), ("completed", "已完成"), ("interrupted", "已中断"), ("failed", "已失败")], db_index=True, default="queued", max_length=16, verbose_name="运行状态")),
                ("route_code", models.CharField(blank=True, default="", max_length=96, verbose_name="业务路由")),
                ("route_version", models.CharField(blank=True, default="", max_length=32, verbose_name="路由版本")),
                ("provider", models.CharField(blank=True, default="", max_length=64, verbose_name="上游提供方")),
                ("request_id", models.CharField(blank=True, db_index=True, default="", max_length=96, verbose_name="请求 ID")),
                ("attempt", models.PositiveIntegerField(default=1, verbose_name="执行尝试")),
                ("started_at", models.DateTimeField(blank=True, null=True, verbose_name="开始时间")),
                ("completed_at", models.DateTimeField(blank=True, null=True, verbose_name="结束时间")),
                ("deadline_at", models.DateTimeField(blank=True, db_index=True, null=True, verbose_name="总截止时间")),
                ("last_heartbeat_at", models.DateTimeField(blank=True, null=True, verbose_name="最近心跳")),
                ("lease_expires_at", models.DateTimeField(blank=True, db_index=True, null=True, verbose_name="执行租约截止")),
                ("termination_reason", models.CharField(blank=True, default="", max_length=64, verbose_name="终止原因")),
                ("error_code", models.CharField(blank=True, default="", max_length=64, verbose_name="错误码")),
                ("result", models.JSONField(blank=True, default=dict, verbose_name="结构化结果")),
                ("creator", models.ForeignKey(db_constraint=False, help_text="创建人", null=True, on_delete=django.db.models.deletion.SET_NULL, related_query_name="creator_query", to=settings.AUTH_USER_MODEL, verbose_name="创建人")),
                ("owner", models.ForeignKey(db_constraint=False, on_delete=django.db.models.deletion.PROTECT, related_name="agent_runtime_runs", to=settings.AUTH_USER_MODEL, verbose_name="所属用户")),
                ("session", models.ForeignKey(blank=True, db_constraint=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="runs", to="agent_runtime.agentsession", verbose_name="所属会话")),
            ],
            options={"db_table": "dvadmin_agent_runtime_run", "ordering": ("-create_datetime", "-id"), "verbose_name": "Agent 运行", "verbose_name_plural": "Agent 运行"},
        ),
        migrations.CreateModel(
            name="AgentEvent",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                ("event_id", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("seq", models.PositiveIntegerField(verbose_name="运行内序号")),
                ("event_type", models.CharField(max_length=64, verbose_name="事件类型")),
                ("run_status", models.CharField(choices=[("queued", "排队中"), ("running", "运行中"), ("completed", "已完成"), ("interrupted", "已中断"), ("failed", "已失败")], max_length=16, verbose_name="事件时状态")),
                ("schema_version", models.CharField(default="1.0", max_length=16, verbose_name="事件版本")),
                ("payload", models.JSONField(blank=True, default=dict, verbose_name="事件负载")),
                ("occurred_at", models.DateTimeField(auto_now_add=True, verbose_name="发生时间")),
                ("run", models.ForeignKey(db_constraint=False, on_delete=django.db.models.deletion.CASCADE, related_name="events", to="agent_runtime.agentrun", verbose_name="运行")),
            ],
            options={"db_table": "dvadmin_agent_runtime_event", "ordering": ("run_id", "seq"), "verbose_name": "Agent 运行事件", "verbose_name_plural": "Agent 运行事件"},
        ),
        migrations.AddConstraint(
            model_name="agentevent",
            constraint=models.UniqueConstraint(fields=("run", "seq"), name="agent_runtime_event_run_seq"),
        ),
    ]
