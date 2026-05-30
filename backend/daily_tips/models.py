from django.db import models



from dvadmin.utils.models import table_prefix

from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel





class DailyTipCategory(SoftDeleteCoreModel):

    """日常贴士分类（可配置）。"""



    name = models.CharField(max_length=64, verbose_name="显示名", help_text="如后勤服务、出行")

    code = models.CharField(

        max_length=32,

        unique=True,

        verbose_name="编码",

        help_text="稳定编码，如 logistics_meal",

    )

    color = models.CharField(

        max_length=16,

        blank=True,

        default="",

        verbose_name="标签色",

        help_text="如 #409EFF",

    )

    icon = models.CharField(

        max_length=32,

        blank=True,

        default="",

        verbose_name="图标",

        help_text="前端图标 key",

    )

    sort = models.IntegerField(default=0, verbose_name="排序", help_text="筛选器顺序")

    is_active = models.BooleanField(

        default=True,

        verbose_name="是否启用",

        help_text="停用后不可新发，历史帖仍显示原分类",

    )



    class Meta:

        db_table = table_prefix + "daily_tip_category"

        verbose_name = "日常贴士分类"

        verbose_name_plural = verbose_name

        ordering = ("sort", "id")



    def __str__(self):

        return self.name





class DailyTip(SoftDeleteCoreModel):

    """日常贴士主表。"""



    IMPORTANCE_CHOICES = (

        ("normal", "一般"),

        ("important", "重要"),

    )

    STATUS_CHOICES = (

        ("draft", "草稿"),

        ("published", "已发布"),

        ("offline", "已下架"),

    )



    title = models.CharField(max_length=120, verbose_name="标题", help_text="标题")

    category = models.ForeignKey(

        DailyTipCategory,

        on_delete=models.PROTECT,

        db_constraint=False,

        related_name="tips",

        verbose_name="分类",

        help_text="贴士分类",

    )

    summary = models.CharField(

        max_length=255,

        blank=True,

        default="",

        verbose_name="摘要",

        help_text="列表/首页展示",

    )

    content = models.TextField(

        blank=True,

        default="",

        verbose_name="正文",

        help_text="富文本 HTML",

    )

    highlights = models.JSONField(

        null=True,

        blank=True,

        verbose_name="要点块",

        help_text="可选 JSON：grid 键值对或 table 表格",

    )

    importance = models.CharField(

        max_length=16,

        choices=IMPORTANCE_CHOICES,

        default="normal",

        verbose_name="重要程度",

        help_text="normal/important",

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

    publish_start = models.DateField(

        null=True,

        blank=True,

        verbose_name="生效开始日期",

        help_text="按自然日；为空表示立即生效",

    )

    publish_end = models.DateField(

        null=True,

        blank=True,

        verbose_name="生效结束日期",

        help_text="按自然日，含结束日当天；为空表示长期有效",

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

        max_length=128,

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


