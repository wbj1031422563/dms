from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("system", "0004_users_section_dept"),
    ]

    operations = [
        migrations.AlterField(
            model_name="loginlog",
            name="login_type",
            field=models.IntegerField(
                choices=[
                    (1, "普通登录"),
                    (2, "微信扫码登录"),
                    (3, "IAM 统一认证"),
                    (4, "泛微 OA 单点登录"),
                    (5, "内部多系统 SSO"),
                ],
                default=1,
                help_text="登录类型",
                verbose_name="登录类型",
            ),
        ),
    ]
