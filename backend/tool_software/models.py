# -*- coding: utf-8 -*-
from django.db import models

from dvadmin.utils.models import table_prefix
from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel, SoftDeleteManager


class ToolSoftware(SoftDeleteCoreModel):
    """可分发工具软件元数据；ZIP 包一对多存储于 ToolSoftwareFile / MinIO。"""

    STATUS_OFF = 0
    STATUS_ON = 1
    STATUS_CHOICES = (
        (STATUS_OFF, "下架"),
        (STATUS_ON, "上架"),
    )

    name = models.CharField(max_length=128, verbose_name="工具名称", help_text="工具名称")
    code = models.CharField(
        max_length=64,
        unique=True,
        verbose_name="业务编码",
        help_text="业务编码，必填，唯一",
    )
    version = models.CharField(max_length=32, verbose_name="版本号", help_text="版本号，如 1.0.0")
    status = models.SmallIntegerField(
        default=STATUS_ON,
        choices=STATUS_CHOICES,
        verbose_name="状态",
        help_text="上架/下架",
    )
    sort = models.IntegerField(default=0, verbose_name="排序", help_text="列表排序，默认 0")
    memo = models.TextField(blank=True, null=True, verbose_name="说明", help_text="工具说明")

    class Meta:
        app_label = "tool_software"
        db_table = "tool_software"
        verbose_name = "工具软件"
        verbose_name_plural = verbose_name
        ordering = ("sort", "-id")


class ToolSoftwareFile(models.Model):
    """
    工具软件附件（ZIP），一条 ToolSoftware 可对应多个文件。
    与主表为逻辑外键：db_constraint=False；子表 is_deleted 逻辑删除，默认管理器不返回已删行。
    主表软删时由 ViewSet 将附件标为已删并清理 MinIO。
    """

    is_deleted = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name="是否删除",
        help_text="是否删除",
    )

    tool = models.ForeignKey(
        ToolSoftware,
        on_delete=models.CASCADE,
        related_name="files",
        db_constraint=False,
        verbose_name="所属工具",
        help_text="所属工具软件（逻辑关联，无数据库外键约束）",
    )
    file_url = models.CharField(max_length=1024, verbose_name="MinIO 访问地址", help_text="ZIP 在 MinIO 上的访问 URL")
    file_name = models.CharField(
        max_length=255,
        blank=True,
        verbose_name="原始文件名",
        help_text="上传时的原始文件名",
    )
    file_size = models.BigIntegerField(
        null=True,
        blank=True,
        verbose_name="文件大小",
        help_text="字节数",
    )
    file_md5 = models.CharField(
        max_length=32,
        blank=True,
        verbose_name="文件 MD5",
        help_text="完整性校验",
    )
    sort = models.IntegerField(default=0, verbose_name="排序", help_text="同工具下展示顺序")

    objects = SoftDeleteManager()
    all_objects = models.Manager()

    class Meta:
        app_label = "tool_software"
        db_table = "tool_software_file"
        verbose_name = "工具软件附件"
        verbose_name_plural = verbose_name
        ordering = ("sort", "id")

    def delete(self, using=None, keep_parents=False):
        self.is_deleted = True
        self.save(using=using)

    def hard_delete(self, using=None, keep_parents=False):
        super().delete(using=using, keep_parents=keep_parents)
