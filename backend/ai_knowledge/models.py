from django.db import models

from dvadmin.system.models import Dept, Role, Users
from dvadmin.utils.models import table_prefix
from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel


class AiAssistant(SoftDeleteCoreModel):
    """第三方 AI 助手链接，支持按用户/角色/部门/全员授权。"""

    STATUS_DISABLED = 0
    STATUS_ENABLED = 1
    STATUS_CHOICES = (
        (STATUS_DISABLED, "停用"),
        (STATUS_ENABLED, "启用"),
    )

    name = models.CharField(max_length=128, verbose_name="助手名称", help_text="助手名称")
    iframe_url = models.TextField(verbose_name="第三方助手地址", help_text="第三方助手地址")
    sort = models.IntegerField(default=0, verbose_name="排序", help_text="排序")
    status = models.SmallIntegerField(
        default=STATUS_ENABLED,
        choices=STATUS_CHOICES,
        verbose_name="状态",
        help_text="状态",
    )
    memo = models.TextField(blank=True, null=True, verbose_name="备注", help_text="备注")
    target_type = models.IntegerField(default=0, verbose_name="目标类型", help_text="目标类型")
    target_user = models.ManyToManyField(
        to=Users,
        related_name="ai_assistant_targets",
        through="AiAssistantTargetUser",
        through_fields=("ai_assistant", "users"),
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

    def delete(self, using=None, *args, **kwargs):
        """逻辑删除助手时，同步逻辑删除中间表 AiAssistantTargetUser。"""
        pk = self.pk
        if pk:
            AiAssistantTargetUser.objects.filter(ai_assistant_id=pk).update(is_deleted=True)
        super().delete(using=using, *args, **kwargs)


class AiAssistantTargetUser(SoftDeleteCoreModel):
    users = models.ForeignKey(
        Users,
        related_name="ai_assistant_target_user_rows",
        on_delete=models.CASCADE,
        db_constraint=False,
        verbose_name="关联用户",
        help_text="关联用户",
    )
    ai_assistant = models.ForeignKey(
        AiAssistant,
        on_delete=models.CASCADE,
        db_constraint=False,
        verbose_name="关联AI助手",
        help_text="关联AI助手",
    )

    class Meta:
        app_label = "ai_knowledge"
        db_table = table_prefix + "ai_assistant_target_user"
        verbose_name = "AI助手授权用户"
        verbose_name_plural = verbose_name
