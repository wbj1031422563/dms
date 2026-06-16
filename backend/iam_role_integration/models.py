"""
IAM 角色集成数据模型
- IAMRoleMapping:     IAM 角色 → 本地 Role 的映射表
- IAMDeptMapping:     IAM 部门 → 本地 Dept 的映射表
- RoleSyncLog:        角色同步日志
"""
from django.db import models
from dvadmin.utils.models import CoreModel, table_prefix


class IAMRoleMapping(CoreModel):
    """
    IAM 角色到本地角色的映射表
    维护 IAM 侧角色标识与本地 RBAC 角色的对应关系
    """
    # IAM 侧角色标识
    iam_role_code = models.CharField(
        max_length=128, unique=True,
        verbose_name="IAM角色编码",
        help_text="IAM 统一身份认证系统中的角色标识符"
    )
    iam_role_name = models.CharField(
        max_length=128,
        verbose_name="IAM角色名称",
        help_text="IAM 系统中的角色显示名称"
    )
    iam_role_type = models.CharField(
        max_length=64, null=True, blank=True,
        verbose_name="IAM角色类型",
        help_text="IAM 系统中的角色分类（如：组织角色、应用角色）"
    )

    # 本地侧角色
    local_role = models.ForeignKey(
        to="system.Role",
        on_delete=models.CASCADE,
        db_constraint=False,
        related_name="iam_role_mappings",
        verbose_name="本地角色",
        help_text="映射到的本地 RBAC 角色"
    )

    # 同步控制
    auto_sync = models.BooleanField(
        default=True,
        verbose_name="自动同步",
        help_text="登录时是否自动将此 IAM 角色同步给用户"
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name="是否启用",
        help_text="停用后该映射不生效，但不删除历史数据"
    )
    priority = models.IntegerField(
        default=0,
        verbose_name="优先级",
        help_text="同步优先级，数值越大优先级越高"
    )

    # 备注
    remark = models.CharField(
        max_length=500, null=True, blank=True,
        verbose_name="备注",
        help_text="映射说明"
    )

    class Meta:
        app_label = 'iam_role_integration'
        db_table = table_prefix + "iam_role_mapping"
        verbose_name = "IAM角色映射表"
        verbose_name_plural = verbose_name
        ordering = ("-priority", "-create_datetime")

    def __str__(self):
        return f"IAM[{self.iam_role_name}] → 本地[{self.local_role.name}]"


class IAMDeptMapping(CoreModel):
    """
    IAM 组织/部门到本地 Dept 的映射表
    用于将 IAM 的组织架构同步到本地部门树
    """
    # IAM 侧部门标识
    iam_dept_code = models.CharField(
        max_length=128, unique=True,
        verbose_name="IAM部门编码",
        help_text="IAM 系统中的部门唯一标识"
    )
    iam_dept_name = models.CharField(
        max_length=128,
        verbose_name="IAM部门名称",
        help_text="IAM 系统中的部门显示名称"
    )
    iam_dept_path = models.CharField(
        max_length=500, null=True, blank=True,
        verbose_name="IAM部门路径",
        help_text="IAM 系统中的部门完整路径（如：/集团/分公司/部门）"
    )
    iam_parent_dept_code = models.CharField(
        max_length=128, null=True, blank=True,
        verbose_name="IAM父部门编码",
        help_text="IAM 系统中上级部门的编码"
    )

    # 本地侧部门
    local_dept = models.ForeignKey(
        to="system.Dept",
        on_delete=models.CASCADE,
        db_constraint=False,
        related_name="iam_dept_mappings",
        verbose_name="本地部门",
        help_text="映射到的本地部门"
    )

    # 同步控制
    auto_sync = models.BooleanField(
        default=False,
        verbose_name="自动同步",
        help_text="登录时是否自动将用户的 IAM 部门同步到本地"
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name="是否启用",
        help_text="停用后该映射不生效"
    )

    class Meta:
        app_label = 'iam_role_integration'
        db_table = table_prefix + "iam_dept_mapping"
        verbose_name = "IAM部门映射表"
        verbose_name_plural = verbose_name
        ordering = ("-create_datetime",)

    def __str__(self):
        return f"IAM部门[{self.iam_dept_name}] → 本地部门[{self.local_dept.name}]"


class RoleSyncLog(CoreModel):
    """
    角色同步日志
    记录每次从 IAM 同步用户角色时的操作详情
    """
    SYNC_ACTION_CHOICES = (
        ("login", "登录同步"),
        ("refresh", "Token刷新同步"),
        ("manual", "手动触发同步"),
        ("iam_push", "IAM主动推送"),
    )

    SYNC_RESULT_CHOICES = (
        ("success", "成功"),
        ("partial", "部分成功"),
        ("failed", "失败"),
        ("skipped", "已跳过"),
    )

    # 关联用户
    user = models.ForeignKey(
        to="system.Users",
        on_delete=models.CASCADE,
        db_constraint=False,
        related_name="iam_role_sync_logs",
        verbose_name="同步用户",
        help_text="被同步的用户"
    )

    # 同步信息
    sync_action = models.CharField(
        max_length=32, choices=SYNC_ACTION_CHOICES,
        verbose_name="同步动作",
        help_text="触发同步的操作类型"
    )
    sync_result = models.CharField(
        max_length=32, choices=SYNC_RESULT_CHOICES,
        verbose_name="同步结果",
        help_text="同步执行结果"
    )

    # IAM 返回的角色列表（JSON 格式）
    iam_roles_raw = models.JSONField(
        null=True, blank=True,
        verbose_name="IAM原始角色数据",
        help_text="IAM 接口返回的原始角色信息"
    )

    # 本地映射后的角色
    mapped_roles = models.JSONField(
        null=True, blank=True,
        verbose_name="映射后的角色",
        help_text="经过映射表转换后的本地角色信息"
    )

    # 变更详情
    added_roles = models.JSONField(
        null=True, blank=True,
        verbose_name="新增的角色",
        help_text="本次同步新增的本地角色"
    )
    removed_roles = models.JSONField(
        null=True, blank=True,
        verbose_name="移除的角色",
        help_text="本次同步移除的本地角色"
    )

    # 错误信息
    error_message = models.TextField(
        null=True, blank=True,
        verbose_name="错误信息",
        help_text="同步失败时的错误详情"
    )
    iam_response_time = models.FloatField(
        null=True, blank=True,
        verbose_name="IAM响应时间(秒)",
        help_text="IAM 接口调用的耗时"
    )

    class Meta:
        app_label = 'iam_role_integration'
        db_table = table_prefix + "iam_role_sync_log"
        verbose_name = "IAM角色同步日志"
        verbose_name_plural = verbose_name
        ordering = ("-create_datetime",)

    def __str__(self):
        return f"[{self.get_sync_action_display()}] {self.user.username} — {self.get_sync_result_display()}"
