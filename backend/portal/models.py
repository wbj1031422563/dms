"""门户引擎模型（阶段 1 · 2026-11-04 动工）。

设计依据：
- 五件套与克制边界：docs/研发门户B侧规划/00-总体规划 §四（只做首页一个 Page 起步）
- 两档布局并存：同文档 §4.3（slot+sort 与 x/y/w/h 两套字段同时容纳，页面级 layout_mode）
- chrome 外壳字段：docs/研发门户B侧规划/02-借鉴增量 附录 A（对标 C hpdata 的 chrome 全集映射）
- 可见范围：复用 sso_apps 的 scope_type（1 角色 / 2 部门 / 3 全员）+ 部门祖先链思路，不另建权限体系
- 扩展占位：WidgetInstance.status=2 占位——新功能先占坑、点亮后启用（用户 2026-11-04 拍板，
  对标 C 门户管理后台的"统一管理已有卡片 + 扩展占位"）
"""

from django.db import models
from django.conf import settings

from dvadmin.utils.models import CoreModel, table_prefix
from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel


class PortalPage(SoftDeleteCoreModel):
    """门户页面（阶段 1 只启用"首页"一条记录，克制边界见 00 规划 §七）。"""

    LAYOUT_MODE_CHOICES = (
        ("slot", "槽位模式（轻量档：分栏 + 栏内排序）"),
        ("grid", "栅格模式（完整档：自由拖拽缩放，泛微式 dashboard）"),
    )

    name = models.CharField(max_length=64, verbose_name="页面名称")
    code = models.CharField(
        max_length=64, unique=True, verbose_name="页面标识",
        help_text="程序按此取页面，如 home；阶段 1 只建 home",
    )
    layout_mode = models.CharField(
        max_length=8, choices=LAYOUT_MODE_CHOICES, default="slot",
        verbose_name="布局模式", help_text="两档并存，编辑态可切换；切换不清空另一套布局字段",
    )
    layout_config = models.JSONField(
        default=dict, blank=True, verbose_name="布局配置",
        help_text='slot 模式栏位定义，如 {"slots":[{"flag":"left","size":"25%"},{"flag":"center","size":"50%"},{"flag":"right","size":"25%"}]}；对标 C 的 layoutFlags(areaflag+areasize)',
    )
    bgcolor = models.CharField(
        max_length=32, default="#f3f5f9", blank=True, verbose_name="页面底色",
        help_text="默认取 tokens 的 --dms-page-bg；对标 C hpdata 的 bgcolor",
    )
    styleid = models.CharField(
        max_length=64, default="", blank=True, verbose_name="皮肤标识",
        help_text="预留，对标 C 的 styleid；B 现阶段只有默认皮肤",
    )
    is_remember_tab = models.BooleanField(
        default=False, verbose_name="记住页签",
        help_text="预留，对标 C hpinfo.isremembertab（多页签阶段才用）",
    )
    status = models.IntegerField(
        choices=((0, "停用"), (1, "启用")), default=1, verbose_name="状态",
    )
    sort = models.IntegerField(default=1, verbose_name="排序", help_text="数字越小越靠前")
    scope_type = models.IntegerField(choices=((1, "按角色"), (2, "按部门"), (3, "全员")), default=3, verbose_name="专题可见范围")
    target_dept = models.ManyToManyField("system.Dept", blank=True, related_name="portal_topic_departments", verbose_name="专题可见部门")
    target_role = models.ManyToManyField("system.Role", blank=True, related_name="portal_topic_roles", verbose_name="专题可见角色")
    navigation_config = models.JSONField(default=dict, blank=True, verbose_name="门户菜单配置")
    rollout_config = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="首页灰度与回退配置",
        help_text="独立于草稿发布的首页运行策略：引擎开关、环境/部门白名单、失败回退和阈值",
    )

    class Meta:
        db_table = table_prefix + "portal_page"
        verbose_name = "门户页面"
        verbose_name_plural = verbose_name
        ordering = ("sort", "id")

    def __str__(self):
        return f"{self.name}({self.code})"


