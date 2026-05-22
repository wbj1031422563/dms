from __future__ import annotations

from typing import Optional, Tuple

from django.core.exceptions import ValidationError
from django.db import models, transaction

from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel


class ProductBasic(SoftDeleteCoreModel):
    """
    产品基础数据：平台划分（树结构）

    path 形如：/1/2/3，用于快速查询子树
    """

    STATUS_ENABLED = 0
    STATUS_DISABLED = 1
    STATUS_CHOICES: Tuple[Tuple[int, str], ...] = (
        (STATUS_ENABLED, "启用"),
        (STATUS_DISABLED, "禁用"),
    )

    node_code = models.CharField(max_length=64, verbose_name="节点编码")
    node_name = models.CharField(max_length=128, verbose_name="节点名称")
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="children",
        db_constraint=False,
        verbose_name="父节点",
    )
    sort_order = models.IntegerField(default=0, verbose_name="排序")
    status = models.SmallIntegerField(default=STATUS_ENABLED, choices=STATUS_CHOICES, verbose_name="状态")
    node_level = models.IntegerField(default=1, verbose_name="层级")
    # MySQL(InnoDB)+utf8mb4 下索引最大 3072 bytes；1024*4 会超限
    path = models.CharField(max_length=255, default="", blank=True, db_index=True, verbose_name="路径")

    class Meta:
        db_table = "input_product_basic"
        verbose_name = "平台划分"
        verbose_name_plural = verbose_name
        ordering = ("sort_order", "id")

    def __str__(self) -> str:
        return f"{self.node_name}({self.node_code})"

    @staticmethod
    def _join_path(parent_path: str, node_id: int) -> str:
        if not parent_path:
            return f"/{node_id}"
        return f"{parent_path.rstrip('/')}/{node_id}"

    def _compute_level_and_path(self, parent: Optional["ProductBasic"]) -> Tuple[int, str]:
        level = (parent.node_level + 1) if parent else 1
        # path 依赖自身 id；这里假设 caller 已保证 self.id 已存在
        return level, self._join_path(parent.path if parent else "", int(self.id))

    def clean(self) -> None:
        super().clean()
        if self.parent_id is None:
            return
        if self.pk and self.parent_id == self.pk:
            raise ValidationError({"parent": "父节点不能是自己"})
        if self.pk and self.path and self.parent and self.parent.path:
            # 父节点不能是自己的子孙
            if self.parent.path.startswith(self.path.rstrip("/") + "/") or self.parent.path == self.path:
                raise ValidationError({"parent": "父节点不能选择自己的子节点"})

    @transaction.atomic
    def save(self, *args, **kwargs):
        is_create = self.pk is None
        old_parent_id = None
        old_path = ""
        old_level = 1
        old_status = self.STATUS_ENABLED
        if not is_create:
            old = ProductBasic.objects.filter(pk=self.pk).only("parent_id", "path", "node_level", "status").first()
            if old:
                old_parent_id = old.parent_id
                old_path = old.path or ""
                old_level = old.node_level or 1
                old_status = old.status

        super().save(*args, **kwargs)

        # 生成/修正当前节点的 level/path
        new_level, new_path = self._compute_level_and_path(self.parent)
        need_update_self = (self.node_level != new_level) or (self.path != new_path) or (self.path == "")
        moved = (not is_create) and (old_parent_id != self.parent_id)

        if need_update_self:
            ProductBasic.objects.filter(pk=self.pk).update(node_level=new_level, path=new_path)
            self.node_level = new_level
            self.path = new_path

        # 如果发生移动或 level/path 变化，需要同步更新子树
        if (moved or (not is_create and (old_path != new_path or old_level != new_level))) and old_path:
            self._update_descendants_path_and_level(old_path=old_path, new_path=new_path, level_delta=new_level - old_level)

        # 父节点禁用时，当前节点强制禁用
        if self.parent_id and self.parent and self.parent.status == self.STATUS_DISABLED and self.status != self.STATUS_DISABLED:
            ProductBasic.objects.filter(pk=self.pk).update(status=self.STATUS_DISABLED)
            self.status = self.STATUS_DISABLED

        # 当前节点禁用时，级联禁用整棵子树
        if self.status == self.STATUS_DISABLED and (is_create or old_status != self.STATUS_DISABLED or moved):
            self._disable_descendants()

    def _update_descendants_path_and_level(self, *, old_path: str, new_path: str, level_delta: int) -> None:
        old_prefix = old_path.rstrip("/") + "/"
        new_prefix = new_path.rstrip("/") + "/"
        qs = ProductBasic.objects.filter(path__startswith=old_prefix).exclude(pk=self.pk).only("id", "path", "node_level")
        updates = []
        for item in qs:
            item.path = new_prefix + item.path[len(old_prefix):]
            item.node_level = int(item.node_level) + int(level_delta)
            updates.append(item)
        if updates:
            ProductBasic.objects.bulk_update(updates, ["path", "node_level"])

    def _disable_descendants(self) -> None:
        if not self.path:
            return
        prefix = self.path.rstrip("/") + "/"
        ProductBasic.objects.filter(path__startswith=prefix).exclude(pk=self.pk).exclude(
            status=self.STATUS_DISABLED
        ).update(status=self.STATUS_DISABLED)
