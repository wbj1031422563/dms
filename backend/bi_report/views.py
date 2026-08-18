import logging
import os
import time
import hashlib
import re
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Q, F, Value, CharField, Count
from django.utils import timezone
from drf_yasg import openapi
from rest_framework.decorators import action
from drf_yasg.utils import swagger_auto_schema
from rest_framework.permissions import IsAuthenticated

from application import dispatch, settings
from application.websocketConfig import websocket_push
from dvadmin.system.models import (
    Dept,
    MessageCenter,
    MessageCenterTargetUser,
    Role,
    RoleMenuButtonPermission,
    Users,
)
from dvadmin.utils.minio_storage import minio_upload, minio_build_url
from bi_report.models import BiReport, BiReportPushRecord
from bi_report.serializers import BiReportSerializer, BiReportWriteSerializer, BiReportAuthorizedSerializer
from dvadmin.utils.viewset import CustomModelViewSet
from dvadmin.utils.json_response import DetailResponse, ErrorResponse, SuccessResponse

logger = logging.getLogger(__name__)

def _user_sees_all_enabled_reports(user) -> bool:
    """仅 Django 超级用户可在 authorized_list 中看到全部已启用报表。"""
    return bool(getattr(user, "is_superuser", False))

def _user_can_manage_bi_report_auth(user) -> bool:
    """是否具备 BI 报表授权管理能力（超管放行，其他用户需具备 biReportManage 接口权限）。"""
    if not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "is_superuser", False):
        return True
    if not hasattr(user, "role"):
        return False
    role_ids = user.role.values_list("id", flat=True)
    return RoleMenuButtonPermission.objects.filter(
        role_id__in=role_ids,
        menu_button__api__startswith="/api/biReportManage/",
    ).exists()


def _expand_authorized_user_ids(report: BiReport) -> set[int]:
    """将报表的授权范围展开为用户 ID 集合。
    优先级：is_all 时返回全部启用用户；否则合并 target_user / target_role / target_dept（OR 逻辑）。
    """
    if report.is_all:
        return set(
            Users.objects.filter(is_active=True)
            .values_list("id", flat=True)
            .distinct()
        )

    user_ids = set(report.target_user.values_list("id", flat=True))

    role_ids = list(report.target_role.values_list("id", flat=True))
    if role_ids:
        user_ids.update(
            Users.objects.filter(is_active=True, role__id__in=role_ids)
            .values_list("id", flat=True)
            .distinct()
        )

    dept_ids = list(report.target_dept.values_list("id", flat=True))
    if dept_ids:
        user_ids.update(
            Users.objects.filter(is_active=True, dept__id__in=dept_ids)
            .values_list("id", flat=True)
            .distinct()
        )
    return user_ids


def _push_report(report: BiReport, request, only_new: bool = False) -> int:
    """向报表的授权用户发送消息中心消息与 WebSocket 推送，并记录推送关系。
    only_new=True 时仅向此前未被推送过的新增授权用户补推。
    """
    if report.status != BiReport.STATUS_ENABLED:
        raise ValueError("仅已启用报表可推送")

    user_ids = _expand_authorized_user_ids(report)
    if not user_ids:
        raise ValueError("授权范围内没有可选用户")

    if only_new:
        pushed_ids = set(
            BiReportPushRecord.objects.filter(report=report)
            .values_list("user_id", flat=True)
        )
        user_ids = user_ids - pushed_ids
        if not user_ids:
            raise ValueError("没有新增的授权用户，无需补推")

    now = timezone.now()
    dept_belong = str(getattr(request.user, "dept_id", "") or "")
    modifier = str(request.user.id)

    with transaction.atomic():
        msg = MessageCenter.objects.create(
            title=f"BI报表推送：{report.name}",
            content=f"您获得了一个新的 BI 报表访问权限：「{report.name}」。",
            target_type=0,
            creator=request.user,
            modifier=modifier,
            dept_belong_id=dept_belong,
        )

        target_rows = [
            MessageCenterTargetUser(
                messagecenter=msg,
                users_id=uid,
                creator=request.user,
                modifier=modifier,
                dept_belong_id=dept_belong,
            )
            for uid in user_ids
        ]
        MessageCenterTargetUser.objects.bulk_create(target_rows, ignore_conflicts=True)

        push_records = [
            BiReportPushRecord(
                report=report,
                user_id=uid,
                creator=request.user,
                modifier=modifier,
                dept_belong_id=dept_belong,
            )
            for uid in user_ids
        ]
        BiReportPushRecord.objects.bulk_create(push_records, ignore_conflicts=True)

    # 批量查询未读数，避免逐条 count
    unread_counts: dict[int, int] = dict(
        MessageCenterTargetUser.objects.filter(
            users_id__in=user_ids, is_read=False
        )
        .values("users_id")
        .annotate(cnt=Count("id"))
        .values_list("users_id", "cnt")
    )

    brief = (report.memo or "")[:100]
    for uid in user_ids:
        websocket_push(
            uid,
            {
                "sender": "system",
                "contentType": "BI_REPORT",
                "content": "您有新的 BI 报表推送",
                "unread": unread_counts.get(uid, 0),
                "bi_report": {
                    "report_id": report.id,
                    "title": report.name,
                    "brief": brief,
                    "iframe_url": report.iframe_url,
                },
            },
        )
    return len(user_ids)


