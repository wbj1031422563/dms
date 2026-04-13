# -*- coding: utf-8 -*-
from rest_framework import serializers
from django_restql.fields import DynamicSerializerMethodField

from ai_knowledge.models import AiAssistant, AiAssistantTargetUser
from dvadmin.system.models import Users
from dvadmin.utils.serializers import CustomModelSerializer


class AiAssistantTargetUserSerializer(CustomModelSerializer):
    class Meta:
        model = AiAssistantTargetUser
        fields = "__all__"
        read_only_fields = ["id"]


class AiAssistantSerializer(CustomModelSerializer):
    role_info = DynamicSerializerMethodField()
    user_info = DynamicSerializerMethodField()
    dept_info = DynamicSerializerMethodField()
    auth_scope_summary = serializers.SerializerMethodField(read_only=True)

    def get_auth_scope_summary(self, obj: AiAssistant):
        """查看/列表时直接可读：按类型展示用户、角色或部门（角色/部门模式附带展开人数）。"""
        t = int(obj.target_type or 0)
        if t == 0:
            names = list(obj.target_user.all().values_list("name", flat=True)[:500])
            if not names:
                return "（未选择用户）"
            suffix = " …" if obj.target_user.count() > 500 else ""
            return "用户：" + "、".join(names) + suffix
        if t == 1:
            roles = list(obj.target_role.all().values_list("name", flat=True))
            n = obj.target_user.count()
            if not roles:
                return "（未选择角色）" + (f"，已展开 {n} 名用户" if n else "")
            return "角色：" + "、".join(roles) + f"（已展开 {n} 名用户）"
        if t == 2:
            depts = list(obj.target_dept.all().values_list("name", flat=True))
            n = obj.target_user.count()
            if not depts:
                return "（未选择部门）" + (f"，已展开 {n} 名用户" if n else "")
            return "部门：" + "、".join(depts) + f"（已展开 {n} 名用户）"
        if t == 3:
            n = obj.target_user.count()
            return f"全员（已展开 {n} 名用户）"
        return ""

    def get_role_info(self, instance, parsed_query):
        roles = instance.target_role.all()
        from dvadmin.system.views.role import RoleSerializer

        return RoleSerializer(roles, many=True, parsed_query=parsed_query).data

    def get_user_info(self, instance, parsed_query):
        # 按用户：展示所选用户；按角色/部门/全员时中间表人数大，不在 user_info 里塞列表，请看 auth_scope_summary
        if int(instance.target_type or 0) != 0:
            return []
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

    class Meta:
        model = AiAssistant
        fields = ("id", "name", "iframe_url", "sort")


def _expand_authorized_user_ids(initial_data):
    target_type = int(initial_data.get("target_type") or 0)
    users = list(initial_data.get("target_user") or [])
    if target_type == 1:
        target_role = initial_data.get("target_role") or []
        users = Users.objects.filter(role__id__in=target_role).values_list("id", flat=True)
    elif target_type == 2:
        target_dept = initial_data.get("target_dept") or []
        users = Users.objects.filter(dept__id__in=target_dept).values_list("id", flat=True)
    elif target_type == 3:
        # 兼容旧数据；新建/编辑请仅用 0/1/2，前端已隐藏「全员」
        users = Users.objects.values_list("id", flat=True)
    return users


def expand_authorized_user_ids_from_assistant(assistant: AiAssistant):
    """根据助手当前 target_type 与 M2M 计算应写入中间表的用户主键（去重）。"""
    t = int(assistant.target_type or 0)
    if t == 0:
        return list(assistant.target_user.values_list("pk", flat=True).distinct())
    if t == 1:
        role_ids = list(assistant.target_role.values_list("id", flat=True))
        if not role_ids:
            return []
        return list(
            Users.objects.filter(role__id__in=role_ids)
            .values_list("id", flat=True)
            .distinct()
        )
    if t == 2:
        dept_ids = list(assistant.target_dept.values_list("id", flat=True))
        if not dept_ids:
            return []
        return list(
            Users.objects.filter(dept__id__in=dept_ids)
            .values_list("id", flat=True)
            .distinct()
        )
    if t == 3:
        return list(Users.objects.values_list("id", flat=True).distinct())
    return []


def rebuild_ai_assistant_target_users(assistant: AiAssistant, request=None):
    """清空并按当前规则重写 AiAssistantTargetUser（用于撤销角色/部门后同步展开用户）。"""
    # 使用 all_objects：物理删除该助手下全部中间行（含历史软删），避免残留唯一约束或脏数据
    AiAssistantTargetUser.all_objects.filter(ai_assistant_id=assistant.id).delete()
    user_ids = expand_authorized_user_ids_from_assistant(assistant)
    if not user_ids:
        return
    targetuser_data = [
        {"ai_assistant": assistant.id, "users": uid} for uid in user_ids
    ]
    ser = AiAssistantTargetUserSerializer(
        data=targetuser_data, many=True, request=request
    )
    ser.is_valid(raise_exception=True)
    ser.save()


class AiAssistantWriteSerializer(CustomModelSerializer):
    """创建/更新：与消息中心一致，展开角色/部门/全员为具体用户并写入中间表。"""

    def save(self, **kwargs):
        instance = super().save(**kwargs)
        assistant = instance
        AiAssistantTargetUser.all_objects.filter(ai_assistant_id=assistant.id).delete()

        users = _expand_authorized_user_ids(self.initial_data)
        targetuser_data = [
            {"ai_assistant": assistant.id, "users": user} for user in users
        ]
        if targetuser_data:
            ser = AiAssistantTargetUserSerializer(
                data=targetuser_data, many=True, request=self.request
            )
            ser.is_valid(raise_exception=True)
            ser.save()
        return assistant

    class Meta:
        model = AiAssistant
        fields = "__all__"
        read_only_fields = ["id"]
