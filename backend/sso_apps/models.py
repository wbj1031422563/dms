from django.db import models
from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel
from dvadmin.utils.models import table_prefix


class SsoAppLink(SoftDeleteCoreModel):
    """单点登录快捷入口（首页展示）。

    分组和可见范围沿用门户已有机制，不另建权限体系：
    - 场景分组：员工按要办的事找系统
    - 可见范围：与通知/党委相同的 scope_type，全员、按部门、按角色
    - 进入系统之后的菜单和数据权限仍由目标系统自己决定
    """

    SCENE_GROUP_CHOICES = (
        ("project", "项目"),
        ("test", "试验"),
        ("data", "数据"),
        ("quality", "质量"),
        ("knowledge", "知识"),
        ("office", "办公"),
        ("other", "未分类"),
    )
    ACCESS_MODE_CHOICES = (
        ("iam", "竹云免密"),
        ("oa", "经 OA"),
        ("internal", "内部票据"),
        ("link", "普通链接"),
    )
    VERIFICATION_STATUS_CHOICES = (
        ("unverified", "未验证"),
        ("testing", "联调中"),
        ("verified", "已验证"),
        ("expired", "已失效"),
    )
    HEALTH_STATUS_CHOICES = (
        ("unknown", "未检查"),
        ("healthy", "正常"),
        ("unhealthy", "异常"),
    )
    RELEASE_STATE_CHOICES = (
        ("building", "建设中"),
        ("link", "仅链接"),
        ("sso", "可免密"),
    )
    SCOPE_TYPE_CHOICES = (
        (1, "按角色"),
        (2, "按部门"),
        (3, "全员"),
    )

    name = models.CharField(max_length=64, verbose_name="系统名称", help_text="系统名称")
    system_code = models.CharField(
        max_length=64,
        blank=True,
        default="",
        db_index=True,
        verbose_name="系统标识",
        help_text="系统接入登记用的稳定标识，不使用名称或 URL 作为主键",
    )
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
    iam_target_system_id = models.CharField(
        max_length=128, blank=True, default="",
        verbose_name="认证目标标识",
        help_text="竹云接入填写 appId；内部票据填写 internal:<目标系统标识>。是否免密仍由接入方式、发布状态和验证状态共同决定",
    )
    scene_group = models.CharField(
        max_length=32, choices=SCENE_GROUP_CHOICES, default="other",
        verbose_name="场景分组", help_text="首页按此分组展示",
    )
    access_mode = models.CharField(
        max_length=16, choices=ACCESS_MODE_CHOICES, default="link",
        verbose_name="接入方式", help_text="iam 竹云免密 / oa 经 OA / internal 内部票据 / link 普通链接",
    )
    release_state = models.CharField(
        max_length=16, choices=RELEASE_STATE_CHOICES, default="link",
        verbose_name="发布状态",
        help_text="建设中不可点；仅链接直接打开地址；可免密且接入方式为竹云时走中转页。OA 免密未对用户开放前，oa 仍按普通链接打开",
    )
    owner_name = models.CharField(
        max_length=64, blank=True, default="",
        verbose_name="负责人", help_text="出问题找谁",
    )
    owner_department = models.CharField(
        max_length=128, blank=True, default="",
        verbose_name="责任部门", help_text="系统维护或业务责任部门",
    )
    vendor_name = models.CharField(
        max_length=128, blank=True, default="",
        verbose_name="厂商/维护方", help_text="外部厂商或内部维护团队",
    )
    oa_app_id = models.CharField(
        max_length=128, blank=True, default="",
        verbose_name="OA 应用标识", help_text="泛微 OA 应用编号，不保存 OA 密钥",
    )
    getticket_url = models.CharField(
        max_length=512, blank=True, default="",
        verbose_name="Ticket 地址", help_text="OA 异构系统接收或验证 Ticket 的地址",
    )
    health_check_url = models.CharField(
        max_length=512, blank=True, default="",
        verbose_name="健康检查地址", help_text="预留；只登记地址，不在请求中信任任意用户输入",
    )
    health_status = models.CharField(
        max_length=16, choices=HEALTH_STATUS_CHOICES, default="unknown",
        verbose_name="健康状态", help_text="由管理端显式触发健康检查后更新",
    )
    last_health_checked_at = models.DateTimeField(
        null=True, blank=True, verbose_name="最近检查时间",
    )
    last_health_message = models.CharField(
        max_length=255, blank=True, default="", verbose_name="最近检查结果",
        help_text="只保存状态摘要，不保存目标系统响应正文",
    )
    verification_status = models.CharField(
        max_length=16,
        choices=VERIFICATION_STATUS_CHOICES,
        default="unverified",
        verbose_name="验证状态",
        help_text="未验证 / 联调中 / 已验证 / 已失效；可免密发布前应完成真实链路验证",
    )
    last_verified_at = models.DateTimeField(
        null=True, blank=True, verbose_name="最近验证时间",
    )
    last_verified_by = models.CharField(
        max_length=64, blank=True, default="",
        verbose_name="最近验证人",
    )
    scope_type = models.IntegerField(
        choices=SCOPE_TYPE_CHOICES, default=3,
        verbose_name="可见范围",
        help_text="1 按角色 / 2 按部门 / 3 全员。部门按用户所在科室或部门的上级链匹配，选中上级则下级可见",
    )
    target_dept = models.ManyToManyField(
        to="system.Dept",
        blank=True,
        db_constraint=False,
        related_name="sso_app_target_depts",
        verbose_name="可见部门",
        help_text="scope_type=2 时生效。选中某部门后，该部门及其下级人员可见",
        db_table=table_prefix + "sso_app_link_target_dept",
    )
    target_role = models.ManyToManyField(
        to="system.Role",
        blank=True,
        db_constraint=False,
        related_name="sso_app_target_roles",
        verbose_name="可见角色",
        help_text="scope_type=1 时生效",
        db_table=table_prefix + "sso_app_link_target_role",
    )
    sort = models.IntegerField(default=1, verbose_name="排序", help_text="数字越小越靠前")
    is_enabled = models.BooleanField(default=True, verbose_name="是否启用", help_text="关闭后首页不展示")

    class Meta:
        db_table = table_prefix + "sso_app_link"
        verbose_name = "单点登录快捷入口"
        verbose_name_plural = verbose_name
        ordering = ("sort", "id")
