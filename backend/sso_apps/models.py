import uuid

from django.conf import settings
from django.db import models
from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel
from dvadmin.utils.models import CoreModel, table_prefix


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
    DEPLOYMENT_TOPOLOGY_CHOICES = (
        ("same_host", "同服务器/同主机"),
        ("reachable_network", "跨服务器可联通"),
        ("external_network", "跨网络或外部系统"),
        ("unknown", "待确认"),
    )
    USER_MASTER_SOURCE_CHOICES = (
        ("dms", "DMS 门户"),
        ("provider", "IAM/OA 认证中心"),
        ("target", "子系统本地"),
    )
    API_STATUS_CHOICES = (
        ("unknown", "未检查"),
        ("available", "可访问"),
        ("unauthorized", "需要授权"),
        ("unavailable", "不可用"),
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
    api_base_url = models.CharField(
        max_length=512,
        blank=True,
        default="",
        verbose_name="业务 API 地址",
        help_text="服务端适配器或 Agent 访问目标系统的 API 根地址，不等于浏览器跳转地址",
    )
    logout_url = models.CharField(
        max_length=512,
        blank=True,
        default="",
        verbose_name="退出地址",
        help_text="目标系统支持统一退出时填写；不填写时保留目标系统本地退出能力",
    )
    deployment_topology = models.CharField(
        max_length=24,
        choices=DEPLOYMENT_TOPOLOGY_CHOICES,
        default="unknown",
        verbose_name="部署拓扑",
        help_text="用于判断网络、反向代理和服务间 API 接入边界",
    )
    version = models.CharField(
        max_length=64,
        blank=True,
        default="",
        verbose_name="系统版本",
        help_text="目标系统当前版本，便于接口兼容和变更追踪",
    )
    user_master_source = models.CharField(
        max_length=16,
        choices=USER_MASTER_SOURCE_CHOICES,
        default="dms",
        verbose_name="用户主数据来源",
        help_text="推荐使用 DMS 门户；子系统仍可保留本地用户映射和业务角色",
    )
    integration_contract_version = models.CharField(
        max_length=32,
        default="sso-onboarding-v1",
        verbose_name="接入契约版本",
        help_text="用于子系统接口和配置模板的兼容性追踪",
    )
    api_status = models.CharField(
        max_length=16,
        choices=API_STATUS_CHOICES,
        default="unknown",
        verbose_name="API 状态",
        help_text="由管理端显式检查登记的 API 地址，不代表业务权限已经授权",
    )
    last_api_checked_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="最近 API 检查时间",
    )
    last_api_message = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name="最近 API 检查摘要",
        help_text="只保存 HTTP 状态或低敏网络摘要，不保存响应正文",
    )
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
        help_text="建设中不可点；仅链接直接打开地址；可免密且接入方式为 IAM 或内部票据时走中转页。OA 免密未对用户开放前，oa 仍按普通链接打开",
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


