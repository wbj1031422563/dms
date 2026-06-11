# -*- coding: utf-8 -*-
import os, time, hashlib
from django.core.files.storage import default_storage
from django.db.models import Q, F, Value, CharField
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated

from application import dispatch, settings
from ai_knowledge.models import AiAssistant
from ai_knowledge.serializers import (
    AiAssistantAuthorizedSerializer,
    AiAssistantSerializer,
    AiAssistantWriteSerializer,
)
from dvadmin.system.models import Dept, Role, RoleMenuButtonPermission, Users
from dvadmin.utils.json_response import DetailResponse, ErrorResponse, SuccessResponse
from dvadmin.utils.minio_storage import minio_upload, minio_build_url
from dvadmin.utils.viewset import CustomModelViewSet


def _user_sees_all_enabled_assistants(user) -> bool:
    """仅 Django 超级用户可在 authorized_list 中看到全部已启用助手。"""
    return bool(getattr(user, "is_superuser", False))


def _user_can_manage_ai_auth(user) -> bool:
    """是否具备 AI 助手授权相关权限（超管放行，其他用户需具备 aiAssistantManage 接口权限）。"""
    if not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "is_superuser", False):
        return True
    if not hasattr(user, "role"):
        return False
    role_ids = user.role.values_list("id", flat=True)
    return RoleMenuButtonPermission.objects.filter(
        role_id__in=role_ids,
        menu_button__api__startswith="/api/aiAssistantManage/",
    ).exists()


