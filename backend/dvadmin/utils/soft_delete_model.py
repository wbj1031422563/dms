from django.db import models

from dvadmin.utils.models import CoreModel


class SoftDeleteManager(models.Manager):
    """默认过滤已软删除记录的 Manager"""

    def get_queryset(self):
        return super().get_queryset().filter(is_deleted=False)


class SoftDeleteCoreModel(CoreModel):
    """
    支持软删除的核心模型基类，继承自 CoreModel。
    新业务模块的模型应继承此类，而非直接继承 CoreModel。
    """

    is_deleted = models.BooleanField(
        default=False, db_index=True, verbose_name="是否删除", help_text="是否删除"
    )

    objects = SoftDeleteManager()
    all_objects = models.Manager()

    class Meta:
        abstract = True

    def delete(self, using=None, *args, **kwargs):
        """重写删除方法，默认执行软删除"""
        self.is_deleted = True
        self.save(using=using)

    def hard_delete(self, using=None, *args, **kwargs):
        """需要物理删除时调用此方法"""
        super().delete(using=using, *args, **kwargs)
