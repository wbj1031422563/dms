from django.db import models

from dvadmin.system.models import Dept, Role, Users
from dvadmin.utils.models import table_prefix
from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel


class AiAssistant(SoftDeleteCoreModel):
    """第三方 AI 助手链接，支持按用户/角色/部门混合授权（OR 逻辑）。"""

    STATUS_DISABLED = 0
    STATUS_ENABLED = 1
    STATUS_CHOICES = (
        (STATUS_DISABLED, "停用"),
        (STATUS_ENABLED, "启用"),
    )

    name = models.CharField(max_length=128, verbose_name="助手名称", help_text="助手名称")
    iframe_url = models.TextField(verbose_name="第三方助手地址", help_text="第三方助手地址")
    icon = models.CharField(max_length=32, blank=True, default="ChatDotRound", verbose_name="图标", help_text="Element Plus 图标名")
    icon_image = models.CharField(max_length=512, blank=True, default="", verbose_name="自定义图标", help_text="上传的图片路径（优先于 icon）")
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
        help_text="开启后所有用户均可使用此助手",
    )
    target_user = models.ManyToManyField(
        to=Users,
        related_name="ai_assistant_targets",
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
        app_label = "ai_knowledge"
        db_table = table_prefix + "ai_assistant"
        verbose_name = "AI助手"
        verbose_name_plural = verbose_name
        ordering = ("sort", "id")
