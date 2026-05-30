from django.db import models

from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel


class PartyCommitteeCategory(SoftDeleteCoreModel):
    """党委信息宣传分类。"""

    name = models.CharField(max_length=64, verbose_name="分类名称", help_text="分类名称")
    code = models.CharField(
        max_length=32, unique=True, verbose_name="分类编码", help_text="分类编码"
    )
    sort = models.IntegerField(default=0, verbose_name="排序", help_text="排序")

    class Meta:
        db_table = "party_committee_category"
        verbose_name = "党委宣传分类"
        verbose_name_plural = verbose_name
        ordering = ("sort", "id")


class PartyCommitteeItem(SoftDeleteCoreModel):
    """党委信息宣传主表。"""

    STATUS_CHOICES = (
        ("draft", "草稿"),
        ("published", "已发布"),
        ("offline", "已下架"),
        ("archived", "已归档"),
    )

    title = models.CharField(max_length=200, verbose_name="标题", help_text="标题")
    summary = models.CharField(
        max_length=500,
        blank=True,
        default="",
        verbose_name="摘要",
        help_text="一行摘要",
    )
    category = models.ForeignKey(
        PartyCommitteeCategory,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_constraint=False,
        verbose_name="分类",
        help_text="党委宣传分类",
    )
    content = models.TextField(
        blank=True,
        default="",
        verbose_name="正文",
        help_text="富文本 HTML，可与外链并存",
    )
    link_url = models.CharField(
        max_length=1024,
        blank=True,
        default="",
        verbose_name="外链",
        help_text="外链 URL，与正文至少其一便于阅读",
    )
    cover = models.CharField(
        max_length=1024,
        blank=True,
        default="",
        verbose_name="封面图",
        help_text="存储侧地址：MinIO 等为对象键，本地为相对路径",
    )
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default="draft",
        verbose_name="状态",
        help_text="草稿/已发布/已下架/已归档",
    )
    publish_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="发布时间",
        help_text="发布时间，用于排序",
    )
    expire_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="过期时间",
        help_text="到期后不参与首页与对外列表",
    )
    weight = models.IntegerField(
        default=0,
        verbose_name="权重",
        help_text="越大越靠前",
    )
    show_on_home = models.BooleanField(
        default=True,
        verbose_name="首页展示",
        help_text="是否参与首页党委宣传区",
    )

    class Meta:
        db_table = "party_committee_item"
        verbose_name = "党委宣传条目"
        verbose_name_plural = verbose_name
        ordering = ("-weight", "-publish_at", "-id")
        indexes = [
            models.Index(fields=["status", "show_on_home"]),
            models.Index(fields=["publish_at"]),
            models.Index(fields=["category"]),
        ]


class PartyCommitteeAttachment(SoftDeleteCoreModel):
    """党委宣传上传文件（正文插图、封面、独立附件等）。"""

    KIND_CHOICES = (
        ("download", "独立附件"),
        ("editor", "正文插图"),
        ("cover", "封面图"),
    )

    item = models.ForeignKey(
        PartyCommitteeItem,
        on_delete=models.CASCADE,
        db_constraint=False,
        related_name="attachments",
        verbose_name="关联条目",
        help_text="关联党委宣传条目",
    )
    kind = models.CharField(
        max_length=16,
        choices=KIND_CHOICES,
        default="editor",
        verbose_name="附件类型",
        help_text="download=独立附件；editor=正文插图；cover=封面",
    )

    file_name = models.CharField(
        max_length=255, verbose_name="文件名", help_text="原来的文件名"
    )

    file_url = models.CharField(
        max_length=1024,
        verbose_name="文件地址",
        help_text="与通知附件一致：MinIO 存对象键，其它引擎存返回路径",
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
        db_table = "party_committee_attachment"
        verbose_name = "党委宣传附件"
        verbose_name_plural = verbose_name
        ordering = ("sort", "id")
