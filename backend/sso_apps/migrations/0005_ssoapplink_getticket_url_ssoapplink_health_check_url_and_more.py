from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("sso_apps", "0004_ssoapplink_group_and_scope"),
    ]

    operations = [
        migrations.AddField(
            model_name="ssoapplink",
            name="getticket_url",
            field=models.CharField(
                blank=True,
                default="",
                help_text="OA 异构系统接收或验证 Ticket 的地址",
                max_length=512,
                verbose_name="Ticket 地址",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="health_check_url",
            field=models.CharField(
                blank=True,
                default="",
                help_text="预留；只登记地址，不在请求中信任任意用户输入",
                max_length=512,
                verbose_name="健康检查地址",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="last_verified_at",
            field=models.DateTimeField(
                blank=True, null=True, verbose_name="最近验证时间"
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="last_verified_by",
            field=models.CharField(
                blank=True, default="", max_length=64, verbose_name="最近验证人"
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="oa_app_id",
            field=models.CharField(
                blank=True,
                default="",
                help_text="泛微 OA 应用编号，不保存 OA 密钥",
                max_length=128,
                verbose_name="OA 应用标识",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="owner_department",
            field=models.CharField(
                blank=True,
                default="",
                help_text="系统维护或业务责任部门",
                max_length=128,
                verbose_name="责任部门",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="system_code",
            field=models.CharField(
                blank=True,
                db_index=True,
                default="",
                help_text="系统接入登记用的稳定标识，不使用名称或 URL 作为主键",
                max_length=64,
                verbose_name="系统标识",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="vendor_name",
            field=models.CharField(
                blank=True,
                default="",
                help_text="外部厂商或内部维护团队",
                max_length=128,
                verbose_name="厂商/维护方",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="verification_status",
            field=models.CharField(
                choices=[
                    ("unverified", "未验证"),
                    ("testing", "联调中"),
                    ("verified", "已验证"),
                    ("expired", "已失效"),
                ],
                default="unverified",
                help_text="未验证 / 联调中 / 已验证 / 已失效；可免密发布前应完成真实链路验证",
                max_length=16,
                verbose_name="验证状态",
            ),
        ),
        migrations.AlterField(
            model_name="ssoapplink",
            name="access_mode",
            field=models.CharField(
                choices=[
                    ("iam", "竹云免密"),
                    ("oa", "经 OA"),
                    ("internal", "内部票据"),
                    ("link", "普通链接"),
                ],
                default="link",
                help_text="iam 竹云免密 / oa 经 OA / internal 内部票据 / link 普通链接",
                max_length=16,
                verbose_name="接入方式",
            ),
        ),
    ]
