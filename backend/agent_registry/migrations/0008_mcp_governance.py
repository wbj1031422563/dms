import uuid

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("agent_registry", "0007_seed_ragflow_chat_tool"),
    ]

    operations = [
        migrations.AlterField(
            model_name="mcptool",
            name="allow_agent",
            field=models.BooleanField(default=False, verbose_name="允许 Agent 调用"),
        ),
        migrations.AlterField(
            model_name="mcptool",
            name="risk_level",
            field=models.CharField(
                choices=[("readonly", "只读"), ("confirm", "需确认"), ("write", "业务写入")],
                default="confirm",
                max_length=16,
                verbose_name="风险等级",
            ),
        ),
        migrations.AddField(
            model_name="mcptool",
            name="last_synced_at",
            field=models.DateTimeField(blank=True, null=True, verbose_name="最近同步时间"),
        ),
        migrations.AddField(
            model_name="mcptool",
            name="remote_annotations",
            field=models.JSONField(blank=True, default=dict, verbose_name="远端工具注解"),
        ),
        migrations.CreateModel(
            name="McpInvocation",
            fields=[
                ("id", models.BigAutoField(help_text="Id", primary_key=True, serialize=False, verbose_name="Id")),
                ("description", models.CharField(blank=True, help_text="描述", max_length=255, null=True, verbose_name="描述")),
                ("modifier", models.CharField(blank=True, help_text="修改人", max_length=255, null=True, verbose_name="修改人")),
                ("dept_belong_id", models.CharField(blank=True, help_text="数据归属部门", max_length=255, null=True, verbose_name="数据归属部门")),
                ("update_datetime", models.DateTimeField(auto_now=True, help_text="修改时间", null=True, verbose_name="修改时间")),
                ("create_datetime", models.DateTimeField(auto_now_add=True, help_text="创建时间", null=True, verbose_name="创建时间")),
                ("invocation_id", models.UUIDField(db_index=True, default=uuid.uuid4, editable=False, unique=True, verbose_name="调用标识")),
                ("source", models.CharField(choices=[("admin_invoke", "管理员验证"), ("agent_runtime", "Agent Runtime"), ("process_action", "流程动作")], db_index=True, default="agent_runtime", max_length=32, verbose_name="调用来源")),
                ("run_id", models.CharField(blank=True, db_index=True, default="", max_length=64, verbose_name="运行标识")),
                ("action_code", models.CharField(blank=True, db_index=True, default="", max_length=96, verbose_name="流程动作")),
                ("request_id", models.CharField(blank=True, db_index=True, default="", max_length=96, verbose_name="请求标识")),
                ("status", models.CharField(choices=[("running", "执行中"), ("completed", "已完成"), ("failed", "已失败"), ("denied", "已拒绝"), ("timeout", "已超时")], db_index=True, default="running", max_length=16, verbose_name="状态")),
                ("arguments", models.JSONField(blank=True, default=dict, verbose_name="脱敏输入")),
                ("result", models.JSONField(blank=True, default=dict, verbose_name="脱敏结果")),
                ("error_code", models.CharField(blank=True, default="", max_length=64, verbose_name="错误编码")),
                ("error_message", models.CharField(blank=True, default="", max_length=512, verbose_name="错误说明")),
                ("started_at", models.DateTimeField(blank=True, db_index=True, null=True, verbose_name="开始时间")),
                ("completed_at", models.DateTimeField(blank=True, null=True, verbose_name="完成时间")),
                ("duration_ms", models.PositiveIntegerField(blank=True, null=True, verbose_name="耗时毫秒")),
                ("actor", models.ForeignKey(blank=True, db_constraint=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="agent_mcp_invocations", to=settings.AUTH_USER_MODEL, verbose_name="调用人")),
                ("creator", models.ForeignKey(db_constraint=False, help_text="创建人", null=True, on_delete=django.db.models.deletion.SET_NULL, related_query_name="creator_query", to=settings.AUTH_USER_MODEL, verbose_name="创建人")),
                ("server", models.ForeignKey(blank=True, db_constraint=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="invocations", to="agent_registry.mcpserver", verbose_name="MCP 服务")),
                ("tool", models.ForeignKey(blank=True, db_constraint=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="invocations", to="agent_registry.mcptool", verbose_name="MCP 工具")),
            ],
            options={
                "verbose_name": "MCP 调用审计",
                "verbose_name_plural": "MCP 调用审计",
                "db_table": "dvadmin_mcp_invocation",
                "ordering": ("-create_datetime", "-id"),
            },
        ),
    ]
