from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("agent_registry", "0009_processactiongrantaudit"),
    ]

    operations = [
        migrations.AlterField(
            model_name="mcpserver",
            name="auth_mode",
            field=models.CharField(
                choices=[
                    ("none", "无认证"),
                    ("token", "Token"),
                    ("api_key", "X-API-Key"),
                    ("oauth2", "OAuth2"),
                    ("iam", "统一身份认证"),
                ],
                default="none",
                max_length=16,
                verbose_name="认证方式",
            ),
        ),
    ]
