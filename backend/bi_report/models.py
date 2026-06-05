from django.db import models
from dvadmin.system.models import Users,Dept,Role
from dvadmin.utils.models import table_prefix
from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel

# Create your models here.
class BiReport(SoftDeleteCoreModel):
    """统一快捷工具：BI报表 & AI助手，支持按用户/角色/部门混合授权（OR 逻辑）。"""
    STATUS_DISABLED = 0
    STATUS_ENABLED = 1
    STATUS_CHOICES = (
        (STATUS_DISABLED, "停用"),
        (STATUS_ENABLED, "启用"),
    )

    TYPE_BI_REPORT = 'bi_report'
    TYPE_AI_ASSISTANT = 'ai_assistant'
    TYPE_CHOICES = (
        (TYPE_BI_REPORT, 'BI报表'),
        (TYPE_AI_ASSISTANT, 'AI助手'),
    )

    name = models.CharField(max_length=128, verbose_name="名称", help_text="名称")
    type = models.CharField(
        max_length=20,
        choices=TYPE_CHOICES,
        default=TYPE_BI_REPORT,
        verbose_name="类型",
        help_text="类型",
        db_index=True,
    )
    icon = models.CharField(max_length=32, blank=True, default="ChatDotRound", verbose_name="图标", help_text="Element Plus 图标名称")
    icon_image = models.CharField(max_length=512, blank=True, default="", verbose_name="自定义图标", help_text="自定义上传的图标路径")
    iframe_url = models.TextField(verbose_name="第三方报表地址", help_text="第三方报表地址")
    sort = models.IntegerField(default=0, verbose_name="排序", help_text="排序")
    status = models.SmallIntegerField(
        default=STATUS_ENABLED,
        choices=STATUS_CHOICES,
        verbose_name="状态",
        help_text="状态",
    )
    memo = models.TextField(blank=True, null=True, verbose_name="备注", help_text="备注")
    is_all = models.BooleanField(
        default=False,
        verbose_name="全员可见",
        help_text="开启后所有用户均可使用此报表",
    )
    target_user = models.ManyToManyField(
        to=Users,
        related_name="bi_report_targets",
        blank=True,
        verbose_name="目标用户",
        help_text="目标用户",
    )
    target_dept = models.ManyToManyField(
        to=Dept,
        blank=True,
        db_constraint=False,
        verbose_name="目标部门",
        help_text="目标部门",
    )
    target_role = models.ManyToManyField(
        to=Role,
        blank=True,
        db_constraint=False,
        verbose_name="目标角色",
        help_text="目标角色",
    )

    class Meta:
        app_label = "bi_report"
        db_table =  "bi_report"
        verbose_name = "快捷工具"
        verbose_name_plural = "快捷工具"
        ordering = ("sort", "id")