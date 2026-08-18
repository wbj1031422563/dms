from django.db import models



from dvadmin.utils.models import table_prefix

from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel





class DailyTipCategory(SoftDeleteCoreModel):

    """日常贴士分类（可配置）。"""



    name = models.CharField(max_length=64, verbose_name="显示名", help_text="如后勤服务、出行")

    code = models.CharField(

        max_length=32,

        unique=True,

        verbose_name="编码",

        help_text="稳定编码，如 logistics_meal",

    )

    color = models.CharField(

        max_length=16,

        blank=True,

        default="",

        verbose_name="标签色",

        help_text="如 #409EFF",

    )

    icon = models.CharField(

        max_length=32,

        blank=True,

        default="",

        verbose_name="图标",

        help_text="前端图标 key",

    )

    sort = models.IntegerField(default=0, verbose_name="排序", help_text="筛选器顺序")

    is_active = models.BooleanField(

        default=True,

        verbose_name="是否启用",

        help_text="停用后不可新发，历史帖仍显示原分类",

    )



    class Meta:

        db_table = table_prefix + "daily_tip_category"

        verbose_name = "日常贴士分类"

        verbose_name_plural = verbose_name

        ordering = ("sort", "id")



    def __str__(self):

        return self.name





class DailyTip(SoftDeleteCoreModel):

    """日常贴士主表。"""



    IMPORTANCE_CHOICES = (

        ("normal", "一般"),

        ("important", "重要"),

    )

    STATUS_CHOICES = (

        ("draft", "草稿"),

        ("published", "已发布"),

        ("offline", "已下架"),

    )



    SCOPE_CHOICES = (

        (0, "指定用户"),

        (1, "按角色"),

        (2, "按部门"),

        (3, "全员"),

        (4, "指定用户+部门"),

    )



    title = models.CharField(max_length=120, verbose_name="标题", help_text="标题")

    category = models.ForeignKey(

        DailyTipCategory,

        on_delete=models.PROTECT,

        db_constraint=False,

        related_name="tips",

        verbose_name="分类",

        help_text="贴士分类",

    )

    summary = models.CharField(

        max_length=255,

        blank=True,

        default="",

        verbose_name="摘要",

        help_text="列表/首页展示",

    )

    content = models.TextField(

        blank=True,

        default="",

        verbose_name="正文",

        help_text="富文本 HTML",

    )

    highlights = models.JSONField(

        null=True,

        blank=True,

        verbose_name="要点块",

        help_text="可选 JSON：grid 键值对或 table 表格",

    )

    importance = models.CharField(

        max_length=16,

        choices=IMPORTANCE_CHOICES,

        default="normal",

        verbose_name="重要程度",

        help_text="normal/important",

    )

    status = models.CharField(

        max_length=16,

        choices=STATUS_CHOICES,

        default="draft",

        verbose_name="状态",

        help_text="draft/published/offline",

    )

    weight = models.IntegerField(default=0, verbose_name="排序权重", help_text="越大越靠前")

    is_pinned = models.BooleanField(default=False, verbose_name="是否置顶", help_text="置顶优先")

    show_on_home = models.BooleanField(

        default=True,

        verbose_name="首页展示",

        help_text="是否参与首页展示",

    )

    publish_start = models.DateField(

        null=True,

        blank=True,

        verbose_name="生效开始日期",

        help_text="按自然日；为空表示立即生效",

    )

    publish_end = models.DateField(

        null=True,

        blank=True,

        verbose_name="生效结束日期",

        help_text="按自然日，含结束日当天；为空表示长期有效",

    )

    scope_type = models.IntegerField(

        choices=SCOPE_CHOICES,

        default=3,

        verbose_name="接收范围",

        help_text="0 指定用户 / 1 按角色 / 2 按部门 / 3 全员 / 4 指定用户+部门",

    )

    target_user = models.ManyToManyField(

        to="system.Users",

        blank=True,

        db_constraint=False,

        db_table="dvadmin_daily_tip_target_user",

        related_name="targeted_daily_tips",

        verbose_name="目标用户",

        help_text="指定用户接收",

    )

    target_dept = models.ManyToManyField(

        to="system.Dept",

        blank=True,

        db_constraint=False,

        db_table="dvadmin_daily_tip_target_dept",

        related_name="targeted_daily_tips",

        verbose_name="目标部门",

        help_text="部门下所有用户接收",

    )

    pushed_user = models.ManyToManyField(

        to="system.Users",

        blank=True,

        db_constraint=False,

        db_table="dvadmin_daily_tip_pushed_user",

        related_name="pushed_daily_tips",

        verbose_name="已推送用户",

        help_text="记录已推送用户，用于补推去重",

    )

    class Meta:

        db_table = table_prefix + "daily_tip"

        verbose_name = "日常贴士"

        verbose_name_plural = verbose_name

        ordering = ("-is_pinned", "-weight", "-publish_start", "-id")

        indexes = [

            models.Index(fields=["status", "show_on_home"]),

            models.Index(fields=["category", "status"]),

            models.Index(fields=["publish_start", "publish_end"]),

        ]





