from django.db import models

from dvadmin.utils.models import table_prefix
from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel


class DailyTip(SoftDeleteCoreModel):
    """日常贴士主表。"""

    CATEGORY_CHOICES = (
        ("meal", "就餐时间"),
        ("shuttle", "班车信息"),
        ("office", "办公提示"),
        ("other", "其他"),
    )
    TIP_TYPE_CHOICES = (
        ("regular", "常规"),
        ("temporary", "临时调整"),
        ("attachment", "附件主导"),
    )
    STATUS_CHOICES = (
        ("draft", "草稿"),
        ("published", "已发布"),
        ("offline", "已下架"),
    )

    title = models.CharField(max_length=120, verbose_name="标题", help_text="标题")
    category = models.CharField(
        max_length=32,
        choices=CATEGORY_CHOICES,
        verbose_name="分类",
        help_text="meal/shuttle/office/other",
    )
    tip_type = models.CharField(
        max_length=16,
        choices=TIP_TYPE_CHOICES,
        default="regular",
        verbose_name="类型",
        help_text="常规/临时调整/附件主导",
    )
    summary = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name="摘要",
        help_text="列表展示用",
    )
    content = models.TextField(
        blank=True,
        default="",
        verbose_name="富文本补充说明",
        help_text="富文本 HTML",
    )
    structured_data = models.JSONField(
        null=True,
        blank=True,
        verbose_name="结构化数据",
        help_text="按 category 存储就餐/班车等结构化信息",
    )
    external_url = models.CharField(
        max_length=1024,
        blank=True,
        default="",
        verbose_name="外链",
        help_text="可选外链",
    )
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default="draft",
        verbose_name="状态",
        help_text="draft/published/offline",
    )
    weight = models.IntegerField(default=0, verbose_name="排序权重", help_text="越大越靠前")
    is_pinned = models.BooleanField(default=False, verbose_name="是否置顶", help_text="置顶优先")
    show_on_home = models.BooleanField(
        default=True,
        verbose_name="首页展示",
        help_text="是否参与首页展示",
    )
    publish_start = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="生效开始时间",
        help_text="为空表示立即生效",
    )
    publish_end = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="生效结束时间",
        help_text="为空表示长期有效",
    )
    override_of = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_constraint=False,
        related_name="overrides",
        verbose_name="覆盖的常规贴士",
        help_text="tip_type=temporary 时指向被覆盖的常规贴士",
    )

    class Meta:
        db_table = table_prefix + "daily_tip"
        verbose_name = "日常贴士"
        verbose_name_plural = verbose_name
        ordering = ("-is_pinned", "-weight", "-publish_start", "-id")
        indexes = [
            models.Index(fields=["status", "show_on_home"]),
            models.Index(fields=["category", "status"]),
            models.Index(fields=["publish_start", "publish_end"]),
        ]


class DailyTipAttachment(SoftDeleteCoreModel):
    """日常贴士附件。"""

    tip = models.ForeignKey(
        DailyTip,
        on_delete=models.CASCADE,
        db_constraint=False,
        related_name="attachments",
        verbose_name="所属贴士",
        help_text="所属贴士",
    )
    file_name = models.CharField(
        max_length=255, verbose_name="文件名", help_text="原始文件名"
    )
    file_url = models.CharField(
        max_length=1024,
        verbose_name="文件地址",
        help_text="MinIO 对象键或本地相对路径",
    )
    file_size = models.BigIntegerField(
        null=True, blank=True, verbose_name="文件大小", help_text="字节数"
    )
    mime_type = models.CharField(
        max_length=64,
        blank=True,
        default="",
        verbose_name="MIME 类型",
        help_text="用于前端选择预览引擎",
    )
    sort = models.IntegerField(default=0, verbose_name="排序", help_text="排序")

    class Meta:
        db_table = table_prefix + "daily_tip_attachment"
        verbose_name = "日常贴士附件"
        verbose_name_plural = verbose_name
        ordering = ("sort", "id")
