import uuid

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("agent_runtime", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="AgentActionExecution",
            fields=[
                ("id", models.BigAutoField(help_text="Id", primary_key=True, serialize=False, verbose_name="Id")),
                ("description", models.CharField(blank=True, help_text="描述", max_length=255, null=True, verbose_name="描述")),
                ("modifier", models.CharField(blank=True, help_text="修改人", max_length=255, null=True, verbose_name="修改人")),
                ("dept_belong_id", models.CharField(blank=True, help_text="数据归属部门", max_length=255, null=True, verbose_name="数据归属部门")),
                ("update_datetime", models.DateTimeField(auto_now=True, help_text="修改时间", null=True, verbose_name="修改时间")),
                ("create_datetime", models.DateTimeField(auto_now_add=True, help_text="创建时间", null=True, verbose_name="创建时间")),
                ("execution_id", models.UUIDField(db_index=True, default=uuid.uuid4, editable=False, unique=True)),
                ("action_code", models.CharField(db_index=True, max_length=96, verbose_name="动作标识")),
                ("executor_type", models.CharField(default="", max_length=24, verbose_name="执行方式")),
                ("risk_level", models.CharField(default="confirm", max_length=16, verbose_name="风险等级")),
                ("status", models.CharField(choices=[("queued", "排队中"), ("running", "执行中"), ("completed", "已完成"), ("interrupted", "已中断"), ("failed", "已失败")], db_index=True, default="queued", max_length=16, verbose_name="执行状态")),
                ("idempotency_key", models.CharField(blank=True, db_index=True, default="", max_length=128, verbose_name="幂等键")),
                ("input_payload", models.JSONField(blank=True, default=dict, verbose_name="输入参数")),
                ("output_payload", models.JSONField(blank=True, default=dict, verbose_name="输出结果")),
                ("error_code", models.CharField(blank=True, default="", max_length=64, verbose_name="错误码")),
                ("error_message", models.CharField(blank=True, default="", max_length=512, verbose_name="错误信息")),
                ("started_at", models.DateTimeField(blank=True, null=True, verbose_name="开始时间")),
                ("completed_at", models.DateTimeField(blank=True, null=True, verbose_name="结束时间")),
                ("dry_run", models.BooleanField(default=False, verbose_name="是否试运行")),
                ("creator", models.ForeignKey(db_constraint=False, help_text="创建人", null=True, on_delete=django.db.models.deletion.SET_NULL, related_query_name="creator_query", to=settings.AUTH_USER_MODEL, verbose_name="创建人")),
                ("owner", models.ForeignKey(db_constraint=False, on_delete=django.db.models.deletion.PROTECT, related_name="agent_action_executions", to=settings.AUTH_USER_MODEL, verbose_name="所属用户")),
                ("run", models.ForeignKey(blank=True, db_constraint=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="action_executions", to="agent_runtime.agentrun", verbose_name="Agent 运行")),
            ],
            options={"db_table": "dvadmin_agent_action_execution", "ordering": ("-create_datetime", "-id"), "verbose_name": "Agent 动作执行", "verbose_name_plural": "Agent 动作执行"},
        ),
    ]
