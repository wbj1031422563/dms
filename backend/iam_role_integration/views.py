"""
IAM 角色集成视图
提供角色映射管理、手动同步、当前角色切换等 API
"""
import logging
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from rest_framework.permissions import BasePermission
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from dvadmin.system.models import Users, Role
from dvadmin.utils.viewset import CustomModelViewSet
from dvadmin.utils.json_response import SuccessResponse, ErrorResponse
from iam_role_integration.models import IAMRoleMapping, IAMDeptMapping, RoleSyncLog
from iam_role_integration.role_service import iam_role_service
from iam_role_integration.sync_service import role_sync_engine
from iam_role_integration.cache import role_cache_manager
from iam_role_integration.config import get_role_config
from iam_integration.auth_views import get_client_ip
from iam_role_integration.serializers import (
    IAMDeptMappingSerializer,
    IAMRoleMappingSerializer,
    RoleSyncLogSerializer,
)

logger = logging.getLogger(__name__)


class IAMMappingAdminPermission(BasePermission):
    """角色/部门映射属于管理配置，只允许 Django 管理员或超级管理员。"""

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and (user.is_superuser or user.is_staff))


# ==================== IAM 角色映射管理 ====================


class IAMRoleMappingViewSet(CustomModelViewSet):
    """
    IAM 角色映射管理
    提供映射的 CRUD 操作，用于管理员配置 IAM 角色 → 本地角色的对应关系
    """
    queryset = IAMRoleMapping.objects.select_related('local_role').all()
    serializer_class = IAMRoleMappingSerializer
    permission_classes = [IAMMappingAdminPermission]
    ordering_fields = ('priority', 'sort', 'create_datetime')
    search_fields = ('iam_role_code', 'iam_role_name', 'local_role__name')
    filterset_fields = ('is_active', 'auto_sync', 'local_role')


class IAMDeptMappingViewSet(CustomModelViewSet):
    """
    IAM 部门映射管理
    """
    queryset = IAMDeptMapping.objects.select_related('local_dept').all()
    serializer_class = IAMDeptMappingSerializer
    permission_classes = [IAMMappingAdminPermission]
    search_fields = ('iam_dept_code', 'iam_dept_name', 'local_dept__name')
    filterset_fields = ('is_active', 'auto_sync')


# ==================== IAM 角色列表查询（从 IAM 拉取） ====================


