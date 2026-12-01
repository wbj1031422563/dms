from django.db import migrations, models
import django.db.models.deletion


def seed_process_action_controls(apps, schema_editor):
    AgentDefinition = apps.get_model("agent_registry", "AgentDefinition")
    ProcessAction = apps.get_model("agent_registry", "ProcessAction")
    ProcessActionGrant = apps.get_model("agent_registry", "ProcessActionGrant")

    agent, _ = AgentDefinition.objects.get_or_create(
        code="dms.portal.assistant",
        defaults={
            "name": "DMS 门户助手",
            "scene": "portal.assistant",
            "status": "published",
            "route_code": "portal.assistant.v1",
            "route_version": "1",
            "provider": "internal-dms-policy-runtime",
            "stream_protocol": "internal",
            "default_timeout_seconds": 120,
            "tool_policy": {"mode": "allowlist", "write_requires_action": True},
            "is_enabled": True,
            "description": "DMS 内部流式助手，所有业务写入由流程动作授权控制。",
        },
    )

    def ensure_action(action_code, defaults):
        action, _ = ProcessAction.objects.get_or_create(action_code=action_code, defaults=defaults)
        action.action_kind = defaults["action_kind"]
        action.agent_id = agent.id
        action.save(update_fields=["action_kind", "agent_id", "update_datetime"])
        ProcessActionGrant.objects.get_or_create(
            action=action,
            subject_type="all",
            subject_key="*",
            effect="allow",
            defaults={"status": "enabled", "scope": {}, "description": "默认允许登录用户，具体范围由动作和领域服务继续校验"},
        )
        return action

    ensure_action(
        "office_supply.requisition.start",
        {
            "name": "耗材领用申请发起",
            "scene": "office_supply",
            "system_code": "office_supply",
            "flow_code": "office_supply.requisition",
            "action_kind": "start",
            "status": "published",
            "risk_level": "confirm",
            "executor_type": "domain_service",
            "executor_ref": "agent_runtime.assistant.flow_start",
            "route_code": "office_supply.requisition.start",
            "route_version": "1",
            "confirmation_policy": {"mode": "explicit_phrase", "phrase": "确认进入表单", "two_step": True},
            "authorization_policy": {"grant_required": True, "deny_overrides_allow": True},
            "allow_agent": True,
            "idempotent": True,
            "is_enabled": True,
            "description": "允许 Agent 为用户打开耗材领用申请的受控填报流程。",
        },
    )
    ensure_action(
        "office_supply.requisition.draft.create",
        {
            "name": "耗材领用申请创建草稿",
            "scene": "office_supply",
            "system_code": "office_supply",
            "flow_code": "office_supply.requisition",
            "action_kind": "draft",
            "status": "published",
            "risk_level": "confirm",
            "executor_type": "domain_service",
            "executor_ref": "agent_runtime.assistant.draft_save",
            "route_code": "office_supply.requisition.draft.create",
            "route_version": "1",
            "confirmation_policy": {"mode": "explicit_phrase", "phrase": "确认保存草稿", "two_step": True},
            "authorization_policy": {"grant_required": True, "deny_overrides_allow": True},
            "allow_agent": True,
            "idempotent": False,
            "is_enabled": True,
            "description": "创建当前用户可见的待提交耗材领用申请草稿，不提交审批。",
        },
    )
    submit = ProcessAction.objects.filter(action_code="office_supply.requisition.submit").first()
    if submit:
        submit.action_kind = "submit"
        submit.agent_id = agent.id
        submit.save(update_fields=["action_kind", "agent_id", "update_datetime"])


class Migration(migrations.Migration):
    dependencies = [
        ("agent_registry", "0002_processaction_processactiongrant"),
    ]

    operations = [
        migrations.AddField(
            model_name="processaction",
            name="action_kind",
            field=models.CharField(
                choices=[
                    ("start", "发起流程"),
                    ("draft", "创建草稿"),
                    ("submit", "提交审批"),
                    ("approve", "审批通过"),
                    ("reject", "审批驳回"),
                    ("cancel", "撤销流程"),
                    ("query", "查询"),
                ],
                db_index=True,
                default="submit",
                max_length=16,
                verbose_name="动作阶段",
            ),
        ),
        migrations.AddField(
            model_name="processaction",
            name="agent",
            field=models.ForeignKey(
                blank=True,
                db_constraint=False,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="process_actions",
                to="agent_registry.agentdefinition",
                verbose_name="绑定 Agent",
            ),
        ),
        migrations.AddField(
            model_name="processaction",
            name="mcp_tool",
            field=models.ForeignKey(
                blank=True,
                db_constraint=False,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="process_actions",
                to="agent_registry.mcptool",
                verbose_name="绑定 MCP 工具",
            ),
        ),
        migrations.RunPython(seed_process_action_controls, migrations.RunPython.noop),
    ]