class PortalPageLayoutRevision(CoreModel):
    """管理员模板排版快照，仅记录页面结构和实例位置，支持可审计回滚。"""

    page = models.ForeignKey(
        to="portal.PortalPage",
        on_delete=models.CASCADE,
        related_name="layout_revisions",
        verbose_name="门户页面",
    )
    page_version = models.CharField(max_length=64, verbose_name="快照版本")
    layout_mode = models.CharField(max_length=8, default="slot", verbose_name="布局模式")
    layout_config = models.JSONField(default=dict, blank=True, verbose_name="布局配置")
    items = models.JSONField(
        default=list,
        blank=True,
        verbose_name="实例布局快照",
        help_text="仅保存实例 ID 与 slot/sort/x/y/w/h，回滚不覆盖组件配置和可见范围",
    )
    note = models.CharField(max_length=255, default="", blank=True, verbose_name="快照说明")

    class Meta:
        db_table = table_prefix + "portal_page_layout_revision"
        verbose_name = "门户布局快照"
        verbose_name_plural = verbose_name
        ordering = ("-create_datetime", "-id")

    def __str__(self):
        return f"{self.page.code}/{self.id}"


class PortalPageRelease(CoreModel):
    """门户正式发布版本，保存可回滚的页面与组件完整快照。"""

    page = models.ForeignKey(
        to="portal.PortalPage",
        on_delete=models.CASCADE,
        related_name="releases",
        verbose_name="正式页面",
    )
    version = models.PositiveIntegerField(verbose_name="发布版本")
    note = models.CharField(max_length=255, default="", blank=True, verbose_name="发布说明")
    snapshot = models.JSONField(default=dict, blank=True, verbose_name="发布快照")
    published_at = models.DateTimeField(auto_now_add=True, verbose_name="发布时间")

    class Meta:
        db_table = table_prefix + "portal_page_release"
        verbose_name = "门户发布版本"
        verbose_name_plural = verbose_name
        ordering = ("-version", "-id")
        constraints = [
            models.UniqueConstraint(fields=("page", "version"), name="portal_page_release_version_uniq"),
        ]

    def __str__(self):
        return f"{self.page.code}/v{self.version}"


class PortalAuditLog(CoreModel):
    """门户管理操作审计，不保存组件密钥或完整配置，仅记录可追溯摘要。"""

    ACTION_CHOICES = (
        ("draft_create", "创建草稿"),
        ("topic_create", "创建专题"),
        ("topic_settings", "调整专题设置"),
        ("navigation_update", "更新门户菜单"),
        ("promotion_publish", "发布门户投放"),
        ("promotion_disable", "停用门户投放"),
        ("page_publish", "发布门户"),
        ("page_publish_rollback", "回滚发布版本"),
        ("home_rollout_update", "修改首页灰度回退策略"),
        ("layout_save", "保存排版"),
        ("layout_rollback", "回滚排版"),
        ("instance_create", "新增卡片"),
        ("instance_update", "修改卡片"),
        ("instance_delete", "删除卡片"),
        ("widget_type_update", "修改组件类型"),
    )

    page = models.ForeignKey(
        to="portal.PortalPage",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_constraint=False,
        related_name="audit_logs",
        verbose_name="关联页面",
    )
    action = models.CharField(max_length=32, choices=ACTION_CHOICES, verbose_name="操作类型")
    target_type = models.CharField(max_length=32, verbose_name="目标类型")
    target_id = models.CharField(max_length=64, default="", blank=True, verbose_name="目标标识")
    summary = models.CharField(max_length=255, default="", blank=True, verbose_name="操作摘要")
    before_data = models.JSONField(default=dict, blank=True, verbose_name="变更前摘要")
    after_data = models.JSONField(default=dict, blank=True, verbose_name="变更后摘要")

    class Meta:
        db_table = table_prefix + "portal_audit_log"
        verbose_name = "门户操作审计"
        verbose_name_plural = verbose_name
        ordering = ("-create_datetime", "-id")
        indexes = [
            models.Index(fields=["action", "create_datetime"]),
            models.Index(fields=["target_type", "target_id"]),
        ]

    def __str__(self):
        return f"{self.action}/{self.target_type}/{self.target_id}"


class PortalPromotion(CoreModel):
    """门户弹窗或飘窗的草稿与当前发布版本。"""
    draft = models.JSONField(default=dict)
    published = models.JSONField(default=dict)
    published_version = models.PositiveIntegerField(default=0)
    enabled = models.BooleanField(default=False, db_index=True)

    class Meta:
        db_table = table_prefix + "portal_promotion"
        ordering = ("-id",)


