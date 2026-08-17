from django.db import models
from dvadmin.system.models import Users,Dept,Role
from dvadmin.utils.models import CoreModel, table_prefix
from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel

# Create your models here.
class BiReport(SoftDeleteCoreModel):
    """第三方BI报表,支持按用户/角色/部门混合授权（OR 逻辑）。"""
    STATUS_DISABLED = 0
    STATUS_ENABLED = 1
    STATUS_CHOICES = (
        (STATUS_DISABLED, "停用"),
        (STATUS_ENABLED, "启用"),
    )
    TYPE_CHOICES = (
        ("bi_report", "BI报表"),
        ("ai_assistant", "AI助手"),
    )
    type = models.CharField(
        max_length=20, default="bi_report", choices=TYPE_CHOICES,
        verbose_name="类型", help_text="条目类型：BI报表 / AI助手",
    )
    name = models.CharField(max_length=128, verbose_name="报表名称", help_text="报表名称")
    iframe_url = models.TextField(verbose_name="第三方报表地址", help_text="第三方报表地址")
    sort = models.IntegerField(default=0, verbose_name="排序", help_text="排序")
    status = models.SmallIntegerField(
        default=STATUS_ENABLED,
        choices=STATUS_CHOICES,
        verbose_name="状态",
        help_text="状态",
    )
    memo = models.TextField(blank=True, null=True, verbose_name="备注", help_text="备注")
    icon = models.CharField(
        max_length=32, blank=True, default="DataAnalysis",
        verbose_name="图标", help_text="Element Plus 图标名，如 DataAnalysis, Histogram, TrendCharts 等"
    )
    icon_image = models.CharField(
        max_length=512, blank=True, default="",
        verbose_name="自定义图标", help_text="上传的图片路径（优先于 icon 字段）"
    )
    tags = models.JSONField(default=list, blank=True, verbose_name="标签", help_text="标签列表")
    metadata = models.JSONField(default=dict, blank=True, verbose_name="自定义属性", help_text="自定义键值对")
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
        verbose_name = "BI报表"
        verbose_name_plural = verbose_name
        ordering = ("sort", "id")


class BiReportPushRecord(CoreModel):
    """BI报表推送记录：记录每个用户已接收过某报表的推送。"""
    report = models.ForeignKey(
        to=BiReport,
        on_delete=models.CASCADE,
        db_constraint=False,
        related_name="push_records",
        verbose_name="报表",
        help_text="报表",
    )
    user = models.ForeignKey(
        to=Users,
        on_delete=models.CASCADE,
        db_constraint=False,
        related_name="bi_report_push_records",
        verbose_name="用户",
        help_text="用户",
    )
    pushed_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="推送时间",
        help_text="推送时间",
    )

    class Meta:
        app_label = "bi_report"
        db_table = f"{table_prefix}bi_report_push_record"
        verbose_name = "BI报表推送记录"
        verbose_name_plural = verbose_name
        ordering = ("-pushed_at",)
        unique_together = ("report", "user")
