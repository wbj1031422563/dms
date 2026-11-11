# 本地重建（与服务器 0005 同名等价）：贴士接收范围字段 + 值班排班表（不含 0006 的推送字段）。
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("daily_tips", "0004_auto_localrepair"),
        ("system", "0004_users_section_dept"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="dailytip",
            name="scope_type",
            field=models.IntegerField(
                choices=[
                    (0, "指定用户"),
                    (1, "按角色"),
                    (2, "按部门"),
                    (3, "全员"),
                    (4, "指定用户+部门"),
                ],
                default=3,
                help_text="0 指定用户 / 1 按角色 / 2 按部门 / 3 全员 / 4 指定用户+部门",
                verbose_name="接收范围",
            ),
        ),
        migrations.AddField(
            model_name="dailytip",
            name="pushed_user",
            field=models.ManyToManyField(
                blank=True,
                db_constraint=False,
                db_table="dvadmin_daily_tip_pushed_user",
                help_text="记录已推送用户，用于补推去重",
                related_name="pushed_daily_tips",
                to=settings.AUTH_USER_MODEL,
                verbose_name="已推送用户",
            ),
        ),
        migrations.AddField(
            model_name="dailytip",
            name="target_dept",
            field=models.ManyToManyField(
                blank=True,
                db_constraint=False,
                db_table="dvadmin_daily_tip_target_dept",
                help_text="部门下所有用户接收",
                related_name="targeted_daily_tips",
                to="system.dept",
                verbose_name="目标部门",
            ),
        ),
        migrations.AddField(
            model_name="dailytip",
            name="target_user",
            field=models.ManyToManyField(
                blank=True,
                db_constraint=False,
                db_table="dvadmin_daily_tip_target_user",
                help_text="指定用户接收",
                related_name="targeted_daily_tips",
                to=settings.AUTH_USER_MODEL,
                verbose_name="目标用户",
            ),
        ),
        migrations.CreateModel(
            name="DutySchedule",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        help_text="Id",
                        primary_key=True,
                        serialize=False,
                        verbose_name="Id",
                    ),
                ),
                (
                    "description",
                    models.CharField(
                        blank=True,
                        help_text="描述",
                        max_length=255,
                        null=True,
                        verbose_name="描述",
                    ),
                ),
                (
                    "modifier",
                    models.CharField(
                        blank=True,
                        help_text="修改人",
                        max_length=255,
                        null=True,
                        verbose_name="修改人",
                    ),
                ),
                (
                    "dept_belong_id",
                    models.CharField(
                        blank=True,
                        help_text="数据归属部门",
                        max_length=255,
                        null=True,
                        verbose_name="数据归属部门",
                    ),
                ),
                (
                    "update_datetime",
                    models.DateTimeField(
                        auto_now=True,
                        help_text="修改时间",
                        null=True,
                        verbose_name="修改时间",
                    ),
                ),
                (
                    "create_datetime",
                    models.DateTimeField(
                        auto_now_add=True,
                        help_text="创建时间",
                        null=True,
                        verbose_name="创建时间",
                    ),
                ),
                (
                    "is_deleted",
                    models.BooleanField(
                        db_index=True,
                        default=False,
                        help_text="是否删除",
                        verbose_name="是否删除",
                    ),
                ),
                (
                    "duty_date",
                    models.DateField(
                        db_index=True,
                        help_text="值班日期（自然日）",
                        verbose_name="值班日期",
                    ),
                ),
                (
                    "leader_name",
                    models.CharField(
                        help_text="值班领导姓名", max_length=64, verbose_name="值班人员"
                    ),
                ),
                (
                    "leader_title",
                    models.CharField(
                        blank=True,
                        default="",
                        help_text="职务/部门",
                        max_length=128,
                        verbose_name="职务",
                    ),
                ),
                (
                    "leader_phone",
                    models.CharField(
                        blank=True,
                        default="",
                        help_text="联系电话",
                        max_length=32,
                        verbose_name="联系电话",
                    ),
                ),
                (
                    "duty_type",
                    models.CharField(
                        choices=[
                            ("leader", "领导值班"),
                            ("holiday", "节假日值班"),
                            ("night", "夜班值班"),
                            ("other", "其他"),
                        ],
                        default="leader",
                        help_text="领导值班 / 节假日值班 / 夜班值班 / 其他",
                        max_length=16,
                        verbose_name="值班类型",
                    ),
                ),
                (
                    "time_slot",
                    models.CharField(
                        choices=[
                            ("all_day", "全天"),
                            ("morning", "上午"),
                            ("afternoon", "下午"),
                            ("night", "夜间"),
                        ],
                        default="all_day",
                        help_text="全天 / 上午 / 下午 / 夜间",
                        max_length=16,
                        verbose_name="时段",
                    ),
                ),
                (
                    "remark",
                    models.TextField(
                        blank=True,
                        default="",
                        help_text="值班备注/注意事项",
                        verbose_name="备注",
                    ),
                ),
                (
                    "sort",
                    models.IntegerField(
                        default=1, help_text="同日多人时按排序展示", verbose_name="排序"
                    ),
                ),
                (
                    "creator",
                    models.ForeignKey(
                        db_constraint=False,
                        help_text="创建人",
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_query_name="creator_query",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="创建人",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        blank=True,
                        db_constraint=False,
                        help_text="关联系统用户，用于首页推送个人信息",
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="duty_schedules",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="关联用户",
                    ),
                ),
            ],
            options={
                "verbose_name": "领导值班排班",
                "verbose_name_plural": "领导值班排班",
                "db_table": "dvadmin_daily_tip_duty_schedule",
                "ordering": ("duty_date", "sort", "id"),
                "unique_together": {("duty_date", "leader_name", "time_slot")},
                "indexes": [
                    models.Index(
                        fields=["duty_date"], name="dvadmin_dai_duty_da_8d3963_idx"
                    ),
                    models.Index(
                        fields=["duty_date", "duty_type"],
                        name="dvadmin_dai_duty_da_02ba5a_idx",
                    ),
                ],
            },
        ),
    ]
