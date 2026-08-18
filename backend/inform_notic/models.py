from django.db import models

from dvadmin.utils.models import table_prefix
from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel


class NoticeCategory(SoftDeleteCoreModel):
    name = models.CharField(max_length=64, verbose_name="分类名称", help_text="分类名称")
    code = models.CharField(
        max_length=32, unique=True, verbose_name="分类编码", help_text="分类编码"
    )
    sort = models.IntegerField(default=0, verbose_name="排序", help_text="排序")

    class Meta:
        db_table = "inform_notice_category"
        verbose_name = "通知分类"
        verbose_name_plural = verbose_name
        ordering = ("sort",)


class Notice(SoftDeleteCoreModel):
    NOTICE_TYPE_CHOICES = (
        ("urgent", "紧急通知"),
        ("normal", "普通公告"),
    )
    STATUS_CHOICES = (
        ("draft", "草稿"),
        ("published", "已发布"),
        ("revoked", "已撤回"),
        ("archived", "已归档"),
    )
    SCOPE_TYPE_CHOICES = (
        (0, "指定用户"),
        (1, "按角色"),
        (2, "按部门"),
        (3, "全员"),
        (4, "指定用户+部门"),
    )

    title = models.CharField(max_length=200, verbose_name="标题", help_text="标题")
    content = models.TextField(verbose_name="内容", help_text="富文本内容（HTML）")
    notice_type = models.CharField(
        max_length=16,
        choices=NOTICE_TYPE_CHOICES,
        default="normal",
        verbose_name="通知类型",
        help_text="通知类型",
    )
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default="draft",
        verbose_name="状态",
        help_text="通知状态",
    )
    publish_at = models.DateTimeField(
        null=True, blank=True, verbose_name="发布时间", help_text="发布时间"
    )
    scope_type = models.IntegerField(
        choices=SCOPE_TYPE_CHOICES,
        default=0,
        verbose_name="接收范围类型",
        help_text="接收范围类型：0 指定用户 / 1 角色 / 2 部门 / 3 全员 / 4 指定用户+部门",
    )
    target_user = models.ManyToManyField(
        to="system.Users",
        blank=True,
        db_constraint=False,
        related_name="notice_target_users",
        verbose_name="目标用户",
        help_text="scope_type=0 或 4 时指定",
    )
    target_dept = models.ManyToManyField(
        to="system.Dept",
        blank=True,
        db_constraint=False,
        related_name="notice_target_depts",
        verbose_name="目标部门",
        help_text="scope_type=2 或 4 时指定",
    )
    target_role = models.ManyToManyField(
        to="system.Role",
        blank=True,
        db_constraint=False,
        related_name="notice_target_roles",
        verbose_name="目标角色",
        help_text="scope_type=1 时指定",
    )
    category = models.ForeignKey(
        NoticeCategory,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_constraint=False,
        verbose_name="通知分类",
        help_text="通知分类",
    )
    is_top = models.BooleanField(
        default=False, verbose_name="是否置顶", help_text="是否置顶"
    )

    class Meta:
        db_table = "inform_notice"
        verbose_name = "通知公告"
        verbose_name_plural = verbose_name
        ordering = ("-is_top", "-publish_at", "-create_datetime")
        indexes = [
            models.Index(fields=["notice_type", "status"]),
            models.Index(fields=["publish_at"]),
            models.Index(fields=["scope_type"]),
        ]


class NoticeRecipient(SoftDeleteCoreModel):
    READ_STATUS_CHOICES = (
        ("unread", "未读"),
        ("read", "已读"),
    )
    PUSH_STATUS_CHOICES = (
        ("pending", "待推送"),
        ("pushed", "已推送"),
        ("failed", "推送失败"),
    )

    notice = models.ForeignKey(
        Notice,
        on_delete=models.CASCADE,
        db_constraint=False,
        related_name="recipients",
        verbose_name="关联通知",
        help_text="关联通知",
    )
    recipient = models.ForeignKey(
        "system.Users",
        on_delete=models.CASCADE,
        db_constraint=False,
        related_name="notice_received",
        verbose_name="接收人",
        help_text="接收人",
    )
    read_status = models.CharField(
        max_length=16,
        choices=READ_STATUS_CHOICES,
        default="unread",
        verbose_name="阅读状态",
        help_text="阅读状态",
    )
    read_at = models.DateTimeField(
        null=True, blank=True, verbose_name="阅读时间", help_text="阅读时间"
    )
    push_status = models.CharField(
        max_length=16,
        choices=PUSH_STATUS_CHOICES,
        default="pending",
        verbose_name="推送状态",
        help_text="推送状态",
    )

    class Meta:
        db_table = "inform_notice_recipient"
        verbose_name = "通知接收人"
        verbose_name_plural = verbose_name
        constraints = [
            models.UniqueConstraint(
                fields=["notice", "recipient"],
                name="inform_notic_notice_recipient_uniq",
            ),
        ]
        indexes = [
            models.Index(fields=["recipient", "read_status"]),
            models.Index(fields=["notice", "read_status"]),
        ]


class NoticeAttachment(SoftDeleteCoreModel):
    KIND_CHOICES = (
        ("download", "独立附件"),
        ("editor", "正文插图"),
    )

    notice = models.ForeignKey(
        Notice,
        on_delete=models.CASCADE,
        db_constraint=False,
        related_name="attachments",
        verbose_name="关联通知",
        help_text="关联通知",
    )
    kind = models.CharField(
        max_length=16,
        choices=KIND_CHOICES,
        default="editor",
        verbose_name="附件类型",
        help_text="download=独立下载附件；editor=富文本插图",
    )
    file_name = models.CharField(
        max_length=255, verbose_name="文件名", help_text="原始文件名"
    )
    file_url = models.CharField(
        max_length=1024,
        verbose_name="文件地址",
        help_text="MinIO 存储地址",
    )
    file_size = models.BigIntegerField(
        null=True, blank=True, verbose_name="文件大小", help_text="字节数"
    )
    mime_type = models.CharField(
        max_length=128,
        blank=True,
        default="",
        verbose_name="MIME 类型",
        help_text="用于前端选择预览引擎",
    )
    sort = models.IntegerField(default=0, verbose_name="排序", help_text="排序")

    class Meta:
        db_table = "inform_notice_attachment"
        verbose_name = "通知附件"
        verbose_name_plural = verbose_name
        ordering = ("sort", "id")


class NoticeAuditLog(SoftDeleteCoreModel):
    ACTION_CHOICES = (
        ("create", "创建"),
        ("publish", "发布"),
        ("revoke", "撤回"),
        ("archive", "归档"),
        ("delete", "删除"),
        ("re_push", "补推"),
    )

    notice = models.ForeignKey(
        Notice,
        on_delete=models.CASCADE,
        db_constraint=False,
        related_name="audit_logs",
        verbose_name="关联通知",
        help_text="关联通知",
    )
    action = models.CharField(
        max_length=16,
        choices=ACTION_CHOICES,
        verbose_name="操作类型",
        help_text="操作类型",
    )
    operator = models.ForeignKey(
        "system.Users",
        on_delete=models.SET_NULL,
        null=True,
        db_constraint=False,
        related_name="notice_audit_logs_as_operator",
        verbose_name="操作人",
        help_text="操作人",
    )
    detail = models.TextField(
        blank=True, default="", verbose_name="操作详情", help_text="操作详情"
    )

    class Meta:
        db_table = "inform_notice_audit_log"
        verbose_name = "通知审计日志"
        verbose_name_plural = verbose_name
        ordering = ("-create_datetime",)
