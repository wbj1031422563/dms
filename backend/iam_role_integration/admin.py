"""
IAM 角色集成 Django Admin 注册
"""
from django.contrib import admin
from .models import IAMRoleMapping, IAMDeptMapping, RoleSyncLog


@admin.register(IAMRoleMapping)
class IAMRoleMappingAdmin(admin.ModelAdmin):
    list_display = ('iam_role_code', 'iam_role_name', 'local_role', 'auto_sync', 'is_active', 'priority')
    list_filter = ('auto_sync', 'is_active', 'local_role')
    search_fields = ('iam_role_code', 'iam_role_name', 'local_role__name')
    list_editable = ('auto_sync', 'is_active', 'priority')


@admin.register(IAMDeptMapping)
class IAMDeptMappingAdmin(admin.ModelAdmin):
    list_display = ('iam_dept_code', 'iam_dept_name', 'local_dept', 'auto_sync', 'is_active')
    list_filter = ('auto_sync', 'is_active')
    search_fields = ('iam_dept_code', 'iam_dept_name', 'local_dept__name')
    list_editable = ('auto_sync', 'is_active')


@admin.register(RoleSyncLog)
class RoleSyncLogAdmin(admin.ModelAdmin):
    list_display = ('user', 'sync_action', 'sync_result', 'create_datetime')
    list_filter = ('sync_action', 'sync_result', 'create_datetime')
    search_fields = ('user__username', 'error_message')
    readonly_fields = ('user', 'sync_action', 'sync_result', 'iam_roles_raw', 'mapped_roles',
                       'added_roles', 'removed_roles', 'error_message', 'iam_response_time')
