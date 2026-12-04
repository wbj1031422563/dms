from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("sso_apps", "0009_alter_ssoapplink_release_state"),
    ]

    operations = [
        migrations.AddField(
            model_name="ssoapplink",
            name="api_base_url",
            field=models.CharField(
                blank=True,
                default="",
                help_text="服务端适配器或 Agent 访问目标系统的 API 根地址，不等于浏览器跳转地址",
                max_length=512,
                verbose_name="业务 API 地址",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="deployment_topology",
            field=models.CharField(
                choices=[
                    ("same_host", "同服务器/同主机"),
                    ("reachable_network", "跨服务器可联通"),
                    ("external_network", "跨网络或外部系统"),
                    ("unknown", "待确认"),
                ],
                default="unknown",
                help_text="用于判断网络、反向代理和服务间 API 接入边界",
                max_length=24,
                verbose_name="部署拓扑",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="integration_contract_version",
            field=models.CharField(
                default="sso-onboarding-v1",
                help_text="用于子系统接口和配置模板的兼容性追踪",
                max_length=32,
                verbose_name="接入契约版本",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="logout_url",
            field=models.CharField(
                blank=True,
                default="",
                help_text="目标系统支持统一退出时填写；不填写时保留目标系统本地退出能力",
                max_length=512,
                verbose_name="退出地址",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="user_master_source",
            field=models.CharField(
                choices=[
                    ("dms", "DMS 门户"),
                    ("provider", "IAM/OA 认证中心"),
                    ("target", "子系统本地"),
                ],
                default="dms",
                help_text="推荐使用 DMS 门户；子系统仍可保留本地用户映射和业务角色",
                max_length=16,
                verbose_name="用户主数据来源",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="version",
            field=models.CharField(
                blank=True,
                default="",
                help_text="目标系统当前版本，便于接口兼容和变更追踪",
                max_length=64,
                verbose_name="系统版本",
            ),
        ),
    ]
