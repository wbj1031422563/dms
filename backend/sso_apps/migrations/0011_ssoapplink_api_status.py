from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("sso_apps", "0010_ssoapplink_integration_metadata"),
    ]

    operations = [
        migrations.AddField(
            model_name="ssoapplink",
            name="api_status",
            field=models.CharField(
                choices=[
                    ("unknown", "未检查"),
                    ("available", "可访问"),
                    ("unauthorized", "需要授权"),
                    ("unavailable", "不可用"),
                ],
                default="unknown",
                help_text="由管理端显式检查登记的 API 地址，不代表业务权限已经授权",
                max_length=16,
                verbose_name="API 状态",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="last_api_checked_at",
            field=models.DateTimeField(
                blank=True,
                null=True,
                verbose_name="最近 API 检查时间",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="last_api_message",
            field=models.CharField(
                blank=True,
                default="",
                help_text="只保存 HTTP 状态或低敏网络摘要，不保存响应正文",
                max_length=255,
                verbose_name="最近 API 检查摘要",
            ),
        ),
    ]
