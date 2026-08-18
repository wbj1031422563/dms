from django.db import models

from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel


class BulletinCategory(SoftDeleteCoreModel):
    """宣传栏分类（可后台自定义，与通知分类模式一致）。"""

    name = models.CharField(max_length=64, verbose_name="分类名称", help_text="分类名称")
    code = models.CharField(
        max_length=32, unique=True, verbose_name="分类编码", help_text="分类编码"
    )
    sort = models.IntegerField(default=0, verbose_name="排序", help_text="排序")

    class Meta:
        db_table = "inform_bulletin_category"
        verbose_name = "宣传栏分类"
        verbose_name_plural = verbose_name
        ordering = ("sort", "id")


class BulletinItem(SoftDeleteCoreModel):
    """内部宣传栏主表。"""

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
        help_text="一行摘要；跑马灯副文案",
    )
    category = models.ForeignKey(
        BulletinCategory,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_constraint=False,
        verbose_name="分类",
        help_text="宣传栏分类",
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
        help_text="存储侧地址：MinIO 等为对象键，本地为相对路径；展示由接口拼完整 URL",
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
        help_text="越大越靠前，置顶可提高权重",
    )
    show_on_home = models.BooleanField(
        default=True,
        verbose_name="首页展示",
        help_text="是否参与首页跑马灯",
    )

    
    SCOPE_TYPE_CHOICES = (
        (0, "指定用户"),
        (1, "按部门"),
        (2, "全员"),
        (3, "指定用户+部门"),
    )
    scope_type = models.IntegerField(
        choices=SCOPE_TYPE_CHOICES,
        default=2,
        verbose_name="接收范围类型",
        help_text="接收范围类型：0 指定用户 / 1 按部门 / 2 全员 / 3 指定用户+部门",
    )
    target_user = models.ManyToManyField(
        to="system.Users",
        blank=True,
        db_constraint=False,
        related_name="bulletin_target_users",
        verbose_name="目标用户",
        help_text="scope_type=0 或 3 时指定",
    )
    target_dept = models.ManyToManyField(
        to="system.Dept",
        blank=True,
        db_constraint=False,
        related_name="bulletin_target_depts",
        verbose_name="目标部门",
        help_text="scope_type=1 或 3 时指定",
    )
class Meta:
        db_table = "inform_bulletin_item"
        verbose_name = "宣传栏条目"
        verbose_name_plural = verbose_name
        ordering = ("-weight", "-publish_at", "-id")
        indexes = [
            models.Index(fields=["status", "show_on_home"]),
            models.Index(fields=["publish_at"]),
            models.Index(fields=["category"]),
        ]


class BulletinAttachment(SoftDeleteCoreModel):
    """宣传栏上传文件（正文插图、封面、独立附件等），用于精确清理对象存储。"""

    KIND_CHOICES = (
        ("download", "独立附件"),
        ("editor", "正文插图"),
        ("cover", "封面图"),
    )

    bulletin = models.ForeignKey(
        BulletinItem,
        on_delete=models.CASCADE,
        db_constraint=False,
        related_name="attachments",
        verbose_name="关联宣传栏",
        help_text="关联宣传栏",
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
        db_table = "inform_bulletin_attachment"
        verbose_name = "宣传栏附件"
        verbose_name_plural = verbose_name
        ordering = ("sort", "id")

