"""
IAM 角色集成 — 与现有 iam_integration 的桥接层
提供增强版的用户同步函数，在原有基础上增加角色同步能力

使用方法：
    在 iam_integration/auth_views.py 的 IAMLoginView 和 IAMTokenLoginView 中，
    将 sync_or_create_iam_user() 替换为 sync_or_create_iam_user_with_roles()
"""
import logging
from typing import Dict, Tuple, Optional

from dvadmin.system.models import Users, Role
from iam_integration.config import get_iam_config
from iam_role_integration.config import get_role_config
from iam_role_integration.sync_service import role_sync_engine
from iam_role_integration.cache import role_cache_manager

logger = logging.getLogger(__name__)


def sync_or_create_iam_user_with_roles(
    iam_username: str,
    iam_display_name: str = '',
    iam_email: str = '',
    iam_mobile: str = '',
    iam_roles: list = None,
    iam_token_id: str = '',
    remote_ip: str = '',
    form_username: str = '',
) -> Tuple[Users, bool, Dict]:
    """
    同步或创建 IAM 用户，同时同步 IAM 角色（增强版）

    相比原有的 sync_or_create_iam_user()，增加了：
    1. 从 IAM 获取用户角色（如果未传入则主动拉取）
    2. 根据 IAMRoleMapping 映射到本地角色
    3. 更新用户的本地角色关联
    4. 写入角色缓存

    :param iam_username: IAM 返回的 loginName（可能是工号）
    :param iam_display_name: IAM 显示名称
    :param iam_email: 邮箱
    :param iam_mobile: 手机号
    :param iam_roles: IAM 角色列表（如果为 None 且有 tokenId，则主动从 IAM 拉取）
    :param iam_token_id: IAM 认证票据
    :param remote_ip: 客户端 IP
    :param form_username: 用户登录表单输入的用户名（用于兜底匹配 BIM 推送账号）
    :return: (user, created, role_sync_summary)
    """
    # 多字段匹配：IAM 可能返回工号而非用户名
    user = Users.objects.filter(username=iam_username).first()
    if not user and form_username and form_username != iam_username:
        user = Users.objects.filter(username=form_username).first()
    if not user:
        user = Users.objects.filter(first_name=iam_username).first()
    if not user and form_username:
        user = Users.objects.filter(first_name=form_username).first()

    created = False
    if user:
        # 已有用户：更新信息
        if iam_display_name:
            user.name = iam_display_name
        if iam_email:
            user.email = iam_email
        if iam_mobile:
            user.mobile = iam_mobile
        user.save()
    else:
        # 新建用户
        created = True
        user = Users.objects.create(
            username=iam_username,
            name=iam_display_name or iam_username,
            email=iam_email or None,
            mobile=iam_mobile or None,
            is_active=True,
            user_type=0,
        )

    role_summary = {
        'synced': False,
        'iam_roles_count': 0,
        'mapped_roles': [],
        'source': 'none',
    }

    if created:
        # 新用户：先分配默认角色
        role_sync_engine.assign_default_role(user)
        logger.info(f"IAM新用户 {iam_username} 已创建，已分配默认角色")

    else:
        # 已有用户：更新基本信息
        update_fields = []
        if iam_display_name and user.name != iam_display_name:
            user.name = iam_display_name
            update_fields.append('name')
        if iam_email and user.email != iam_email:
            user.email = iam_email
            update_fields.append('email')
        if iam_mobile and user.mobile != iam_mobile:
            user.mobile = iam_mobile
            update_fields.append('mobile')
        if update_fields:
            user.save(update_fields=update_fields)

    # ==================== 角色同步 ====================
    if get_role_config('AUTO_SYNC_ON_LOGIN', True):
        try:
            # 如果调用方没有传入角色列表，尝试从 IAM 拉取
            if iam_roles is None and iam_token_id:
                from iam_role_integration.role_service import iam_role_service
                roles_success, iam_roles = iam_role_service.get_user_roles(
                    iam_token_id, remote_ip
                )
                if not roles_success:
                    # IAM 拉取失败，尝试使用缓存
                    cached = role_cache_manager.get_user_roles(user.id)
                    if cached:
                        iam_roles = cached
                        role_summary['source'] = 'cache'
                        logger.warning(
                            f"IAM 角色拉取失败，使用缓存: user={iam_username}, "
                            f"缓存角色数={len(cached)}"
                        )
                    else:
                        iam_roles = []
                        role_summary['source'] = 'failed'
                        logger.error(
                            f"IAM 角色拉取失败且无缓存: user={iam_username}"
                        )
                else:
                    role_summary['source'] = 'iam'

            if iam_roles:
                # 执行角色同步
                success, summary = role_sync_engine.sync_user_roles_from_iam(
                    user=user,
                    iam_roles=iam_roles,
                    sync_action='login',
                    remote_ip=remote_ip,
                )

                role_summary['synced'] = success
                role_summary['iam_roles_count'] = len(iam_roles)
                role_summary['mapped_roles'] = summary.get('mapped_roles', [])

                if success:
                    logger.info(
                        f"IAM 角色同步成功: user={iam_username}, "
                        f"IAM角色={len(iam_roles)}, "
                        f"映射角色={len(role_summary['mapped_roles'])}"
                    )
                else:
                    logger.error(f"IAM 角色同步失败: user={iam_username}")

            elif not created:
                # 已有用户但 IAM 无角色返回，保留现有角色不动
                # 仅在新用户时分配默认角色
                logger.info(
                    f"IAM 未返回角色，保留现有角色: user={iam_username}"
                )

        except Exception as e:
            logger.exception(f"角色同步异常: user={iam_username}, error={str(e)}")
            role_summary['error'] = str(e)

            # 如果是新用户且角色同步失败，确保至少有默认角色
            if created:
                role_sync_engine.assign_default_role(user)

    return user, created, role_summary


