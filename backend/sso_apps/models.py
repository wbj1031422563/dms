from django.db import models
from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel
from dvadmin.utils.models import table_prefix


class SsoAppLink(SoftDeleteCoreModel):
    """单点登录快捷入口（首页展示）"""
    name = models.CharField(max_length=64, verbose_name="系统名称", help_text="系统名称")
    url = models.CharField(max_length=512, verbose_name="跳转地址", help_text="跳转地址")
    icon = models.CharField(
        max_length=32, blank=True, default="Link",
        verbose_name="图标", help_text="Element Plus 图标名，如 Setting, Platform, Monitor 等"
    )
    icon_image = models.CharField(
        max_length=512, blank=True, default="",
        verbose_name="自定义图标", help_text="上传的图片路径（优先于 icon 字段）"
    )
    color = models.CharField(
        max_length=8, blank=True, default="#409EFF",
        verbose_name="主题色", help_text="如 #409EFF"
    )
    sort = models.IntegerField(default=1, verbose_name="排序", help_text="数字越小越靠前")
    is_enabled = models.BooleanField(default=True, verbose_name="是否启用", help_text="关闭后首页不展示")

    class Meta:
        db_table = table_prefix + "sso_app_link"
        verbose_name = "单点登录快捷入口"
        verbose_name_plural = verbose_name
        ordering = ("sort", "id")
