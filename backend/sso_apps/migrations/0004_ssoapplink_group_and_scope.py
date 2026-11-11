from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("sso_apps", "0003_ssoapplink_iam_target_system_id"),
        ("system", "0004_users_section_dept"),
    ]

    operations = [
        migrations.AddField(
            model_name="ssoapplink",
            name="scene_group",
            field=models.CharField(
                choices=[
                    ("project", "项目"),
                    ("test", "试验"),
                    ("data", "数据"),
                    ("quality", "质量"),
                    ("knowledge", "知识"),
                    ("office", "办公"),
                    ("other", "未分类"),
                ],
                default="other",
                help_text="首页按此分组展示",
                max_length=32,
                verbose_name="场景分组",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="access_mode",
            field=models.CharField(
                choices=[("iam", "竹云免密"), ("oa", "经 OA"), ("link", "普通链接")],
                default="link",
                help_text="iam 竹云免密 / oa 经 OA / link 普通链接",
                max_length=16,
                verbose_name="接入方式",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="release_state",
            field=models.CharField(
                choices=[("building", "建设中"), ("link", "仅链接"), ("sso", "可免密")],
                default="link",
                help_text="建设中不可点；仅链接直接打开地址；可免密且接入方式为竹云时走中转页。OA 免密未对用户开放前，oa 仍按普通链接打开",
                max_length=16,
                verbose_name="发布状态",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="owner_name",
            field=models.CharField(blank=True, default="", help_text="出问题找谁", max_length=64, verbose_name="负责人"),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="scope_type",
            field=models.IntegerField(
                choices=[(1, "按角色"), (2, "按部门"), (3, "全员")],
                default=3,
                help_text="1 按角色 / 2 按部门 / 3 全员。部门按用户所在科室或部门的上级链匹配，选中上级则下级可见",
                verbose_name="可见范围",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="target_dept",
            field=models.ManyToManyField(
                blank=True,
                db_constraint=False,
                db_table="dvadmin_sso_app_link_target_dept",
                help_text="scope_type=2 时生效。选中某部门后，该部门及其下级人员可见",
                related_name="sso_app_target_depts",
                to="system.dept",
                verbose_name="可见部门",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="target_role",
            field=models.ManyToManyField(
                blank=True,
                db_constraint=False,
                db_table="dvadmin_sso_app_link_target_role",
                help_text="scope_type=1 时生效",
                related_name="sso_app_target_roles",
                to="system.role",
                verbose_name="可见角色",
            ),
        ),
        migrations.AlterField(
            model_name="ssoapplink",
            name="iam_target_system_id",
            field=models.CharField(
                blank=True,
                default="",
                help_text="目标系统在竹云的应用编号。免密是否生效由「接入方式=竹云免密」且「发布状态=可免密」决定，不靠本字段单独开关",
                max_length=128,
                verbose_name="IAM目标系统ID",
            ),
        ),
    ]
