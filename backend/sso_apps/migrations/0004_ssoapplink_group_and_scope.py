# 重建迁移（2026-11-11）：
# 该文件在原始提交链中从未入库（0005 依赖它但文件缺失），
# 依据当前 models.py 与 0005~0009 的职责边界手工重建：
# 场景分组 / 接入方式 / 发布状态 / 负责人 / 可见范围（部门+角色 M2M）。
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("sso_apps", "0003_ssoapplink_iam_target_system_id"),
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
                max_length=32,
                verbose_name="场景分组",
                help_text="首页按此分组展示",
            ),
        ),
        migrations.AddField(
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
                max_length=16,
                verbose_name="接入方式",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="release_state",
            field=models.CharField(
                choices=[
                    ("building", "建设中"),
                    ("link", "仅链接"),
                    ("sso", "可免密"),
                ],
                default="link",
                max_length=16,
                verbose_name="发布状态",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="owner_name",
            field=models.CharField(
                blank=True,
                default="",
                max_length=64,
                verbose_name="负责人",
                help_text="出问题找谁",
            ),
        ),
        migrations.AddField(
            model_name="ssoapplink",
            name="scope_type",
            field=models.IntegerField(
                choices=[(1, "按角色"), (2, "按部门"), (3, "全员")],
                default=3,
                verbose_name="可见范围",
                help_text="1 按角色 / 2 按部门 / 3 全员。部门按用户所在科室或部门的上级链匹配，选中上级则下级可见",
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
    ]
