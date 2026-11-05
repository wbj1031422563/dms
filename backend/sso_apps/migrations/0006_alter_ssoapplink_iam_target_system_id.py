from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        (
            "sso_apps",
            "0005_ssoapplink_getticket_url_ssoapplink_health_check_url_and_more",
        ),
    ]

    operations = [
        migrations.AlterField(
            model_name="ssoapplink",
            name="iam_target_system_id",
            field=models.CharField(
                blank=True,
                default="",
                help_text="竹云接入填写 appId；内部票据填写 internal:<目标系统标识>。是否免密仍由接入方式、发布状态和验证状态共同决定",
                max_length=128,
                verbose_name="认证目标标识",
            ),
        ),
    ]
