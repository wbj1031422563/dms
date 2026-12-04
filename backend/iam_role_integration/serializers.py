from rest_framework import serializers

from dvadmin.utils.serializers import CustomModelSerializer

from .models import IAMDeptMapping, IAMRoleMapping, RoleSyncLog


class IAMRoleMappingSerializer(CustomModelSerializer):
    local_role_name = serializers.CharField(source="local_role.name", read_only=True)

    class Meta:
        model = IAMRoleMapping
        fields = "__all__"
        read_only_fields = ["id", "creator", "modifier", "create_datetime", "update_datetime", "local_role_name"]


class IAMDeptMappingSerializer(CustomModelSerializer):
    local_dept_name = serializers.CharField(source="local_dept.name", read_only=True)

    class Meta:
        model = IAMDeptMapping
        fields = "__all__"
        read_only_fields = ["id", "creator", "modifier", "create_datetime", "update_datetime", "local_dept_name"]


class RoleSyncLogSerializer(CustomModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = RoleSyncLog
        fields = "__all__"
        read_only_fields = (
            "id",
            "creator",
            "modifier",
            "create_datetime",
            "update_datetime",
            "user",
            "sync_action",
            "sync_result",
            "iam_roles_raw",
            "mapped_roles",
            "added_roles",
            "removed_roles",
            "error_message",
            "iam_response_time",
        )