class AiAssistantViewSet(CustomModelViewSet):
    """
    AI 助手管理：列表/详情/改删等数据范围由菜单按钮「数据权限」与 DataLevelPermissionMargeFilter 控制。
    authorized_list：对话页下拉；仅超管见全部已启用，其余按 is_all / 用户 / 角色 / 部门。
    """

    queryset = AiAssistant.objects.all().order_by("sort", "id")
    serializer_class = AiAssistantSerializer
    create_serializer_class = AiAssistantWriteSerializer
    update_serializer_class = AiAssistantWriteSerializer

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
        return base.order_by("sort", "id")

    def _deny_when_no_auth_manage_permission(self, request):
        if not _user_can_manage_ai_auth(request.user):
            return ErrorResponse(msg="无权限访问授权候选项")
        return None

    _multiple_delete_keys = openapi.Schema(
        description="主键列表",
        type=openapi.TYPE_ARRAY,
        items=openapi.Schema(type=openapi.TYPE_STRING),
    )

    @swagger_auto_schema(
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=["keys"],
            properties={"keys": _multiple_delete_keys},
        ),
        operation_summary="批量删除",
    )
    @action(methods=["delete"], detail=False)
    def multiple_delete(self, request, *args, **kwargs):
        keys = request.data.get("keys", None)
        if not keys:
            return ErrorResponse(msg="未获取到keys字段")
        qs = self.filter_queryset(self.get_queryset()).filter(id__in=keys)
        qs.update(is_deleted=True)
        return SuccessResponse(data=[], msg="删除成功")

    @action(methods=["get"], detail=True, url_path="auth_scope")
    def auth_scope(self, request, pk=None):
        """查询授权详情：已选角色、部门、用户。"""
        assistant = self.get_object()
        from dvadmin.system.views.dept import DeptSerializer
        from dvadmin.system.views.role import RoleSerializer
        from dvadmin.system.views.user import UserSerializer

        roles = assistant.target_role.all()
        depts = assistant.target_dept.all()
        users = assistant.target_user.all().order_by("id")

        role_data = RoleSerializer(roles, many=True, request=request).data
        dept_data = DeptSerializer(depts, many=True, request=request).data
        user_data = UserSerializer(users, many=True, request=request).data

        return DetailResponse(
            data={
                "assistant_id": assistant.id,
                "assistant_name": assistant.name,
                "is_all": assistant.is_all,
                "roles": role_data,
                "depts": dept_data,
                "users": user_data,
            },
            msg="获取成功",
        )

    @action(methods=["post"], detail=True, url_path="grant_auth")
    def grant_auth(self, request, pk=None):
        """
        新增授权：
          grant_type = user | role | dept → ids 为主键列表，追加到对应 M2M 字段。
          grant_type = is_all            → is_all 为 bool，切换全员可见开关。
        仅持有 aiAssistantManage 接口权限的用户可调用。
        """
        deny = self._deny_when_no_auth_manage_permission(request)
        if deny:
            return deny

        assistant = self.get_object()
        grant_type = (request.data.get("grant_type") or "").strip().lower()

        if grant_type == "is_all":
            is_all = request.data.get("is_all")
            if not isinstance(is_all, bool):
                return ErrorResponse(msg="is_all 须为布尔值")
            assistant.is_all = is_all
            assistant.save(update_fields=["is_all"])
            return SuccessResponse(data=[], msg="设置成功")

        if grant_type not in ("user", "role", "dept"):
            return ErrorResponse(msg="grant_type 须为 user、role、dept 或 is_all")

        ids = request.data.get("ids")
        if not isinstance(ids, list) or not ids:
            return ErrorResponse(msg="请提供非空的 ids 数组")
        try:
            ids = [int(x) for x in ids]
        except (TypeError, ValueError):
            return ErrorResponse(msg="ids 须为整数列表")

        if grant_type == "user":
            assistant.target_user.add(*ids)
        elif grant_type == "role":
            assistant.target_role.add(*ids)
        else:
            assistant.target_dept.add(*ids)

        return SuccessResponse(data=[], msg="授权成功")

    @action(methods=["post"], detail=True, url_path="revoke_auth")
    def revoke_auth(self, request, pk=None):
        """
        撤销授权：revoke_type = user | role | dept，ids 为对应主键列表。
        三种类型可独立撤销，互不影响。
        仅持有 aiAssistantManage 接口权限的用户可调用。
        """
        deny = self._deny_when_no_auth_manage_permission(request)
        if deny:
            return deny

        assistant = self.get_object()
        revoke_type = (request.data.get("revoke_type") or "").strip().lower()
        ids = request.data.get("ids")
        if not isinstance(ids, list) or not ids:
            return ErrorResponse(msg="请提供非空的 ids 数组")
        try:
            ids = [int(x) for x in ids]
        except (TypeError, ValueError):
            return ErrorResponse(msg="ids 须为整数列表")

        if revoke_type not in ("user", "role", "dept"):
            return ErrorResponse(msg="revoke_type 须为 user、role 或 dept")

        if revoke_type == "user":
            assistant.target_user.remove(*ids)
        elif revoke_type == "role":
            assistant.target_role.remove(*ids)
        else:
            assistant.target_dept.remove(*ids)

        return SuccessResponse(data=[], msg="撤销成功")

    @action(
        methods=["GET"],
        detail=False,
        permission_classes=[IsAuthenticated],
    )
    def authorized_list(self, request):
        """
        下拉数据：仅「启用」的助手。
        - 仅 Django 超级用户：全部已启用。
        - 其他用户：is_all=True 或在 target_user / target_role / target_dept 中匹配（OR 逻辑）。
        """
        user = request.user
        enabled = AiAssistant.objects.filter(status=AiAssistant.STATUS_ENABLED)
        if _user_sees_all_enabled_assistants(user):
            qs = enabled
        else:
            qs = enabled.filter(
                Q(is_all=True)
                | Q(target_user__id=user.id)
                | Q(target_role__in=user.role.all())
                | Q(target_dept=user.dept)
            ).distinct()
        qs = qs.order_by("sort", "id")
        ser = AiAssistantAuthorizedSerializer(qs, many=True, request=request)
        return SuccessResponse(data=ser.data, msg="获取成功")

    @action(methods=["GET"], detail=False, url_path="auth_options/users", permission_classes=[IsAuthenticated])
    def auth_option_users(self, request):
        deny = self._deny_when_no_auth_manage_permission(request)
        if deny:
            return deny
        search = (request.query_params.get("search") or "").strip()
        queryset = (
            Users.objects.exclude(is_superuser=True)
            .annotate(dept_name=F("dept__name"))
            .order_by("id")
        )
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search)
                | Q(username__icontains=search)
                | Q(mobile__icontains=search)
                | Q(dept__name__icontains=search)
            )
        queryset = queryset.values("id", "name", "mobile", "username", "dept_name")
        page = self.paginate_queryset(queryset)
        if page is not None:
            return self.get_paginated_response(page)
        return SuccessResponse(data=list(queryset), msg="获取成功")

    @action(methods=["GET"], detail=False, url_path="auth_options/roles", permission_classes=[IsAuthenticated])
    def auth_option_roles(self, request):
        deny = self._deny_when_no_auth_manage_permission(request)
        if deny:
            return deny
        search = (request.query_params.get("search") or "").strip()
        queryset = Role.objects.filter(status=True).all().order_by("sort", "id")
        if search:
            queryset = queryset.filter(Q(name__icontains=search) | Q(key__icontains=search))
        queryset = queryset.values("id", "name", "key")
        page = self.paginate_queryset(queryset)
        if page is not None:
            return self.get_paginated_response(page)
        return SuccessResponse(data=list(queryset), msg="获取成功")

    @action(methods=["GET"], detail=False, url_path="auth_options/depts", permission_classes=[IsAuthenticated])
    def auth_option_depts(self, request):
        deny = self._deny_when_no_auth_manage_permission(request)
        if deny:
            return deny
        search = (request.query_params.get("search") or "").strip()
        queryset = Dept.objects.filter(status=True).annotate(
            parent_name=F("parent__name"),
            status_label=Value("启用", output_field=CharField()),
        ).order_by("sort", "id")
        if search:
            queryset = queryset.filter(Q(name__icontains=search) | Q(parent__name__icontains=search))
        queryset = queryset.values("id", "name", "parent", "parent_name", "status_label")
        page = self.paginate_queryset(queryset)
        if page is not None:
            return self.get_paginated_response(page)
        return SuccessResponse(data=list(queryset), msg="获取成功")

    @action(detail=False, methods=["post"], url_path="upload_icon")
    def upload_icon(self, request):
        """上传自定义图标，根据系统配置走 MinIO / OSS / 本地存储"""
        file_obj = request.FILES.get("file")
        if not file_obj:
            return DetailResponse(msg="请选择文件")
        ext = os.path.splitext(file_obj.name)[1] or ".png"
        name = hashlib.md5((file_obj.name + str(time.time())).encode()).hexdigest()[:12] + ext
        file_engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
        try:
            if file_engine == "oss":
                from dvadmin.utils.aliyunoss import ali_oss_upload
                file_url = ali_oss_upload(file_obj, file_name=name)
            elif file_engine == "cos":
                from dvadmin.utils.tencentcos import tencent_cos_upload
                file_url = tencent_cos_upload(file_obj, file_name=name)
            elif file_engine == "minio":
                file_url = minio_upload(file_obj, file_name=name)
            else:
                path = default_storage.save(f"sso_icons/{name}", file_obj)
                file_url = f"{settings.MEDIA_URL}{path}".replace("//", "/")
        except Exception:
            return DetailResponse(msg="图标上传失败")
        display_url = minio_build_url(file_url) if file_engine == "minio" else file_url
        return DetailResponse(data={"url": file_url, "display_url": display_url})
