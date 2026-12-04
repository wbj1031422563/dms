from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("sso_apps", "0013_ssoapcapabilityinvocation"),
    ]

    operations = [
        migrations.AddField(
            model_name="ssoappcapability",
            name="access_scope",
            field=models.CharField(
                choices=[
                    ("inherit_app", "继承系统入口范围"),
                    ("all", "系统可见用户"),
                    ("role", "指定角色"),
                    ("dept", "指定部门"),
                ],
                db_index=True,
                default="inherit_app",
                help_text="继承系统入口范围或进一步限制到角色/部门；不扩大系统入口可见范围",
                max_length=16,
                verbose_name="调用范围",
            ),
        ),
        migrations.AddField(
            model_name="ssoappcapability",
            name="target_dept",
            field=models.ManyToManyField(
                blank=True,
                db_constraint=False,
                related_name="sso_capability_target_depts",
                db_table="dvadmin_sso_app_capability_target_dept",
                to="system.dept",
                verbose_name="可调用部门",
            ),
        ),
        migrations.AddField(
            model_name="ssoappcapability",
            name="target_role",
            field=models.ManyToManyField(
                blank=True,
                db_constraint=False,
                related_name="sso_capability_target_roles",
                db_table="dvadmin_sso_app_capability_target_role",
                to="system.role",
                verbose_name="可调用角色",
            ),
        ),
    ]
