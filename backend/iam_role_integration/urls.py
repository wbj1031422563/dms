"""
IAM 角色集成模块路由配置
"""
from django.urls import path
from rest_framework.routers import DefaultRouter

from iam_role_integration.views import (
    IAMRoleMappingViewSet,
    IAMDeptMappingViewSet,
    IAMRemoteRolesView,
    RoleSyncLogViewSet,
    ManualRoleSyncView,
    SwitchCurrentRoleView,
    UserIAMRolesView,
    RoleSyncStatsView,
)

app_name = 'iam_role_integration'

# DRF Router 注册 ViewSet
router = DefaultRouter()
router.register(r'mappings/role', IAMRoleMappingViewSet, basename='iam_role_mapping')
router.register(r'mappings/dept', IAMDeptMappingViewSet, basename='iam_dept_mapping')
router.register(r'logs', RoleSyncLogViewSet, basename='iam_role_sync_log')

urlpatterns = [
    # ==================== IAM 远程角色查询 ====================
    path('remote-roles/', IAMRemoteRolesView.as_view(), name='iam_remote_roles'),

    # ==================== 手动同步 ====================
    path('sync/manual/', ManualRoleSyncView.as_view(), name='manual_role_sync'),

    # ==================== 当前角色切换 ====================
    path('user/switch-role/', SwitchCurrentRoleView.as_view(), name='switch_current_role'),

    # ==================== 用户角色信息 ====================
    path('user/roles/', UserIAMRolesView.as_view(), name='user_iam_roles'),

    # ==================== 同步统计 ====================
    path('sync/stats/', RoleSyncStatsView.as_view(), name='role_sync_stats'),
]

# 合并 Router URL
urlpatterns += router.urls