def refresh_roles_on_token_refresh(user: Users, token_id: str, remote_ip: str) -> Dict:
    """
    Token 刷新时的角色同步（供 Token Refresh 流程调用）

    可以在自定义的 TokenRefreshView 中调用，或在现有的
    rest_framework_simplejwt TokenRefreshView 之后调用

    :param user: 用户对象
    :param token_id: IAM 票据
    :param remote_ip: 客户端 IP
    :return: 同步结果摘要
    """
    if not get_role_config('REFRESH_ROLES_ON_TOKEN_REFRESH', True):
        return {'refreshed': False, 'reason': '配置已禁用'}

    try:
        success, summary = role_sync_engine.refresh_user_roles(
            user=user,
            token_id=token_id,
            remote_ip=remote_ip,
        )
        return {
            'refreshed': True,
            'success': success,
            'summary': summary,
        }
    except Exception as e:
        logger.exception(f"Token 刷新角色同步失败: {str(e)}")
        return {
            'refreshed': False,
            'success': False,
            'error': str(e),
        }


def get_user_roles_from_iam_or_cache(
    user: Users, token_id: str = '', remote_ip: str = ''
) -> Tuple[list, str]:
    """
    获取用户角色（优先 IAM，降级缓存）

    :param user: 用户对象
    :param token_id: IAM 票据（如果为空则仅查缓存）
    :param remote_ip: 客户端 IP
    :return: (roles_list, source: 'iam'|'cache'|'none')
    """
    # 尝试 IAM
    if token_id:
        from iam_role_integration.role_service import iam_role_service
        success, iam_roles = iam_role_service.get_user_roles(token_id, remote_ip)
        if success:
            # 更新缓存
            role_cache_manager.set_user_roles(user.id, iam_roles)
            return iam_roles, 'iam'

    # 降级到缓存
    cached = role_cache_manager.get_user_roles(user.id)
    if cached is not None:
        return cached, 'cache'

    return [], 'none'
