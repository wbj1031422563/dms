"""
IAM 角色集成 Django 信号处理器
处理角色映射变更时的缓存清理、用户角色变更时的日志等
"""
import logging
from django.db.models.signals import post_save, post_delete, m2m_changed
from django.dispatch import receiver

from iam_role_integration.models import IAMRoleMapping, IAMDeptMapping
from iam_role_integration.cache import role_cache_manager
from dvadmin.system.models import Users

logger = logging.getLogger(__name__)


# ==================== 角色映射变更 → 清理缓存 ====================


@receiver(post_save, sender=IAMRoleMapping)
def on_role_mapping_changed(sender, instance, created, **kwargs):
    """
    角色映射保存时，清理相关缓存
    确保映射变更后立即生效
    """
    # 清理该 IAM 角色编码的映射缓存
    role_cache_manager._local_cache.delete(f"iam:role:mapping:{instance.iam_role_code}")

    if not created:
        logger.info(
            f"角色映射已更新: IAM[{instance.iam_role_code}] → "
            f"本地[{instance.local_role.name}], 已清理缓存"
        )

    # 如果映射被停用，记录警告
    if not instance.is_active:
        logger.warning(
            f"角色映射已停用: IAM[{instance.iam_role_code}] → "
            f"本地[{instance.local_role.name}], 相关用户将失去此角色"
        )


@receiver(post_delete, sender=IAMRoleMapping)
def on_role_mapping_deleted(sender, instance, **kwargs):
    """
    角色映射删除时，清理相关缓存
    """
    role_cache_manager._local_cache.delete(f"iam:role:mapping:{instance.iam_role_code}")
    logger.warning(
        f"角色映射已删除: IAM[{instance.iam_role_code}] → "
        f"本地[{instance.local_role.name}], 请检查受影响的用户"
    )


# ==================== 用户角色变更 → 清理角色缓存 ====================


@receiver(m2m_changed, sender=Users.role.through)
def on_user_roles_changed(sender, instance, action, pk_set, **kwargs):
    """
    用户的本地角色发生变更时，清理 IAM 缓存
    确保下次 IAM 查询时获取最新状态
    """
    if action in ('post_add', 'post_remove', 'post_clear'):
        if isinstance(instance, Users):
            role_cache_manager.delete_user_roles(instance.id)
            logger.debug(
                f"用户角色已变更 (action={action}), "
                f"已清理缓存: user_id={instance.id}"
            )


# ==================== 部门映射变更 ====================


@receiver(post_save, sender=IAMDeptMapping)
def on_dept_mapping_changed(sender, instance, created, **kwargs):
    """部门映射保存时的处理"""
    if not instance.is_active:
        logger.warning(
            f"部门映射已停用: IAM[{instance.iam_dept_code}] → "
            f"本地[{instance.local_dept.name}]"
        )