@method_decorator(csrf_exempt, name='dispatch')
class IAMRemoteRolesView(APIView):
    """
    查看 IAM 系统中所有可用角色
    用于管理员配置映射时的参考数据
    """

    def get(self, request):
        success, roles = iam_role_service.get_all_roles()

        if not success:
            return Response({
                'code': 5000,
                'msg': '获取 IAM 角色列表失败',
                'data': None
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        return Response({
            'code': 2000,
            'msg': 'success',
            'data': {
                'roles': roles,
                'total': len(roles),
            }
        })


# ==================== 角色同步日志查询 ====================


class RoleSyncLogViewSet(CustomModelViewSet):
    """
    角色同步日志查询
    只读，查看历史同步记录
    """
    queryset = RoleSyncLog.objects.select_related('user').all().order_by('-create_datetime')
    serializer_class = RoleSyncLogSerializer
    permission_classes = [IAMMappingAdminPermission]
    search_fields = ('user__username', 'sync_action', 'sync_result')
    filterset_fields = ('sync_action', 'sync_result')

    def create(self, request, *args, **kwargs):
        """禁止手动创建日志"""
        return Response({
            'code': 4000,
            'msg': '同步日志为系统自动记录，不支持手动创建',
        }, status=status.HTTP_400_BAD_REQUEST)


# ==================== 手动触发角色同步 ====================


@method_decorator(csrf_exempt, name='dispatch')
class ManualRoleSyncView(APIView):
    """
    手动触发角色同步
    用于管理员强制刷新某个用户的 IAM 角色
    """

    def post(self, request):
        user_id = request.data.get('user_id', '')
        token_id = request.data.get('token_id', '')

        if not user_id:
            return Response({
                'code': 4000,
                'msg': '用户 ID 不能为空',
                'data': None
            }, status=status.HTTP_400_BAD_REQUEST)

        try:
            user = Users.objects.get(id=int(user_id))
        except Users.DoesNotExist:
            return Response({
                'code': 4001,
                'msg': f'用户 ID {user_id} 不存在',
                'data': None
            }, status=status.HTTP_404_NOT_FOUND)
        except ValueError:
            return Response({
                'code': 4002,
                'msg': '用户 ID 格式错误',
                'data': None
            }, status=status.HTTP_400_BAD_REQUEST)

        remote_ip = get_client_ip(request)

        # 如果没有传入 tokenId，尝试从 IAM 获取
        if not token_id:
            # 手动同步时，仅清除缓存并记录
            role_cache_manager.delete_user_roles(user.id)
            return Response({
                'code': 2000,
                'msg': '已清除角色缓存，用户下次登录时将重新同步',
                'data': {
                    'user_id': user.id,
                    'username': user.username,
                }
            })

        # 有 tokenId 则立即同步
        success, summary = role_sync_engine.refresh_user_roles(
            user=user,
            token_id=token_id,
            remote_ip=remote_ip,
        )

        if success:
            return Response({
                'code': 2000,
                'msg': '角色同步成功',
                'data': summary
            })
        else:
            return Response({
                'code': 5000,
                'msg': '角色同步失败',
                'data': summary
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# ==================== 当前活跃角色切换 ====================


@method_decorator(csrf_exempt, name='dispatch')
class SwitchCurrentRoleView(APIView):
    """
    切换当前活跃角色
    当用户拥有多个角色时，允许用户选择当前使用的角色
    切换后前端需重新拉取菜单和按钮权限
    """

    def post(self, request):
        role_id = request.data.get('role_id', '')

        if not role_id:
            return Response({
                'code': 4000,
                'msg': '角色 ID 不能为空',
                'data': None
            }, status=status.HTTP_400_BAD_REQUEST)

        try:
            role = Role.objects.get(id=int(role_id))
        except Role.DoesNotExist:
            return Response({
                'code': 4001,
                'msg': f'角色 ID {role_id} 不存在',
                'data': None
            }, status=status.HTTP_404_NOT_FOUND)

        user = request.user

        # 检查用户是否拥有此角色
        if not user.role.filter(id=role.id).exists():
            return Response({
                'code': 4002,
                'msg': '您没有此角色，无法切换',
                'data': None
            }, status=status.HTTP_403_FORBIDDEN)

        # 更新当前活跃角色
        user.current_role = role
        user.save(update_fields=['current_role'])

        logger.info(f"用户 {user.username} 切换当前角色为: {role.name}")

        return Response({
            'code': 2000,
            'msg': '角色切换成功',
            'data': {
                'current_role': {
                    'id': role.id,
                    'name': role.name,
                    'key': role.key,
                }
            }
        })

    def get(self, request):
        """获取当前活跃角色"""
        user = request.user
        current = user.current_role

        all_user_roles = [
            {'id': r.id, 'name': r.name, 'key': r.key}
            for r in user.role.all()
        ]

        return Response({
            'code': 2000,
            'msg': 'success',
            'data': {
                'current_role': {
                    'id': current.id if current else None,
                    'name': current.name if current else None,
                    'key': current.key if current else None,
                },
                'available_roles': all_user_roles,
            }
        })


# ==================== 用户角色信息（含 IAM 原始角色） ====================


@method_decorator(csrf_exempt, name='dispatch')
class UserIAMRolesView(APIView):
    """
    获取用户的完整角色信息
    包括 IAM 原始角色、本地映射角色、当前活跃角色
    """

    def get(self, request):
        user = request.user

        # 本地角色信息
        local_roles = [
            {
                'id': r.id,
                'name': r.name,
                'key': r.key,
                'is_current': (user.current_role_id == r.id),
            }
            for r in user.role.all()
        ]

        # IAM 映射信息（如果有缓存的话）
        cached_iam_roles = role_cache_manager.get_user_roles(user.id)

        # 检查每个本地角色是否来自 IAM
        for role_info in local_roles:
            role_info['source'] = 'local'  # 默认为本地
            try:
                mapping = IAMRoleMapping.objects.filter(
                    local_role_id=role_info['id'],
                    is_active=True,
                ).first()
                if mapping:
                    role_info['source'] = 'iam'
                    role_info['iam_role_code'] = mapping.iam_role_code
                    role_info['iam_role_name'] = mapping.iam_role_name
            except Exception:
                pass

        return Response({
            'code': 2000,
            'msg': 'success',
            'data': {
                'user_id': user.id,
                'username': user.username,
                'local_roles': local_roles,
                'cached_iam_roles': cached_iam_roles,
            }
        })


# ==================== 同步统计 ====================


@method_decorator(csrf_exempt, name='dispatch')
class RoleSyncStatsView(APIView):
    """
    角色同步统计信息
    查看最近同步状态、映射覆盖率等
    """

    def get(self, request):
        from django.db.models import Count
        from django.utils import timezone
        from datetime import timedelta

        # 最近 24 小时同步统计
        last_24h = timezone.now() - timedelta(hours=24)
        recent_logs = RoleSyncLog.objects.filter(create_datetime__gte=last_24h)

        total_syncs = recent_logs.count()
        success_count = recent_logs.filter(sync_result='success').count()
        failed_count = recent_logs.filter(sync_result='failed').count()

        # 映射覆盖统计
        total_mappings = IAMRoleMapping.objects.count()
        active_mappings = IAMRoleMapping.objects.filter(is_active=True).count()
        auto_sync_mappings = IAMRoleMapping.objects.filter(auto_sync=True, is_active=True).count()

        # 用户角色分布
        user_role_dist = (
            Users.objects.filter(is_active=True)
            .values('role__name')
            .annotate(count=Count('role'))
            .order_by('-count')[:20]
        )

        return Response({
            'code': 2000,
            'msg': 'success',
            'data': {
                'last_24h': {
                    'total_syncs': total_syncs,
                    'success': success_count,
                    'failed': failed_count,
                },
                'mappings': {
                    'total': total_mappings,
                    'active': active_mappings,
                    'auto_sync': auto_sync_mappings,
                },
                'user_role_distribution': list(user_role_dist),
            }
        })