class SsoAppCapability(SoftDeleteCoreModel):
    """子系统 API 能力登记。

    能力登记只描述“允许未来调用什么”，不在本模型中保存凭证，也不代表
    Agent/MCP 已经可以直接执行。真正进入运行时目录必须同时满足：已审核、
    已启用、所属系统启用，并且调用方通过后续的权限和确认策略。
    """

    METHOD_CHOICES = (
        ("GET", "GET"),
        ("POST", "POST"),
        ("PUT", "PUT"),
        ("PATCH", "PATCH"),
        ("DELETE", "DELETE"),
    )
    OPERATION_CHOICES = (
        ("read", "查询/读取"),
        ("action", "业务动作"),
    )
    RISK_LEVEL_CHOICES = (
        ("low", "低风险"),
        ("confirm", "需确认"),
        ("admin", "管理员"),
    )
    REVIEW_STATUS_CHOICES = (
        ("draft", "草稿"),
        ("pending", "待审核"),
        ("approved", "已审核"),
        ("rejected", "已驳回"),
    )
    ACCESS_SCOPE_CHOICES = (
        ("inherit_app", "继承系统入口范围"),
        ("all", "系统可见用户"),
        ("role", "指定角色"),
        ("dept", "指定部门"),
    )

    app = models.ForeignKey(
        to=SsoAppLink,
        related_name="capabilities",
        on_delete=models.CASCADE,
        db_constraint=False,
        verbose_name="所属系统",
    )
    access_scope = models.CharField(
        max_length=16,
        choices=ACCESS_SCOPE_CHOICES,
        default="inherit_app",
        db_index=True,
        verbose_name="调用范围",
        help_text="继承系统入口范围或进一步限制到角色/部门；不扩大系统入口可见范围",
    )
    target_dept = models.ManyToManyField(
        to="system.Dept",
        blank=True,
        db_constraint=False,
        related_name="sso_capability_target_depts",
        verbose_name="可调用部门",
        db_table=table_prefix + "sso_app_capability_target_dept",
    )
    target_role = models.ManyToManyField(
        to="system.Role",
        blank=True,
        db_constraint=False,
        related_name="sso_capability_target_roles",
        verbose_name="可调用角色",
        db_table=table_prefix + "sso_app_capability_target_role",
    )
    code = models.CharField(
        max_length=128,
        unique=True,
        db_index=True,
        verbose_name="能力编码",
        help_text="稳定的 Agent/MCP 能力标识，例如 material.inventory.search",
    )
    name = models.CharField(max_length=128, verbose_name="能力名称")
    description = models.CharField(max_length=512, blank=True, default="", verbose_name="能力说明")
    method = models.CharField(max_length=8, choices=METHOD_CHOICES, default="GET", verbose_name="HTTP 方法")
    path = models.CharField(
        max_length=255,
        verbose_name="相对路径",
        help_text="只允许相对 API 路径，例如 /api/materials/inventory；不保存完整 URL",
    )
    operation = models.CharField(
        max_length=16,
        choices=OPERATION_CHOICES,
        default="read",
        verbose_name="操作类型",
    )
    risk_level = models.CharField(
        max_length=16,
        choices=RISK_LEVEL_CHOICES,
        default="low",
        verbose_name="风险等级",
    )
    requires_confirmation = models.BooleanField(default=False, verbose_name="是否需要用户确认")
    permission_code = models.CharField(
        max_length=128,
        blank=True,
        default="",
        verbose_name="业务权限编码",
        help_text="交给后续权限适配器校验的业务权限，不等于 DMS 菜单权限",
    )
    timeout_seconds = models.PositiveSmallIntegerField(default=10, verbose_name="超时秒数")
    idempotency_required = models.BooleanField(default=False, verbose_name="是否要求幂等键")
    audit_required = models.BooleanField(default=True, verbose_name="是否记录审计")
    input_schema = models.JSONField(default=dict, blank=True, verbose_name="输入字段定义")
    output_schema = models.JSONField(default=dict, blank=True, verbose_name="输出字段定义")
    version = models.CharField(max_length=32, blank=True, default="v1", verbose_name="能力版本")
    review_status = models.CharField(
        max_length=16,
        choices=REVIEW_STATUS_CHOICES,
        default="draft",
        db_index=True,
        verbose_name="审核状态",
    )
    review_note = models.CharField(max_length=512, blank=True, default="", verbose_name="审核备注")
    reviewed_by = models.CharField(max_length=64, blank=True, default="", verbose_name="审核人")
    reviewed_at = models.DateTimeField(null=True, blank=True, verbose_name="审核时间")
    sort = models.IntegerField(default=1, verbose_name="排序")
    is_enabled = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name="是否启用",
        help_text="只有已审核且启用的能力才会进入 Agent/MCP 运行时目录",
    )

    class Meta:
        db_table = table_prefix + "sso_app_capability"
        verbose_name = "子系统 API 能力"
        verbose_name_plural = verbose_name
        ordering = ("sort", "id")


