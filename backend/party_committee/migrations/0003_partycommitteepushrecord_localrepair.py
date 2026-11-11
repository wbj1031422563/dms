# 本地重建：党委宣传推送记录表（服务器后续迁移的等价实现；本地库缺该表，真实执行）
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("party_committee", "0002_alter_partycommitteeattachment_options_and_more"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="PartyCommitteePushRecord",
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
                    "read_status",
                    models.CharField(
                        choices=[("unread", "未读"), ("read", "已读")],
                        default="unread",
                        help_text="阅读状态",
                        max_length=16,
                        verbose_name="阅读状态",
                    ),
                ),
                (
                    "read_at",
                    models.DateTimeField(
                        blank=True,
                        help_text="阅读时间",
                        null=True,
                        verbose_name="阅读时间",
                    ),
                ),
                (
                    "push_status",
                    models.CharField(
                        choices=[
                            ("pending", "待推送"),
                            ("pushed", "已推送"),
                            ("failed", "推送失败"),
                        ],
                        default="pending",
                        help_text="推送状态",
                        max_length=16,
                        verbose_name="推送状态",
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
                    "party_committee_item",
                    models.ForeignKey(
                        db_constraint=False,
                        help_text="关联党委宣传条目",
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="push_records",
                        to="party_committee.partycommitteeitem",
                        verbose_name="关联党委宣传条目",
                    ),
                ),
                (
                    "recipient",
                    models.ForeignKey(
                        db_constraint=False,
                        help_text="接收人",
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="party_committee_received",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="接收人",
                    ),
                ),
            ],
            options={
                "verbose_name": "党委宣传推送记录",
                "verbose_name_plural": "党委宣传推送记录",
                "db_table": "party_committee_push_record",
                "indexes": [
                    models.Index(
                        fields=["recipient", "read_status"],
                        name="party_commi_recipie_28ae02_idx",
                    ),
                    models.Index(
                        fields=["party_committee_item", "read_status"],
                        name="party_commi_party_c_ae2a2d_idx",
                    ),
                ],
            },
        ),
        migrations.AddConstraint(
            model_name="partycommitteepushrecord",
            constraint=models.UniqueConstraint(
                fields=("party_committee_item", "recipient"),
                name="party_committee_push_record_uniq",
            ),
        ),
    ]
