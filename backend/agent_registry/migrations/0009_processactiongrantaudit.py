from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("agent_registry", "0008_mcp_governance"),
    ]

    operations = [
        migrations.CreateModel(
            name="ProcessActionGrantAudit",
            fields=[
                ("id", models.BigAutoField(help_text="Id", primary_key=True, serialize=False, verbose_name="Id")),
                ("description", models.CharField(blank=True, help_text="描述", max_length=255, null=True, verbose_name="描述")),
                ("modifier", models.CharField(blank=True, help_text="修改人", max_length=255, null=True, verbose_name="修改人")),
                ("dept_belong_id", models.CharField(blank=True, help_text="数据归属部门", max_length=255, null=True, verbose_name="数据归属部门")),
                ("update_datetime", models.DateTimeField(auto_now=True, help_text="修改时间", null=True, verbose_name="修改时间")),
                ("create_datetime", models.DateTimeField(auto_now_add=True, help_text="创建时间", null=True, verbose_name="创建时间")),
                ("event", models.CharField(choices=[("created", "新增"), ("updated", "编辑"), ("enabled", "启用"), ("disabled", "停用")], db_index=True, max_length=16, verbose_name="变更事件")),
                ("status_before", models.CharField(blank=True, default="", max_length=16, verbose_name="变更前状态")),
                ("status_after", models.CharField(blank=True, default="", max_length=16, verbose_name="变更后状态")),
                ("changes", models.JSONField(blank=True, default=dict, verbose_name="变更内容")),
                ("snapshot", models.JSONField(blank=True, default=dict, verbose_name="授权快照")),
                ("action", models.ForeignKey(blank=True, db_constraint=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="grant_audits", to="agent_registry.processaction", verbose_name="流程动作")),
                ("creator", models.ForeignKey(db_constraint=False, help_text="创建人", null=True, on_delete=django.db.models.deletion.SET_NULL, related_query_name="creator_query", to=settings.AUTH_USER_MODEL, verbose_name="创建人")),
                ("grant", models.ForeignKey(blank=True, db_constraint=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="audits", to="agent_registry.processactiongrant", verbose_name="流程动作授权")),
            ],
            options={
                "db_table": "dvadmin_process_action_grant_audit",
                "ordering": ("-create_datetime", "-id"),
                "verbose_name": "流程动作授权审计",
                "verbose_name_plural": "流程动作授权审计",
            },
        ),
    ]