class BiReportViewSet(CustomModelViewSet):
    """
    BI报表管理：列表/详情/改删等数据范围由菜单按钮「数据权限」与 DataLevelPermissionMargeFilter 控制。
    authorized_list：列表页下拉；仅超管见全部已启用，其余按 is_all / 用户 / 角色 / 部门。
    """
    queryset = BiReport.objects.all().order_by("sort", "id")
    serializer_class = BiReportSerializer
    create_serializer_class = BiReportWriteSerializer
    update_serializer_class = BiReportWriteSerializer

    def get_queryset(self):
        base = BiReport.objects.all()
        prefetch_actions = (
            "list",
            "retrieve",
            "update",
            "partial_update",
            "destroy",
            "auth_scope",
            "revoke_auth",
            "push",
            "re_push",
        )
        if self.action in prefetch_actions:
            base = base.prefetch_related("target_user", "target_role", "target_dept")
        return base.order_by("sort", "id")

    def perform_create(self, serializer):
        """新建报表时，若状态为启用则自动向授权用户推送一次。"""
        super().perform_create(serializer)
        instance = serializer.instance
        if instance and instance.status == BiReport.STATUS_ENABLED:
            try:
                _push_report(instance, self.request, only_new=False)
            except ValueError:
                # 无授权用户时仅记录，不阻断新增
                logger.info("BI报表 %s 创建后无授权用户，跳过自动推送", instance.id)
            except Exception:
                logger.exception("BI报表 %s 创建后自动推送失败", instance.id)

    def perform_update(self, serializer):
        """编辑报表时，若状态由停用变为启用则自动向授权用户推送一次。"""
        old_status = serializer.instance.status
        super().perform_update(serializer)
        instance = serializer.instance
        if (
            instance
            and old_status != BiReport.STATUS_ENABLED
            and instance.status == BiReport.STATUS_ENABLED
        ):
            try:
                _push_report(instance, self.request, only_new=False)
            except ValueError:
                logger.info("BI报表 %s 启用后无授权用户，跳过自动推送", instance.id)
            except Exception:
                logger.exception("BI报表 %s 启用后自动推送失败", instance.id)

    def _deny_when_no_auth_manage_permission(self, request):
        if not _user_can_manage_bi_report_auth(request.user):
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
        qs = self.get_queryset().filter(id__in=keys)
        qs.update(is_deleted=True)
        return SuccessResponse(data=[], msg="删除成功")

    @action(methods=["get"], detail=True, url_path="auth_scope")
    def auth_scope(self, request, pk=None):
        """查询授权详情：已选角色、部门、用户。"""
        report = self.get_object()
        from dvadmin.system.views.dept import DeptSerializer
        from dvadmin.system.views.role import RoleSerializer
        from dvadmin.system.views.user import UserSerializer
        roles = report.target_role.all()
        depts = report.target_dept.all()
        users = report.target_user.all().order_by("id")
        role_data = RoleSerializer(roles, many=True, request=request).data
        dept_data = DeptSerializer(depts, many=True, request=request).data
        user_data = UserSerializer(users, many=True, request=request).data
        return DetailResponse(
            data={
                "report_id": report.id,
                "report_name": report.name,
                "is_all": report.is_all,
                "roles": role_data,
                "depts": dept_data,
                "users": user_data,
            },
            msg="获取成功",
        )
    
    @action(methods=["post"], detail=True, url_path="grant_auth")
    def grant_auth(self, request, pk=None):
        """新增授权：grant_type = user | role | dept → ids 为主键列表，追加到对应 M2M 字段。
        grant_type = is_all            → is_all 为 bool，切换全员可见开关。
        仅持有 biReportManage 接口权限的用户可调用。"""
        deny = self._deny_when_no_auth_manage_permission(request)
        if deny:
            return deny

        report = self.get_object()
        grant_type = (request.data.get("grant_type") or "").strip().lower()

        if grant_type == "is_all":
            is_all = request.data.get("is_all")
            if not isinstance(is_all, bool):
                return ErrorResponse(msg="is_all 须为布尔值")
            report.is_all = is_all
            report.save(update_fields=["is_all"])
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

        if  grant_type == "user":
            report.target_user.add(*ids)
        elif grant_type == "role":
            report.target_role.add(*ids)
        else:
            report.target_dept.add(*ids)
        return SuccessResponse(data=[], msg="授权成功")

    @action(methods=["post"], detail=True, url_path="revoke_auth")
    def revoke_auth(self, request, pk=None):
        """撤销授权：revoke_type = user | role | dept，ids 为对应主键列表。
        三种类型可独立撤销，互不影响。
        仅持有 biReportManage 接口权限的用户可调用。"""
        deny = self._deny_when_no_auth_manage_permission(request)
        if deny:
            return deny
        report = self.get_object()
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
            report.target_user.remove(*ids)
        elif revoke_type == "role":
            report.target_role.remove(*ids)
        else:
            report.target_dept.remove(*ids)
        return SuccessResponse(data=[], msg="撤销成功")
    
    @action(methods=["GET"], detail=False, permission_classes=[IsAuthenticated])
    def authorized_list(self, request):
        """当前用户可见的报表（下拉 / iframe）
        - 仅 Django 超级用户：全部已启用。
        - 其他用户：is_all=True 或在 target_user / target_role / target_dept 中匹配（OR 逻辑）。
        """
        user = request.user
        enabled = BiReport.objects.filter(status=BiReport.STATUS_ENABLED)
        if _user_sees_all_enabled_reports(user):
            qs = enabled
        else:
            query = (
                Q(is_all=True)
                | Q(target_user__id=user.id)
                | Q(target_role__in=user.role.all())
            )
            if user.dept_id:
                query |= Q(target_dept=user.dept)
            qs = enabled.filter(query).distinct()
        qs = qs.order_by("sort", "id")
        ser = BiReportAuthorizedSerializer(qs, many=True, request=request)
        return SuccessResponse(data=ser.data, msg="获取成功")

    @action(methods=["post"], detail=False, url_path="upload_icon")
    def upload_icon(self, request):
        """上传自定义图标，根据系统配置走 MinIO / OSS / 本地存储"""
        file_obj = request.FILES.get("file")
        if not file_obj:
            return ErrorResponse(msg="请选择文件")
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
                path = default_storage.save(f"bi_report_icons/{name}", file_obj)
                file_url = f"{settings.MEDIA_URL}{path}".replace("//", "/")
        except Exception:
            return ErrorResponse(msg="图标上传失败")
        display_url = minio_build_url(file_url) if file_engine == "minio" else file_url
        return DetailResponse(data={"url": file_url, "display_url": display_url}, msg="上传成功")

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

    @action(methods=["post"], detail=True, url_path="push")
    def push(self, request, pk=None):
        """向当前报表的全部授权用户推送消息与 WebSocket 通知。"""
        deny = self._deny_when_no_auth_manage_permission(request)
        if deny:
            return deny
        report = self.get_object()
        try:
            count = _push_report(report, request, only_new=False)
        except ValueError as e:
            return ErrorResponse(msg=str(e))
        except Exception:
            logger.exception("BI报表 %s 推送失败", report.id)
            return ErrorResponse(msg="推送失败")
        return SuccessResponse(data={"pushed_count": count}, msg=f"已推送 {count} 人")

    @action(methods=["post"], detail=True, url_path="re_push")
    def re_push(self, request, pk=None):
        """补推：仅向新增授权用户发送消息与 WebSocket 通知。"""
        deny = self._deny_when_no_auth_manage_permission(request)
        if deny:
            return deny
        report = self.get_object()
        try:
            count = _push_report(report, request, only_new=True)
        except ValueError as e:
            return ErrorResponse(msg=str(e))
        except Exception:
            logger.exception("BI报表 %s 补推失败", report.id)
            return ErrorResponse(msg="补推失败")
        return SuccessResponse(data={"pushed_count": count}, msg=f"补推成功，新增 {count} 人")

    _batch_push_ids = openapi.Schema(
        description="报表主键列表",
        type=openapi.TYPE_ARRAY,
        items=openapi.Schema(type=openapi.TYPE_INTEGER),
    )

    @swagger_auto_schema(
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=["ids"],
            properties={"ids": _batch_push_ids},
        ),
        operation_summary="批量推送已启用报表",
    )
    @action(methods=["post"], detail=False, url_path="batch_push")
    def batch_push(self, request):
        """批量推送：仅处理状态为启用的报表，逐条推送并汇总结果。"""
        deny = self._deny_when_no_auth_manage_permission(request)
        if deny:
            return deny
        ids = request.data.get("ids", [])
        if not isinstance(ids, list) or not ids:
            return ErrorResponse(msg="请提供非空的 ids 数组")
        try:
            ids = [int(x) for x in ids]
        except (TypeError, ValueError):
            return ErrorResponse(msg="ids 须为整数列表")

        reports = self.get_queryset().filter(
            id__in=ids, status=BiReport.STATUS_ENABLED
        )
        pushed_count = 0
        failed = []
        for report in reports:
            try:
                pushed_count += _push_report(report, request, only_new=False)
            except ValueError as e:
                failed.append({"id": report.id, "name": report.name, "reason": str(e)})

        # 未启用的报表作为失败项返回
        enabled_ids = set(reports.values_list("id", flat=True))
        for rid in ids:
            if rid not in enabled_ids:
                failed.append({"id": rid, "name": "", "reason": "报表未启用或不存在"})

        msg = f"成功推送 {len(reports)} 条报表，共 {pushed_count} 人"
        if failed:
            msg += f"，失败 {len(failed)} 条"
        return SuccessResponse(
            data={"pushed_count": pushed_count, "failed": failed}, msg=msg
        )
