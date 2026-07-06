# -*- coding: utf-8 -*-
from django.conf import settings
from django.db import models

from dvadmin.utils.models import table_prefix
from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel


class Feedback(SoftDeleteCoreModel):
    """用户问题反馈工单。"""

    TYPE_BUG = "bug"
    TYPE_FEATURE = "feature"
    TYPE_QUESTION = "question"
    TYPE_OTHER = "other"
    TYPE_CHOICES = (
        (TYPE_BUG, "功能异常"),
        (TYPE_FEATURE, "功能建议"),
        (TYPE_QUESTION, "使用咨询"),
        (TYPE_OTHER, "其他"),
    )

    STATUS_PENDING = "pending"
    STATUS_PROCESSING = "processing"
    STATUS_RESOLVED = "resolved"
    STATUS_CLOSED = "closed"
    STATUS_CHOICES = (
        (STATUS_PENDING, "待处理"),
        (STATUS_PROCESSING, "处理中"),
        (STATUS_RESOLVED, "已解决"),
        (STATUS_CLOSED, "已关闭"),
    )

    feedback_type = models.CharField(
        max_length=16,
        choices=TYPE_CHOICES,
        default=TYPE_BUG,
        verbose_name="反馈类型",
        help_text="反馈类型",
    )
    title = models.CharField(max_length=200, verbose_name="标题", help_text="问题标题")
    content = models.TextField(verbose_name="问题描述", help_text="详细描述")
    page_url = models.CharField(
        max_length=500,
        blank=True,
        default="",
        verbose_name="页面地址",
        help_text="提交时所在页面 URL",
    )
    browser_info = models.CharField(
        max_length=500,
        blank=True,
        default="",
        verbose_name="浏览器信息",
        help_text="用户浏览器 UA 等",
    )
    attachments = models.JSONField(
        default=list,
        blank=True,
        verbose_name="附件",
        help_text="截图等附件 [{url, name, display_url}]",
    )
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
        verbose_name="处理状态",
        help_text="处理状态",
        db_index=True,
    )
    handler = models.ForeignKey(
        to=settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_constraint=False,
        related_name="handled_feedbacks",
        verbose_name="处理人",
        help_text="处理人",
    )
    reply = models.TextField(blank=True, default="", verbose_name="处理回复", help_text="管理员回复")
    resolved_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="解决时间",
        help_text="标记为已解决的时间",
    )

    class Meta:
        db_table = table_prefix + "feedback"
        verbose_name = "问题反馈"
        verbose_name_plural = verbose_name
        ordering = ("-create_datetime",)