class PortalPromotionImage(models.Model):
    promotion = models.ForeignKey(PortalPromotion, on_delete=models.CASCADE, related_name="images")
    name = models.CharField(max_length=128)
    content_type = models.CharField(max_length=32)
    content = models.BinaryField(default=b"", blank=True)
    gallery_image = models.ForeignKey(
        "gallery.GalleryImage",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_constraint=False,
        related_name="portal_promotion_assets",
        verbose_name="共享图库图片",
    )

    class Meta:
        db_table = table_prefix + "portal_promotion_image"


class PortalPromotionReceipt(models.Model):
    promotion = models.ForeignKey(PortalPromotion, on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    version = models.PositiveIntegerField()
    period = models.CharField(max_length=10)
    displayed_at = models.DateTimeField(auto_now_add=True)
    dismissed_at = models.DateTimeField(null=True)

    class Meta:
        db_table = table_prefix + "portal_promotion_receipt"
        constraints = [models.UniqueConstraint(
            fields=["promotion", "user", "version", "period"], name="portal_promotion_user_period",
        )]


class PortalWidgetType(SoftDeleteCoreModel):
    """组件类型注册表（门户管理中心的"元素库"）。

    每种类型登记：标识/名称/配置 schema/默认 chrome/默认尺寸。
    前端 WidgetRegistry 按 code 映射到异步组件；本表是管理端的上架/下架依据。
    首批 9 种见 docs/研发门户B侧规划/01-阶段0盘点 §二（评审已通过 2026-11-04）。
    """

    CATEGORY_CHOICES = (
        ("info", "信息展示"),
        ("nav", "导航入口"),
        ("data", "数据看板"),
        ("media", "媒体轮播"),
        ("embed", "外部嵌入"),
        ("tool", "工具下载"),
    )

    code = models.CharField(
        max_length=64, unique=True, verbose_name="类型标识",
        help_text="如 article-list / sso-app-grid；前端 WidgetRegistry 按此映射组件",
    )
    name = models.CharField(max_length=64, verbose_name="类型名称")
    category = models.CharField(
        max_length=16, choices=CATEGORY_CHOICES, default="info", verbose_name="分类",
    )
    description = models.CharField(max_length=255, default="", blank=True, verbose_name="说明")
    config_schema = models.JSONField(
        default=dict, blank=True, verbose_name="配置项 schema",
        help_text="声明实例 config 可配字段（如 article-list 的 dataSource/count/compact），管理中心据此渲染配置表单",
    )
    default_chrome = models.JSONField(
        default=dict, blank=True, verbose_name="默认外壳配置",
        help_text="实例 chrome 的默认值（toolbar 五钮/圆角/字号等，字段见 02 附录 A）",
    )
    default_slot = models.CharField(
        max_length=32, default="", blank=True, verbose_name="默认槽位",
        help_text="slot 模式下新实例的默认落位，如 left/center/right",
    )
    default_w = models.IntegerField(default=4, verbose_name="默认栅格宽", help_text="grid 模式，12 栅格制")
    default_h = models.IntegerField(default=4, verbose_name="默认栅格高", help_text="grid 模式")
    is_builtin = models.BooleanField(
        default=False, verbose_name="内置类型",
        help_text="内置类型不可删除，只能下架（防误删引擎依赖的基础组件）",
    )
    allow_user_add = models.BooleanField(
        default=False, verbose_name="允许用户自助添加",
        help_text="组件市场机制（用户 2026-11-04 拍板，手机桌面式）：True 时用户可在个人编辑态从组件市场添加此类型到自己的首页（PortalUserWidget）",
    )
    status = models.IntegerField(
        choices=((0, "下架"), (1, "上架")), default=1, verbose_name="状态",
        help_text="下架后该类型不可再新增实例，存量实例保留",
    )
    sort = models.IntegerField(default=1, verbose_name="排序")

    class Meta:
        db_table = table_prefix + "portal_widget_type"
        verbose_name = "门户组件类型"
        verbose_name_plural = verbose_name
        ordering = ("sort", "id")

    def __str__(self):
        return f"{self.name}({self.code})"


class PortalWidgetInstance(SoftDeleteCoreModel):
    """组件实例：放在页面槽位/栅格里的一个组件 = 类型 + 配置 + 外壳 + 数据 + 可见范围 + 布局。

    布局两档字段同时容纳（00 规划 §4.3 拍板）：
    - slot 模式：slot + sort
    - grid 模式：x / y / w / h
    页面切换 layout_mode 时不清空另一套字段，可来回切换。
    """

    SCOPE_TYPE_CHOICES = (
        (1, "按角色"),
        (2, "按部门"),
        (3, "全员"),
    )
    STATUS_CHOICES = (
        (0, "下架"),
        (1, "启用"),
        (2, "占位"),
    )

    page = models.ForeignKey(
        to="portal.PortalPage", on_delete=models.CASCADE,
        related_name="widget_instances", verbose_name="所属页面",
    )
    widget_type = models.ForeignKey(
        to="portal.PortalWidgetType", on_delete=models.PROTECT,
        related_name="instances", verbose_name="组件类型",
        help_text="PROTECT：有实例的类型不允许删除，只能下架",
    )
    bound_contract = models.JSONField(default=dict, blank=True, verbose_name="绑定组件契约", help_text="服务端冻结的 Schema、默认外壳与运行版本；空对象为历史未绑定")
    title = models.CharField(max_length=64, verbose_name="实例标题", help_text="卡片标题栏显示名")
    chrome = models.JSONField(
        default=dict, blank=True, verbose_name="外壳配置",
        help_text="实例级外观：toolbar(more/refresh/close/setting/lock)/圆角/字号/皮肤等，字段映射见 02 附录 A；空则取类型 default_chrome",
    )
    config = models.JSONField(
        default=dict, blank=True, verbose_name="实例配置",
        help_text="按类型 config_schema 填写，如 article-list 的 {dataSource:'notice',count:8}",
    )
    data_adapter = models.CharField(
        max_length=128, default="", blank=True, verbose_name="数据适配器",
        help_text="数据源标识，如 api:notice/home-list；空表示组件自带数据源（如 profile-card 取当前用户）",
    )
    # ---- 可见范围（与 sso_apps 同一套，不另建权限体系）----
    scope_type = models.IntegerField(
        choices=SCOPE_TYPE_CHOICES, default=3,
        verbose_name="可见范围",
        help_text="1 按角色 / 2 按部门 / 3 全员。部门按上级链匹配，选中上级则下级可见",
    )
    target_dept = models.ManyToManyField(
        to="system.Dept", blank=True, db_constraint=False,
        related_name="portal_widget_target_depts",
        verbose_name="可见部门", help_text="scope_type=2 时生效",
        db_table=table_prefix + "portal_widget_instance_target_dept",
    )
    target_role = models.ManyToManyField(
        to="system.Role", blank=True, db_constraint=False,
        related_name="portal_widget_target_roles",
        verbose_name="可见角色", help_text="scope_type=1 时生效",
        db_table=table_prefix + "portal_widget_instance_target_role",
    )
    # ---- 布局：轻量档（slot+sort）----
    slot = models.CharField(
        max_length=32, default="", blank=True, verbose_name="槽位",
        help_text="slot 模式生效，如 left/center/right，对应 page.layout_config.slots[].flag",
    )
    sort = models.IntegerField(default=1, verbose_name="槽内排序", help_text="数字越小越靠前")
    # ---- 布局：完整档（x/y/w/h，12 栅格制）----
    x = models.IntegerField(null=True, blank=True, verbose_name="栅格 X")
    y = models.IntegerField(null=True, blank=True, verbose_name="栅格 Y")
    w = models.IntegerField(null=True, blank=True, verbose_name="栅格宽", help_text="1~12")
    h = models.IntegerField(null=True, blank=True, verbose_name="栅格高")
    # ---- 状态 ----
    status = models.IntegerField(
        choices=STATUS_CHOICES, default=1, verbose_name="状态",
        help_text="2 占位 = 扩展预留位（首页显示占位卡，点亮后改启用）；0 下架不渲染",
    )
    source_instance = models.ForeignKey(
        to="self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="draft_copies",
        verbose_name="草稿来源实例",
        help_text="草稿页面实例映射到正式实例；发布时保持正式实例 ID，避免个人布局引用失效",
    )

    class Meta:
        db_table = table_prefix + "portal_widget_instance"
        verbose_name = "门户组件实例"
        verbose_name_plural = verbose_name
        ordering = ("page", "slot", "sort", "id")
        indexes = [
            models.Index(fields=["page", "status"]),
            models.Index(fields=["widget_type", "status"]),
        ]

    def __str__(self):
        return f"{self.page.code}/{self.title}"


class PortalUserLayout(CoreModel):
    """个人布局覆盖层（手机桌面式自定义，用户 2026-11-04 拍板，模型随阶段 1 落、UI 阶段 2.5）。

    每个用户对每个模板实例最多一条覆盖记录，语义：
    - hidden=True：个人"移除"了这张卡（不删模板数据，仅对自己隐藏；恢复默认=删除本记录）；
    - slot/sort/x/y/w/h 非空：个人拖拽后的位置覆盖；空 = 跟随模板位置。

    渲染合并规则（首页接口）：
    模板实例(status=1 且过可见范围) → 应用个人覆盖(隐藏/换位置) → 叠加 PortalUserWidget(个人添加)
    → 管理员在模板新增的卡片对所有人自动出现；占位实例(status=2)渲染为"敬请期待"占位卡。
    """

    user = models.ForeignKey(
        to="system.Users", on_delete=models.CASCADE,
        related_name="portal_layout_overrides", verbose_name="用户",
    )
    instance = models.ForeignKey(
        to="portal.PortalWidgetInstance", on_delete=models.CASCADE,
        related_name="user_overrides", verbose_name="模板实例",
    )
    hidden = models.BooleanField(default=False, verbose_name="个人隐藏")
    # ---- 位置覆盖（空 = 跟随模板；两档字段与实例模型同义）----
    slot = models.CharField(max_length=32, default="", blank=True, verbose_name="覆盖槽位")
    sort = models.IntegerField(null=True, blank=True, verbose_name="覆盖槽内排序")
    x = models.IntegerField(null=True, blank=True, verbose_name="覆盖栅格 X")
    y = models.IntegerField(null=True, blank=True, verbose_name="覆盖栅格 Y")
    w = models.IntegerField(null=True, blank=True, verbose_name="覆盖栅格宽")
    h = models.IntegerField(null=True, blank=True, verbose_name="覆盖栅格高")

    class Meta:
        db_table = table_prefix + "portal_user_layout"
        verbose_name = "个人布局覆盖"
        verbose_name_plural = verbose_name
        constraints = [
            models.UniqueConstraint(fields=["user", "instance"], name="uniq_portal_user_layout"),
        ]

    def __str__(self):
        return f"u{self.user_id}/{self.instance_id}({'hidden' if self.hidden else 'pos'})"


class PortalUserWidget(SoftDeleteCoreModel):
    """个人自助添加的组件实例（组件市场机制，UI 阶段 2.5）。

    仅允许 widget_type.allow_user_add=True 的类型；同一类型可加多份
    （如 article-list 配不同 dataSource），数量上限由接口层控制（默认每类型 3 份）。
    """

    user = models.ForeignKey(
        to="system.Users", on_delete=models.CASCADE,
        related_name="portal_user_widgets", verbose_name="用户",
    )
    widget_type = models.ForeignKey(
        to="portal.PortalWidgetType", on_delete=models.PROTECT,
        related_name="user_widgets", verbose_name="组件类型",
    )
    bound_contract = models.JSONField(default=dict, blank=True, verbose_name="绑定组件契约", help_text="服务端冻结的个人组件契约；后续配置保存仍按此版本校验")
    title = models.CharField(max_length=64, verbose_name="实例标题", help_text="用户可自定义")
    config = models.JSONField(
        default=dict, blank=True, verbose_name="实例配置",
        help_text="按类型 config_schema 填写；用户可配项由 schema 的子集标记决定",
    )
    chrome = models.JSONField(default=dict, blank=True, verbose_name="外壳配置")
    # ---- 位置（两档字段与实例模型同义）----
    slot = models.CharField(max_length=32, default="", blank=True, verbose_name="槽位")
    sort = models.IntegerField(default=99, verbose_name="槽内排序")
    x = models.IntegerField(null=True, blank=True, verbose_name="栅格 X")
    y = models.IntegerField(null=True, blank=True, verbose_name="栅格 Y")
    w = models.IntegerField(null=True, blank=True, verbose_name="栅格宽")
    h = models.IntegerField(null=True, blank=True, verbose_name="栅格高")

    class Meta:
        db_table = table_prefix + "portal_user_widget"
        verbose_name = "个人自助组件"
        verbose_name_plural = verbose_name
        ordering = ("user", "slot", "sort", "id")
        indexes = [models.Index(fields=["user"])]

    def __str__(self):
        return f"u{self.user_id}/{self.title}"
