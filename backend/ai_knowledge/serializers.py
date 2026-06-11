# -*- coding: utf-8 -*-
from rest_framework import serializers
from django_restql.fields import DynamicSerializerMethodField

from application import dispatch
from ai_knowledge.models import AiAssistant
from dvadmin.utils.minio_storage import minio_build_url
from dvadmin.utils.serializers import CustomModelSerializer


def _icon_image_display_url(obj) -> str:
    raw = (getattr(obj, "icon_image", None) or "").strip()
    if not raw:
        return ""
    engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
    if engine == "minio":
        return minio_build_url(raw)
    return raw


class AiAssistantSerializer(CustomModelSerializer):
    role_info = DynamicSerializerMethodField()
    user_info = DynamicSerializerMethodField()
    dept_info = DynamicSerializerMethodField()
    auth_scope_summary = serializers.SerializerMethodField(read_only=True)
    icon_image = serializers.SerializerMethodField(read_only=True)

    def get_icon_image(self, obj):
        return _icon_image_display_url(obj)

    def get_auth_scope_summary(self, obj: AiAssistant):
        if obj.is_all:
            return "全员可见"
        parts = []
        role_names = list(obj.target_role.all().values_list("name", flat=True))
        if role_names:
            parts.append("角色：" + "、".join(role_names))
        dept_names = list(obj.target_dept.all().values_list("name", flat=True))
        if dept_names:
            parts.append("部门：" + "、".join(dept_names))
        user_names = list(obj.target_user.all().values_list("name", flat=True)[:50])
        if user_names:
            suffix = " …" if obj.target_user.count() > 50 else ""
            parts.append("用户：" + "、".join(user_names) + suffix)
        return "；".join(parts) if parts else "（未授权）"

    def get_role_info(self, instance, parsed_query):
        roles = instance.target_role.all()
        from dvadmin.system.views.role import RoleSerializer
        return RoleSerializer(roles, many=True, parsed_query=parsed_query).data

    def get_user_info(self, instance, parsed_query):
        users = instance.target_user.all()
        from dvadmin.system.views.user import UserSerializer
        return UserSerializer(users, many=True, parsed_query=parsed_query).data

    def get_dept_info(self, instance, parsed_query):
        dept = instance.target_dept.all()
        from dvadmin.system.views.dept import DeptSerializer
        return DeptSerializer(dept, many=True, parsed_query=parsed_query).data

    class Meta:
        model = AiAssistant
        fields = "__all__"
        read_only_fields = ["id"]


class AiAssistantAuthorizedSerializer(CustomModelSerializer):
    """当前用户可见的助手（下拉 / iframe）"""
    icon_image = serializers.SerializerMethodField(read_only=True)

    def get_icon_image(self, obj):
        return _icon_image_display_url(obj)

    class Meta:
        model = AiAssistant
        fields = ("id", "name", "iframe_url", "icon", "icon_image", "sort")


class AiAssistantWriteSerializer(CustomModelSerializer):
    """创建/更新基础信息：授权字段（target_user/target_role/target_dept/is_all）
    通过专用 grant_auth / revoke_auth 端点管理，在此处为只读以防普通编辑操作越权。
    须将 creator / dept_belong_id 纳入 fields（只读），以便 CustomModelSerializer.create
    写入审计与归属字段；否则「仅本人数据权限」下列表无法匹配到新建记录。"""

    class Meta:
        model = AiAssistant
        fields = (
            "id",
            "name",
            "iframe_url",
            "icon",
            "icon_image",
            "sort",
            "status",
            "memo",
            "creator",
            "dept_belong_id",
        )
        read_only_fields = ("id", "creator", "dept_belong_id")
