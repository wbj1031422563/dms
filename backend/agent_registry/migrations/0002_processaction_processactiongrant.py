from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def seed_office_supply_submit_action(apps, schema_editor):
    ProcessAction = apps.get_model("agent_registry", "ProcessAction")
    ProcessActionGrant = apps.get_model("agent_registry", "ProcessActionGrant")
    action, _ = ProcessAction.objects.get_or_create(
        action_code="office_supply.requisition.submit",
        defaults={
            "name": "耗材领用申请提交",
            "scene": "office_supply",
            "system_code": "office_supply",
            "flow_code": "office_supply.requisition",
            "status": "published",
            "risk_level": "write",
            "executor_type": "domain_service",
            "executor_ref": "business_flow.modules.office_supplies.services.submit_requisition_for_agent",
            "route_code": "office_supply.requisition.submit",
            "route_version": "1",
            "input_schema": {
                "type": "object",
                "required": ["requisition_id", "action"],
                "properties": {
                    "requisition_id": {"type": "integer"},
                    "action": {"type": "string", "enum": ["submit"]},
                },
            },
            "output_schema": {"type": "object", "required": ["id", "status", "status_label"]},
            "confirmation_policy": {
                "mode": "explicit_phrase",
                "phrase": "确认提交耗材申请",
                "two_step": True,
            },
            "authorization_policy": {"grant_required": True, "deny_overrides_allow": True},
            "allow_agent": True,
            "idempotent": False,
            "is_enabled": True,
            "description": "仅允许提交当前用户有权访问的待提交耗材申请草稿。",
        },
    )
    ProcessActionGrant.objects.get_or_create(
        action=action,
        subject_type="all",
        subject_key="*",
        effect="allow",
        defaults={"status": "enabled", "scope": {}, "description": "首个低风险动作默认受控开放"},
    )


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("agent_registry", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="ProcessAction",
            fields=[
                ("id", models.BigAutoField(help_text="Id", primary_key=True, serialize=False, verbose_name="Id")),
                ("description", models.CharField(blank=True, help_text="描述", max_length=255, null=True, verbose_name="描述")),
                ("modifier", models.CharField(blank=True, help_text="修改人", max_length=255, null=True, verbose_name="修改人")),
                ("dept_belong_id", models.CharField(blank=True, help_text="数据归属部门", max_length=255, null=True, verbose_name="数据归属部门")),
                ("update_datetime", models.DateTimeField(auto_now=True, help_text="修改时间", null=True, verbose_name="修改时间")),
                ("create_datetime", models.DateTimeField(auto_now_add=True, help_text="创建时间", null=True, verbose_name="创建时间")),
                ("action_code", models.CharField(db_index=True, max_length=96, unique=True, verbose_name="动作标识")),
                ("name", models.CharField(max_length=128, verbose_name="动作名称")),
                ("scene", models.CharField(db_index=True, max_length=64, verbose_name="业务场景")),
                ("system_code", models.CharField(db_index=True, max_length=64, verbose_name="子系统标识")),
                ("flow_code", models.CharField(blank=True, db_index=True, default="", max_length=96, verbose_name="子流程标识")),
                ("status", models.CharField(choices=[("draft", "草稿"), ("testing", "测试中"), ("published", "已发布"), ("disabled", "已停用")], db_index=True, default="draft", max_length=16, verbose_name="状态")),
                ("risk_level", models.CharField(choices=[("readonly", "只读"), ("confirm", "需确认"), ("write", "业务写入")], default="confirm", max_length=16, verbose_name="风险等级")),
                ("executor_type", models.CharField(choices=[("domain_service", "DMS 领域服务"), ("rest_api", "DMS REST API"), ("mcp_tool", "MCP 工具"), ("agent_route", "Agent 路由")], default="domain_service", max_length=24, verbose_name="执行方式")),
                ("executor_ref", models.CharField(blank=True, default="", max_length=255, verbose_name="执行适配器")),
                ("route_code", models.CharField(blank=True, default="", max_length=96, verbose_name="路由标识")),
                ("route_version", models.CharField(blank=True, default="1", max_length=32, verbose_name="路由版本")),
                ("input_schema", models.JSONField(blank=True, default=dict, verbose_name="输入结构")),
                ("output_schema", models.JSONField(blank=True, default=dict, verbose_name="输出结构")),
                ("confirmation_policy", models.JSONField(blank=True, default=dict, verbose_name="确认策略")),
                ("authorization_policy", models.JSONField(blank=True, default=dict, verbose_name="授权策略")),
                ("allow_agent", models.BooleanField(default=True, verbose_name="允许 Agent 调用")),
                ("idempotent", models.BooleanField(default=False, verbose_name="是否幂等")),
                ("is_enabled", models.BooleanField(default=True, verbose_name="是否启用")),
                ("owner_name", models.CharField(blank=True, default="", max_length=64, verbose_name="负责人")),
                ("owner_department", models.CharField(blank=True, default="", max_length=128, verbose_name="责任部门")),
                ("creator", models.ForeignKey(db_constraint=False, help_text="创建人", null=True, on_delete=django.db.models.deletion.SET_NULL, related_query_name="creator_query", to=settings.AUTH_USER_MODEL, verbose_name="创建人")),
            ],
            options={"db_table": "dvadmin_process_action", "ordering": ("system_code", "flow_code", "name", "id"), "verbose_name": "流程动作", "verbose_name_plural": "流程动作"},
        ),
        migrations.CreateModel(
            name="ProcessActionGrant",
            fields=[
                ("id", models.BigAutoField(help_text="Id", primary_key=True, serialize=False, verbose_name="Id")),
                ("description", models.CharField(blank=True, help_text="描述", max_length=255, null=True, verbose_name="描述")),
                ("modifier", models.CharField(blank=True, help_text="修改人", max_length=255, null=True, verbose_name="修改人")),
                ("dept_belong_id", models.CharField(blank=True, help_text="数据归属部门", max_length=255, null=True, verbose_name="数据归属部门")),
                ("update_datetime", models.DateTimeField(auto_now=True, help_text="修改时间", null=True, verbose_name="修改时间")),
                ("create_datetime", models.DateTimeField(auto_now_add=True, help_text="创建时间", null=True, verbose_name="创建时间")),
                ("subject_type", models.CharField(choices=[("all", "所有登录用户"), ("user", "用户"), ("role", "角色"), ("dept", "部门")], default="all", max_length=16, verbose_name="授权主体")),
                ("subject_key", models.CharField(default="*", max_length=128, verbose_name="主体标识")),
                ("effect", models.CharField(choices=[("allow", "允许"), ("deny", "禁止")], default="allow", max_length=8, verbose_name="授权效果")),
                ("scope", models.JSONField(blank=True, default=dict, verbose_name="数据范围")),
                ("status", models.CharField(choices=[("enabled", "启用"), ("disabled", "停用")], default="enabled", max_length=16, verbose_name="状态")),
                ("expires_at", models.DateTimeField(blank=True, null=True, verbose_name="失效时间")),
                ("action", models.ForeignKey(db_constraint=False, on_delete=django.db.models.deletion.CASCADE, related_name="grants", to="agent_registry.processaction", verbose_name="流程动作")),
                ("creator", models.ForeignKey(db_constraint=False, help_text="创建人", null=True, on_delete=django.db.models.deletion.SET_NULL, related_query_name="creator_query", to=settings.AUTH_USER_MODEL, verbose_name="创建人")),
            ],
            options={"db_table": "dvadmin_process_action_grant", "ordering": ("action_id", "subject_type", "subject_key", "id"), "verbose_name": "流程动作授权", "verbose_name_plural": "流程动作授权"},
        ),
        migrations.AddConstraint(
            model_name="processactiongrant",
            constraint=models.UniqueConstraint(fields=("action", "subject_type", "subject_key", "effect"), name="process_action_grant_unique"),
        ),
        migrations.RunPython(seed_office_supply_submit_action, migrations.RunPython.noop),
    ]