class SsoAppCapabilityInvocation(CoreModel):
    """Durable, redacted lifecycle record for a subsystem API invocation."""

    STATUS_CHOICES = (
        ("running", "执行中"),
        ("completed", "已完成"),
        ("failed", "已失败"),
        ("timeout", "已超时"),
    )
    SOURCE_CHOICES = (
        ("agent_runtime", "Agent Runtime"),
        ("admin_probe", "管理员验证"),
        ("process_action", "流程动作"),
    )

    invocation_id = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        db_index=True,
        verbose_name="调用标识",
    )
    capability = models.ForeignKey(
        SsoAppCapability,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_constraint=False,
        related_name="invocations",
        verbose_name="API 能力",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_constraint=False,
        related_name="sso_capability_invocations",
        verbose_name="调用人",
    )
    source = models.CharField(max_length=32, choices=SOURCE_CHOICES, default="agent_runtime", db_index=True, verbose_name="调用来源")
    run_id = models.CharField(max_length=64, blank=True, default="", db_index=True, verbose_name="Agent 运行标识")
    request_id = models.CharField(max_length=96, blank=True, default="", db_index=True, verbose_name="请求标识")
    trace_id = models.CharField(max_length=96, blank=True, default="", db_index=True, verbose_name="链路追踪标识")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="running", db_index=True, verbose_name="状态")
    arguments = models.JSONField(default=dict, blank=True, verbose_name="脱敏输入摘要")
    result = models.JSONField(default=dict, blank=True, verbose_name="脱敏结果摘要")
    error_code = models.CharField(max_length=64, blank=True, default="", verbose_name="错误编码")
    error_message = models.CharField(max_length=512, blank=True, default="", verbose_name="错误说明")
    started_at = models.DateTimeField(null=True, blank=True, db_index=True, verbose_name="开始时间")
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name="完成时间")
    duration_ms = models.PositiveIntegerField(null=True, blank=True, verbose_name="耗时毫秒")

    class Meta:
        db_table = table_prefix + "sso_app_capability_invocation"
        verbose_name = "子系统 API 调用审计"
        verbose_name_plural = verbose_name
        ordering = ("-create_datetime", "-id")


class SsoVerificationRecord(CoreModel):
    """SSO 接入验证历史，不保存 ticket、token 或明文 secret。"""

    LEVEL_CHOICES = (
        ("l0", "L0 配置检查"),
        ("l1", "L1 协议检查"),
        ("l2", "L2 真实用户验收"),
        ("l3", "L3 运行治理"),
    )
    RESULT_CHOICES = (
        ("pending", "待处理"),
        ("passed", "通过"),
        ("failed", "失败"),
    )
    ENVIRONMENT_CHOICES = (
        ("test", "测试环境"),
        ("production", "生产环境"),
    )
    PROTOCOL_CHOICES = (
        ("link", "普通链接"),
        ("iam", "竹云 IAM"),
        ("oa", "泛微 OA"),
        ("internal", "内部票据"),
        ("oidc", "OIDC"),
    )

    app = models.ForeignKey(
        to=SsoAppLink,
        related_name="verification_records",
        on_delete=models.CASCADE,
        db_constraint=False,
        verbose_name="应用",
    )
    level = models.CharField(
        max_length=8,
        choices=LEVEL_CHOICES,
        default="l0",
        db_index=True,
        verbose_name="验证级别",
    )
    result = models.CharField(
        max_length=16,
        choices=RESULT_CHOICES,
        default="pending",
        db_index=True,
        verbose_name="验证结果",
    )
    environment = models.CharField(
        max_length=16,
        choices=ENVIRONMENT_CHOICES,
        default="test",
        db_index=True,
        verbose_name="环境",
    )
    protocol = models.CharField(
        max_length=16,
        choices=PROTOCOL_CHOICES,
        default="link",
        verbose_name="认证协议",
    )
    summary = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name="结果摘要",
    )
    error_code = models.CharField(
        max_length=64,
        blank=True,
        default="",
        verbose_name="错误码",
    )
    evidence_url = models.CharField(
        max_length=512,
        blank=True,
        default="",
        verbose_name="验证证据地址",
        help_text="只登记受控的证据地址，不填写 ticket、token 或 secret",
    )
    executed_by = models.CharField(
        max_length=64,
        blank=True,
        default="",
        verbose_name="验证人",
    )
    executed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="验证时间",
    )
    correlation_id = models.CharField(
        max_length=64,
        blank=True,
        default="",
        verbose_name="关联 ID",
    )
    checks = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="检查项",
        help_text="只保存低敏检查项和布尔结果",
    )

    class Meta:
        db_table = table_prefix + "sso_verification_record"
        verbose_name = "SSO 接入验证记录"
        verbose_name_plural = verbose_name
        ordering = ("-executed_at", "-id")