class DutySchedule(SoftDeleteCoreModel):
    """领导值班排班数据。

    每条记录 = 某人在某日的值班安排。
    支持多人同日值班（每人一条记录）。
    通过 category 关联到日常贴士分类体系（建议创建分类 code=duty_schedule）。
    """

    DUTY_TYPE_CHOICES = (
        ("leader", "领导值班"),
        ("holiday", "节假日值班"),
        ("night", "夜班值班"),
        ("other", "其他"),
    )

    TIME_SLOT_CHOICES = (
        ("all_day", "全天"),
        ("morning", "上午"),
        ("afternoon", "下午"),
        ("night", "夜间"),
    )

    duty_date = models.DateField(
        verbose_name="值班日期",
        help_text="值班日期（自然日）",
        db_index=True,
    )
    leader_name = models.CharField(
        max_length=64,
        verbose_name="值班人员",
        help_text="值班领导姓名",
    )
    leader_title = models.CharField(
        max_length=128,
        blank=True,
        default="",
        verbose_name="职务",
        help_text="职务/部门",
    )
    leader_phone = models.CharField(
        max_length=32,
        blank=True,
        default="",
        verbose_name="联系电话",
        help_text="联系电话",
    )
    duty_type = models.CharField(
        max_length=16,
        choices=DUTY_TYPE_CHOICES,
        default="leader",
        verbose_name="值班类型",
        help_text="领导值班 / 节假日值班 / 夜班值班 / 其他",
    )
    time_slot = models.CharField(
        max_length=16,
        choices=TIME_SLOT_CHOICES,
        default="all_day",
        verbose_name="时段",
        help_text="全天 / 上午 / 下午 / 夜间",
    )
    remark = models.TextField(
        blank=True,
        default="",
        verbose_name="备注",
        help_text="值班备注/注意事项",
    )
    user = models.ForeignKey(
        "system.Users",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_constraint=False,
        related_name="duty_schedules",
        verbose_name="关联用户",
        help_text="关联系统用户，用于首页推送个人信息",
    )
    push_status = models.CharField(
        max_length=16,
        choices=(("pending", "待推送"), ("pushed", "已推送"), ("failed", "推送失败")),
        default="pending",
        verbose_name="推送状态",
        help_text="值班提醒推送状态",
    )
    pushed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="推送时间",
        help_text="最近一次推送时间",
    )
    sort = models.IntegerField(
        default=1,
        verbose_name="排序",
        help_text="同日多人时按排序展示",
    )

    class Meta:
        db_table = table_prefix + "daily_tip_duty_schedule"
        verbose_name = "领导值班排班"
        verbose_name_plural = verbose_name
        ordering = ("duty_date", "sort", "id")
        indexes = [
            models.Index(fields=["duty_date"]),
            models.Index(fields=["duty_date", "duty_type"]),
        ]
        unique_together = (("duty_date", "leader_name", "time_slot"),)

    def __str__(self):
        return f"{self.duty_date} {self.leader_name} ({self.get_duty_type_display()})"


class DailyTipAttachment(SoftDeleteCoreModel):

    """日常贴士附件。"""



    tip = models.ForeignKey(

        DailyTip,

        on_delete=models.CASCADE,

        db_constraint=False,

        related_name="attachments",

        verbose_name="所属贴士",

        help_text="所属贴士",

    )

    file_name = models.CharField(

        max_length=255, verbose_name="文件名", help_text="原始文件名"

    )

    file_url = models.CharField(

        max_length=1024,

        verbose_name="文件地址",

        help_text="MinIO 对象键或本地相对路径",

    )

    file_size = models.BigIntegerField(

        null=True, blank=True, verbose_name="文件大小", help_text="字节数"

    )

    mime_type = models.CharField(

        max_length=128,

        blank=True,

        default="",

        verbose_name="MIME 类型",

        help_text="用于前端选择预览引擎",

    )

    sort = models.IntegerField(default=0, verbose_name="排序", help_text="排序")



    class Meta:

        db_table = table_prefix + "daily_tip_attachment"

        verbose_name = "日常贴士附件"

        verbose_name_plural = verbose_name

        ordering = ("sort", "id")


