from django.db import models

from dvadmin.system.models import Users
from dvadmin.utils.models import table_prefix
from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel


class PageGuideTour(SoftDeleteCoreModel):
    """页面引导流程：可配置步骤、按路由生效、发布即推送。"""

    name = models.CharField(max_length=64, verbose_name="引导名称", help_text="引导名称")
    code = models.CharField(max_length=64, unique=True, verbose_name="唯一标识", help_text="唯一标识，如 home_guide")
    route = models.CharField(
        max_length=256, default="*", verbose_name="生效路由",
        help_text="前端路由 path 前缀（如 /home、/wea-demo）；* 表示全局",
    )
    is_enabled = models.BooleanField(
        default=False, verbose_name="发布推送",
        help_text="开启后推送给目标用户：未完成记录的用户进入对应页面即自动弹出引导",
    )
    sort = models.IntegerField(default=1, verbose_name="排序", help_text="同页面多个引导时数字小的先出")

    class Meta:
        db_table = table_prefix + "page_guide_tour"
        verbose_name = "页面引导流程"
        verbose_name_plural = verbose_name
        ordering = ("sort", "id")


class PageGuideStep(SoftDeleteCoreModel):
    """引导步骤：目标元素 CSS 选择器 + 提示文案。"""

    tour = models.ForeignKey(
        PageGuideTour, related_name="steps", on_delete=models.CASCADE,
        verbose_name="所属引导", help_text="所属引导",
    )
    order = models.IntegerField(default=1, verbose_name="步骤顺序", help_text="步骤顺序")
    route = models.CharField(
        max_length=256, blank=True, default="", verbose_name="步骤路由",
        help_text="该步骤所在的页面路由；留空继承上一步页面，首步使用引导入口页",
    )
    target = models.CharField(
        max_length=256, verbose_name="目标元素选择器",
        help_text="CSS 选择器，如 #wea-header、.menu-btn",
    )
    follow_target = models.BooleanField(default=False, verbose_name="点击目标后跟随站内跳转")
    title = models.CharField(max_length=64, blank=True, default="", verbose_name="步骤标题", help_text="步骤标题")
    description = models.TextField(blank=True, default="", verbose_name="步骤说明", help_text="步骤说明")
    anchor_text = models.CharField(
        max_length=128, blank=True, default="", verbose_name="文本锚点",
        help_text="点选时自动记录的元素文字，选择器失效时按文字重新定位",
    )
    anchor_src = models.CharField(
        max_length=512, blank=True, default="", verbose_name="图片锚点",
        help_text="点选时自动记录的图片文件名，选择器失效时按图片重新定位",
    )

    class Meta:
        db_table = table_prefix + "page_guide_step"
        verbose_name = "引导步骤"
        verbose_name_plural = verbose_name
        ordering = ("order", "id")


class PageGuideUserRecord(SoftDeleteCoreModel):
    """用户播放记录：区分完成/关闭/跳过，按配置版本去重；删除记录可重新推送。"""

    tour = models.ForeignKey(
        PageGuideTour, on_delete=models.CASCADE, verbose_name="引导", help_text="引导",
    )
    user = models.ForeignKey(
        Users, related_name="page_guide_records", on_delete=models.CASCADE,
        verbose_name="用户", help_text="用户",
    )
    done_at = models.DateTimeField(auto_now_add=True, verbose_name="完成时间", help_text="完成时间")
    outcome = models.CharField(max_length=16, default="completed", choices=[("completed", "完整完成"), ("dismissed", "主动关闭"), ("skipped", "跳过步骤")], verbose_name="播放结果")
    revision = models.CharField(max_length=64, blank=True, default="", verbose_name="引导版本")

    class Meta:
        db_table = table_prefix + "page_guide_user_record"
        verbose_name = "引导完成记录"
        verbose_name_plural = verbose_name
        unique_together = [("tour", "user")]
