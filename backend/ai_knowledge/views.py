# -*- coding: utf-8 -*-
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated

from ai_knowledge.models import AiAssistant, AiAssistantTargetUser
from ai_knowledge.serializers import (
    AiAssistantAuthorizedSerializer,
    AiAssistantSerializer,
    AiAssistantWriteSerializer,
    rebuild_ai_assistant_target_users,
)
from dvadmin.system.models import Users
from dvadmin.utils.json_response import DetailResponse, ErrorResponse, SuccessResponse
from dvadmin.utils.viewset import CustomModelViewSet


def _user_sees_all_enabled_assistants(user) -> bool:
    """Django 超级用户，或 dvadmin 默认「管理员」角色（key=admin）可看全部已启用助手。"""
    if getattr(user, "is_superuser", False):
        return True
    if hasattr(user, "role"):
        return user.role.filter(key="admin").exists()
    return False


class AiAssistantViewSet(CustomModelViewSet):
    """
    AI 助手管理：列表（仅创建人）、增删改查、授权规则同消息中心。
    authorized_list：当前登录用户被授权且已启用的助手，供对话页下拉使用。
    """

    queryset = AiAssistant.objects.all().order_by("sort", "id")
    serializer_class = AiAssistantSerializer
    create_serializer_class = AiAssistantWriteSerializer
    update_serializer_class = AiAssistantWriteSerializer
    extra_filter_backends = []

    def get_queryset(self):
        base = AiAssistant.objects.all()
        prefetch_actions = (
            "list",
            "retrieve",
            "update",
            "partial_update",
            "destroy",
            "auth_scope",
            "revoke_auth",
        )
        if self.action in prefetch_actions:
            base = base.prefetch_related("target_user", "target_role", "target_dept")
        qs = base.order_by("sort", "id")
        if self.action == "list":
            return qs.filter(creator_id=self.request.user.id)
        if _user_sees_all_enabled_assistants(self.request.user):
            return qs
        return qs.filter(creator_id=self.request.user.id)

    @action(methods=["get"], detail=True, url_path="auth_scope")
    def auth_scope(self, request, pk=None):
        """
        查询授权详情：已选角色、部门，以及中间表中展开的用户（分页）。
        """
        assistant = self.get_object()
        from dvadmin.system.views.dept import DeptSerializer
        from dvadmin.system.views.role import RoleSerializer
        from dvadmin.system.views.user import UserSerializer

        page = max(1, int(request.query_params.get("page", 1)))
        limit = min(max(1, int(request.query_params.get("limit", 20))), 200)

        roles = assistant.target_role.all()
        depts = assistant.target_dept.all()
        role_data = RoleSerializer(roles, many=True, request=request).data
        dept_data = DeptSerializer(depts, many=True, request=request).data

        user_ids = list(
            assistant.target_user.all().order_by("id").values_list("pk", flat=True)
        )
        total = len(user_ids)
        if total == 0:
            slice_ids = []
            page = 1
        else:
            paginator = Paginator(user_ids, limit)
            safe_page = min(page, paginator.num_pages)
            safe_page = max(1, safe_page)
            page_obj = paginator.page(safe_page)
            page = page_obj.number
            slice_ids = list(page_obj.object_list)
        users_qs = Users.objects.filter(pk__in=slice_ids).order_by("id")
        user_data = UserSerializer(users_qs, many=True, request=request).data

        return DetailResponse(
            data={
                "assistant_id": assistant.id,
                "assistant_name": assistant.name,
                "target_type": assistant.target_type,
                "roles": role_data,
                "depts": dept_data,
                "users": user_data,
                "user_total": total,
                "user_page": page,
                "user_limit": limit,
            },
            msg="获取成功",
        )

    @action(methods=["post"], detail=True, url_path="revoke_auth")
    def revoke_auth(self, request, pk=None):
        """
        撤销授权：revoke_type = user | role | dept，ids 为对应主键列表。
        - user：从中间表移除（任意 target_type 均有效）。
        - role / dept：仅从 M2M 移除并重新展开用户（需与 target_type 一致）。
        """
        assistant = self.get_object()
        revoke_type = (request.data.get("revoke_type") or "").strip().lower()
        ids = request.data.get("ids")
        if not isinstance(ids, list) or not ids:
            return ErrorResponse(msg="请提供非空的 ids 数组")
        try:
            ids = [int(x) for x in ids]
        except (TypeError, ValueError):
            return ErrorResponse(msg="ids 须为整数列表")

        t = int(assistant.target_type or 0)

        if revoke_type not in ("user", "role", "dept"):
            return ErrorResponse(msg="revoke_type 须为 user、role 或 dept")
        if revoke_type == "role" and t != 1:
            return ErrorResponse(msg="仅「按角色」授权时可撤销角色")
        if revoke_type == "dept" and t != 2:
            return ErrorResponse(msg="仅「按部门」授权时可撤销部门")

        with transaction.atomic():
            if revoke_type == "user":
                AiAssistantTargetUser.objects.filter(
                    ai_assistant_id=assistant.id, users_id__in=ids
                ).delete()
            elif revoke_type == "role":
                assistant.target_role.remove(*ids)
                rebuild_ai_assistant_target_users(assistant, request=request)
            else:
                assistant.target_dept.remove(*ids)
                rebuild_ai_assistant_target_users(assistant, request=request)

        return SuccessResponse(data=[], msg="撤销成功")

    @action(
        methods=["GET"],
        detail=False,
        permission_classes=[IsAuthenticated],
    )
    def authorized_list(self, request):
        """
        下拉数据：仅「启用」的助手。
        - Django 超级管理员：可见全部已启用（与是否写入 target_user 无关）。
        - 其他用户：在中间表 target_user 中，或为创建人（避免配置者选了角色/部门却未包含自己时看不到）。
        """
        user = request.user
        enabled = AiAssistant.objects.filter(status=AiAssistant.STATUS_ENABLED)
        if _user_sees_all_enabled_assistants(user):
            qs = enabled.order_by("sort", "id")
        else:
            qs = (
                enabled.filter(
                    Q(target_user__id=user.id) | Q(creator_id=user.id)
                )
                .distinct()
                .order_by("sort", "id")
            )
        ser = AiAssistantAuthorizedSerializer(qs, many=True, request=request)
        return SuccessResponse(data=ser.data, msg="获取成功")
