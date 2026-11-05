from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("system", "0005_alter_loginlog_login_type"),
    ]

    operations = [
        migrations.CreateModel(
            name="AuthAuditLog",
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
                    "provider",
                    models.CharField(
                        choices=[
                            ("local", "本地账号"),
                            ("iam", "竹云 IAM"),
                            ("oa", "泛微 OA"),
                            ("internal", "内部 SSO"),
                        ],
                        db_index=True,
                        help_text="local/iam/oa/internal",
                        max_length=16,
                        verbose_name="认证提供方",
                    ),
                ),
                (
                    "action",
                    models.CharField(
                        choices=[
                            ("login", "登录"),
                            ("issue_ticket", "签发票据"),
                            ("introspect", "验证票据"),
                            ("exchange", "换取身份"),
                            ("redirect", "跳转"),
                        ],
                        db_index=True,
                        help_text="认证或跳转动作",
                        max_length=24,
                        verbose_name="动作",
                    ),
                ),
                (
                    "result",
                    models.CharField(
                        choices=[("success", "成功"), ("failure", "失败")],
                        db_index=True,
                        help_text="success/failure",
                        max_length=12,
                        verbose_name="结果",
                    ),
                ),
                (
                    "error_code",
                    models.CharField(
                        blank=True,
                        db_index=True,
                        default="",
                        help_text="不保存外部响应中的敏感内容",
                        max_length=64,
                        verbose_name="统一错误码",
                    ),
                ),
                (
                    "username",
                    models.CharField(
                        blank=True,
                        db_index=True,
                        default="",
                        help_text="失败时记录用户输入账号，成功时记录换取到的账号",
                        max_length=150,
                        verbose_name="账号",
                    ),
                ),
                (
                    "source_system",
                    models.CharField(
                        blank=True,
                        db_index=True,
                        default="",
                        help_text="例如 OA 或 sys_x",
                        max_length=128,
                        verbose_name="来源系统",
                    ),
                ),
                (
                    "target_system",
                    models.CharField(
                        blank=True,
                        db_index=True,
                        default="",
                        help_text="例如 DMS 或 sys_x",
                        max_length=128,
                        verbose_name="目标系统",
                    ),
                ),
                (
                    "ip",
                    models.CharField(
                        blank=True, default="", max_length=64, verbose_name="客户端 IP"
                    ),
                ),
                (
                    "detail",
                    models.JSONField(
                        blank=True,
                        default=dict,
                        help_text="仅允许非敏感的状态字段",
                        verbose_name="安全上下文",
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
                    "subject_user",
                    models.ForeignKey(
                        blank=True,
                        db_constraint=False,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="auth_audit_logs",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="关联用户",
                    ),
                ),
            ],
            options={
                "verbose_name": "统一认证审计",
                "verbose_name_plural": "统一认证审计",
                "db_table": "dvadmin_system_auth_audit_log",
                "ordering": ("-create_datetime",),
                "indexes": [
                    models.Index(
                        fields=["provider", "action", "result"],
                        name="auth_audit_route_idx",
                    ),
                    models.Index(
                        fields=["target_system", "create_datetime"],
                        name="auth_audit_target_idx",
                    ),
                ],
            },
        ),
    ]
