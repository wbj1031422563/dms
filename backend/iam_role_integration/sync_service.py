"""
IAM 角色同步引擎
核心职责：
1. 登录时从 IAM 拉取用户角色
2. 将 IAM 角色映射为本地 RBAC 角色
3. 更新用户的本地角色关联
4. 处理角色变更（新增/移除）日志
5. 支持多种同步模式（IAM权威/合并/本地降级）
"""
import logging
import time
from typing import Dict, List, Tuple, Optional, Set
from django.db import transaction
from django.utils import timezone

from dvadmin.system.models import Users, Role
from iam_role_integration.models import IAMRoleMapping, RoleSyncLog
from iam_role_integration.config import get_role_config
from iam_role_integration.cache import role_cache_manager
from iam_role_integration.exceptions import (
    RoleSyncError,
    RoleMappingError,
    IAMConnectionError,
)

logger = logging.getLogger(__name__)


class RoleSyncEngine:
    """
    角色同步引擎
    将 IAM 角色映射为本地 RBAC 角色，并同步到用户
    """

    def __init__(self):
        self.sync_mode = get_role_config('SYNC_MODE', 'merge')
        self.verbose = get_role_config('VERBOSE_SYNC_LOGGING', True)
        self.db_logging = get_role_config('DB_SYNC_LOGGING', True)

    # ==================== 核心同步入口 ====================

    def sync_user_roles_from_iam(
        self,
        user: Users,
        iam_roles: List[Dict],
        sync_action: str = 'login',
        remote_ip: str = ''
    ) -> Tuple[bool, Dict]:
        """
        将 IAM 角色同步到用户
        完整的同步流程: 缓存检查 → IAM获取 → 映射转换 → 更新本地角色 → 记录日志

        :param user: 本地用户对象
        :param iam_roles: IAM 返回的角色列表，格式:
            [{'roleCode': 'xxx', 'roleName': 'yyy', 'roleType': 'app'}, ...]
        :param sync_action: 同步动作（login / refresh / manual / iam_push）
        :param remote_ip: 客户端 IP（用于日志）
        :return: (success, summary_dict)
        """
        start_time = time.time()
        summary = {
            'user_id': user.id,
            'username': user.username,
            'sync_mode': self.sync_mode,
            'iam_roles_count': len(iam_roles),
            'mapped_roles': [],
            'added_roles': [],
            'removed_roles': [],
            'skipped_roles': [],
            'errors': [],
        }

        try:
            # Step 1: 映射 IAM 角色到本地角色
            mapped_local_roles, skipped = self._map_iam_roles_to_local(iam_roles)
            summary['mapped_roles'] = [
                {'iam_code': m.get('iam_code', m.get('roleCode', '')),
                 'iam_name': m.get('iam_name', m.get('roleName', '')),
                 'local_role_id': r.id, 'local_role_name': r.name}
                for m, r in mapped_local_roles
            ]
            summary['skipped_roles'] = skipped

            if self.verbose:
                logger.info(
                    f"角色映射完成: user={user.username}, "
                    f"IAM角色数={len(iam_roles)}, "
                    f"映射成功={len(mapped_local_roles)}, "
                    f"跳过={len(skipped)}"
                )

            # Step 2: 更新用户角色
            current_local_role_ids = set(user.role.values_list('id', flat=True))
            new_local_roles = [role for _, role in mapped_local_roles]
            new_local_role_ids = set(r.id for r in new_local_roles)

            if self.sync_mode == 'iam_authoritative':
                # IAM 权威模式：以 IAM 角色完全覆盖本地角色
                added_ids = new_local_role_ids - current_local_role_ids
                removed_ids = current_local_role_ids - new_local_role_ids
                unchanged_ids = current_local_role_ids & new_local_role_ids

                # 注意：不移除标记为"保留"的本地角色（如超级管理员角色）
                preserved_role_ids = self._get_preserved_role_ids(user)
                removed_ids = removed_ids - preserved_role_ids

                user.role.set(new_local_role_ids | preserved_role_ids)

            elif self.sync_mode == 'merge':
                # 合并模式：添加 IAM 新角色，不移除已有角色
                added_ids = new_local_role_ids - current_local_role_ids
                removed_ids = set()  # 合并模式不主动移除
                unchanged_ids = current_local_role_ids & new_local_role_ids

                for role in new_local_roles:
                    if role.id in added_ids:
                        user.role.add(role)

            elif self.sync_mode == 'local_fallback':
                # 本地降级模式：IAM 可用时使用 IAM 角色，但保留本地角色
                if iam_roles:
                    added_ids = new_local_role_ids - current_local_role_ids
                    removed_ids = set()
                    unchanged_ids = current_local_role_ids & new_local_role_ids

                    for role in new_local_roles:
                        if role.id in added_ids:
                            user.role.add(role)
                else:
                    # IAM 无角色返回，保留本地角色不动
                    added_ids = set()
                    removed_ids = set()
                    unchanged_ids = current_local_role_ids
                    summary['errors'].append('IAM 未返回角色，使用本地角色')
            else:
                raise RoleSyncError(f"不支持的同步模式: {self.sync_mode}")

            # Step 3: 记录变更详情
            summary['added_roles'] = list(added_ids)
            summary['removed_roles'] = list(removed_ids)

            if added_ids or removed_ids:
                if self.verbose:
                    logger.info(
                        f"用户角色已更新: {user.username}, "
                        f"新增={len(added_ids)}, 移除={len(removed_ids)}, "
                        f"不变={len(unchanged_ids)}, 保留={len(preserved_role_ids) if self.sync_mode == 'iam_authoritative' else 0}"
                    )

            # Step 4: 缓存更新
            role_cache_manager.set_user_roles(user.id, iam_roles)

            # Step 5: 记录同步日志到数据库
            elapsed = time.time() - start_time
            if self.db_logging:
                self._write_sync_log(
                    user=user,
                    sync_action=sync_action,
                    sync_result='success' if not summary['errors'] else 'partial',
                    iam_roles_raw=iam_roles,
                    mapped_roles=summary['mapped_roles'],
                    added_roles=summary['added_roles'],
                    removed_roles=summary['removed_roles'],
                    error_message='; '.join(summary['errors']) if summary['errors'] else None,
                    elapsed=elapsed,
                )

            return True, summary

        except RoleMappingError as e:
            logger.error(f"角色映射失败: user={user.username}, error={str(e)}")
            if self.db_logging:
                self._write_sync_log(
                    user=user, sync_action=sync_action,
                    sync_result='failed', error_message=str(e),
                    elapsed=time.time() - start_time,
                )
            return False, {**summary, 'error': str(e)}

        except Exception as e:
            logger.exception(f"角色同步异常: user={user.username}, error={str(e)}")
            if self.db_logging:
                self._write_sync_log(
                    user=user, sync_action=sync_action,
                    sync_result='failed', error_message=str(e),
                    elapsed=time.time() - start_time,
                )
            return False, {**summary, 'error': str(e)}

    # ==================== 角色映射 ====================

    def _map_iam_roles_to_local(
        self, iam_roles: List[Dict]
    ) -> Tuple[List[Tuple[Dict, Role]], List[Dict]]:
        """
        将 IAM 角色列表映射为本地角色
        :param iam_roles: IAM 角色列表
        :return: ([(iam_role_dict, local_role_obj), ...], [skipped_iam_roles, ...])
        """
        mapped = []
        skipped = []

        for iam_role in iam_roles:
            # 兼容 IAM 返回格式差异：
            #  - dict: {"roleCode": "DEPT_MANAGER", "roleName": "部门经理"}
            #  - str:  "DEPT_MANAGER"（IAM spRoleList 实际为字符串数组，值为账号/角色名）
            if isinstance(iam_role, str):
                iam_code = iam_role
                iam_name = iam_role
                iam_role = {'roleCode': iam_role, 'roleName': iam_role}
            elif isinstance(iam_role, dict):
                iam_code = iam_role.get('roleCode', '') or iam_role.get('roleId', '') or iam_role.get('code', '')
                iam_name = iam_role.get('roleName', '') or iam_role.get('name', '')
            else:
                skipped.append({'reason': f'未知角色格式: {type(iam_role).__name__}'})
                continue

            if not iam_code:
                skipped.append({**iam_role, 'reason': 'roleCode 为空'})
                continue

            try:
                # 查找有效的映射
                mapping = IAMRoleMapping.objects.select_related('local_role').get(
                    iam_role_code=iam_code,
                    is_active=True,
                    auto_sync=True,
                )
                mapped.append((iam_role, mapping.local_role))

            except IAMRoleMapping.DoesNotExist:
                skipped.append({
                    **iam_role,
                    'reason': f"未找到有效映射: {iam_code}"
                })
                if self.verbose:
                    logger.debug(f"IAM 角色 [{iam_code}] 无有效本地映射，跳过")
            except IAMRoleMapping.MultipleObjectsReturned:
                # 多个映射时取优先级最高的
                mapping = IAMRoleMapping.objects.select_related('local_role').filter(
                    iam_role_code=iam_code,
                    is_active=True,
                    auto_sync=True,
                ).order_by('-priority').first()

                if mapping:
                    mapped.append((iam_role, mapping.local_role))
                else:
                    skipped.append({
                        **iam_role,
                        'reason': f"多映射但无有效项: {iam_code}"
                    })

        return mapped, skipped

    def _get_preserved_role_ids(self, user: Users) -> Set[int]:
        """
        获取需要保留的本地角色 ID 集合
        在 IAM 权威模式下，某些特殊角色（如超级管理员）不应被移除
        """
        preserved = set()

        # 超级管理员保留其 admin 角色
        if user.is_superuser:
            try:
                admin_role = Role.objects.get(key='admin')
                preserved.add(admin_role.id)
            except Role.DoesNotExist:
                pass

        return preserved

    # ==================== 默认角色处理 ====================

    def assign_default_role(self, user: Users) -> bool:
        """
        为新用户分配默认角色
        :param user: 用户对象
        :return: 是否成功
        """
        if not get_role_config('AUTO_ASSIGN_DEFAULT_ROLE', True):
            return False

        default_role_name = get_role_config('DEFAULT_ROLE_NAME', '普通用户')

        try:
            default_role = Role.objects.get(name=default_role_name)
            if default_role not in user.role.all():
                user.role.add(default_role)
                logger.info(f"已为用户 {user.username} 分配默认角色: {default_role_name}")
                return True
        except Role.DoesNotExist:
            logger.error(f"默认角色 '{default_role_name}' 不存在，无法分配")
            return False

        return False

    # ==================== 角色刷新 ====================

    def refresh_user_roles(
        self, user: Users, token_id: str, remote_ip: str
    ) -> Tuple[bool, Dict]:
        """
        Token 刷新时重新获取并同步角色
        :param user: 用户对象
        :param token_id: IAM 票据
        :param remote_ip: 客户端 IP
        :return: (success, summary)
        """
        from iam_role_integration.role_service import iam_role_service

        try:
            success, iam_roles = iam_role_service.get_user_roles(token_id, remote_ip)

            if not success:
                # IAM 调用失败，尝试使用缓存
                cached_roles = role_cache_manager.get_user_roles(user.id)
                if cached_roles is not None:
                    logger.warning(
                        f"IAM 角色刷新失败，使用缓存: user={user.username}, "
                        f"缓存角色数={len(cached_roles)}"
                    )
                    return True, {
                        'user_id': user.id,
                        'username': user.username,
                        'source': 'cache',
                        'roles_count': len(cached_roles),
                    }
                else:
                    logger.error(f"IAM 角色刷新失败且无缓存: user={user.username}")
                    return False, {
                        'user_id': user.id,
                        'username': user.username,
                        'error': 'IAM 调用失败且无缓存可用',
                    }

            # 同步角色
            return self.sync_user_roles_from_iam(
                user=user,
                iam_roles=iam_roles,
                sync_action='refresh',
                remote_ip=remote_ip,
            )

        except IAMConnectionError as e:
            logger.error(f"IAM 连接异常: {str(e)}")
            return False, {
                'user_id': user.id,
                'username': user.username,
                'error': str(e),
            }

    # ==================== 批量同步 ====================

    def batch_sync_all_users(
        self, remote_ip: str = ''
    ) -> Dict:
        """
        批量同步所有活跃用户的角色
        适用于管理后台手动触发的全量同步
        :param remote_ip: 客户端 IP
        :return: 同步结果统计
        """
        from iam_role_integration.role_service import iam_role_service

        users = Users.objects.filter(is_active=True)
        stats = {
            'total': users.count(),
            'success': 0,
            'failed': 0,
            'skipped': 0,
            'details': [],
        }

        for user in users:
            try:
                # 注意：批量同步需要有用户的 IAM tokenId
                # 实际场景中可能需要 IAM 提供批量查询接口
                # 这里记录为需要 IAM 支持
                stats['skipped'] += 1
                stats['details'].append({
                    'user_id': user.id,
                    'username': user.username,
                    'status': 'skipped',
                    'reason': '需要 IAM tokenId，批量模式建议使用 IAM 批量查询接口',
                })
            except Exception as e:
                stats['failed'] += 1
                stats['details'].append({
                    'user_id': user.id,
                    'username': user.username,
                    'status': 'failed',
                    'reason': str(e),
                })

        return stats

    # ==================== 日志记录 ====================

    def _write_sync_log(
        self,
        user: Users,
        sync_action: str,
        sync_result: str,
        iam_roles_raw: List[Dict] = None,
        mapped_roles: List[Dict] = None,
        added_roles: List[int] = None,
        removed_roles: List[int] = None,
        error_message: str = None,
        elapsed: float = None,
    ):
        """写入同步日志到数据库"""
        try:
            RoleSyncLog.objects.create(
                user=user,
                sync_action=sync_action,
                sync_result=sync_result,
                iam_roles_raw=iam_roles_raw,
                mapped_roles=mapped_roles,
                added_roles=added_roles,
                removed_roles=removed_roles,
                error_message=error_message,
                iam_response_time=elapsed,
            )
        except Exception as e:
            logger.error(f"写同步日志失败: {str(e)}")


# 创建全局同步引擎实例
role_sync_engine = RoleSyncEngine()
