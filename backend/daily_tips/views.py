# -*- coding: utf-8 -*-

import calendar as cal_module

import mimetypes

import os

from collections import defaultdict

from datetime import date, timedelta



from django.conf import settings

from django.core.files.storage import default_storage

from django.db import transaction

from django.db.models import Q

from django.http import FileResponse, Http404

from django.utils import timezone

from django.utils.text import get_valid_filename

from drf_yasg.utils import swagger_auto_schema

from itsdangerous import BadSignature, SignatureExpired, TimestampSigner

from rest_framework.decorators import action

from rest_framework.permissions import AllowAny, IsAuthenticated



from application import dispatch

from daily_tips.models import DailyTip, DailyTipAttachment, DailyTipCategory, DutySchedule

from daily_tips.serializers import (

    DailyTipCategorySerializer,

    DailyTipDetailSerializer,

    DailyTipHomeSerializer,

    DailyTipListSerializer,

    DailyTipWriteSerializer,

    DutyScheduleSerializer,

    DutyScheduleCalendarSerializer,

)

from daily_tips.validators import local_today
from dvadmin.utils.home_pagination import HomePageNumberPagination

from daily_tips.services import (

    push_duty_reminder,

    batch_publish_tips,

    build_attachment_preview_url,

    delete_daily_tip_minio_objects,

    get_default_category,

    guess_mime_type,

    public_list_ordering,

    published_visible_qs,

    purge_daily_tip_attachments,

    re_push_tip,

    publish_tip,

    tip_visible_to_user,

)

from dvadmin.utils.aliyunoss import ali_oss_upload
from dvadmin.utils.editor_upload import check_editor_upload_size

from dvadmin.utils.json_response import DetailResponse, ErrorResponse, SuccessResponse

from dvadmin.utils.minio_storage import minio_build_url, minio_upload

from dvadmin.utils.permission import CustomPermission, has_api_permission

from dvadmin.utils.soft_delete_viewset import SoftDeleteViewSet

from dvadmin.utils.tencentcos import tencent_cos_upload





def _is_daily_tip_manager(user) -> bool:

    if getattr(user, "is_superuser", False):

        return True

    return has_api_permission(user, "/api/daily_tips/", "POST")





def _filter_by_date_range(qs, request):

    date_from = (request.query_params.get("date_from") or "").strip()

    date_to = (request.query_params.get("date_to") or "").strip()

    if date_from:

        qs = qs.filter(

            Q(publish_start__gte=date_from) | Q(publish_start__isnull=True, create_datetime__gte=date_from)

        )

    if date_to:

        qs = qs.filter(

            Q(publish_start__lte=date_to) | Q(publish_start__isnull=True, create_datetime__lte=date_to)

        )

    return qs





def _filter_by_time_range(qs, request):

    """time_range: today | week | all（与 date_from/date_to 可并存）"""

    tr = (request.query_params.get("time_range") or "all").strip().lower()

    if tr == "all":

        return qs

    today = local_today()

    if tr == "today":

        return qs.filter(

            Q(publish_start__isnull=True) | Q(publish_start__lte=today),

            Q(publish_end__isnull=True) | Q(publish_end__gte=today),

        )

    if tr == "week":

        start = today - timedelta(days=7)

        return qs.filter(Q(publish_start__isnull=True) | Q(publish_start__gte=start))

    return qs





def _filter_category(qs, request, *, manager: bool):

    category = (request.query_params.get("category") or "").strip()

    if not category:

        return qs

    if category.isdigit():

        return qs.filter(category_id=int(category))

    if manager:

        return qs.filter(category__code=category)

    return qs.filter(category__code=category)





class DailyTipCategoryViewSet(SoftDeleteViewSet):

    """贴士分类管理。

    分类为全员共享配置，不按部门隔离；禁用 DataLevelPermissionMargeFilter。
    """

    extra_filter_class = []  # 与 DailyTipViewSet 一致，分类不按部门过滤


    queryset = DailyTipCategory.objects.all()

    serializer_class = DailyTipCategorySerializer

    create_serializer_class = DailyTipCategorySerializer

    update_serializer_class = DailyTipCategorySerializer



    def get_permissions(self):

        if self.action in ("list", "retrieve"):

            return [IsAuthenticated()]

        return [IsAuthenticated(), CustomPermission()]



    def get_queryset(self):

        qs = DailyTipCategory.objects.filter(is_deleted=False)

        keyword = (self.request.query_params.get("keyword") or "").strip()

        if keyword:

            qs = qs.filter(Q(name__icontains=keyword) | Q(code__icontains=keyword))

        active_only = self.request.query_params.get("active_only")

        if active_only in ("1", "true", "True") and not _is_daily_tip_manager(

            self.request.user

        ):

            qs = qs.filter(is_active=True)

        elif active_only in ("1", "true", "True"):

            qs = qs.filter(is_active=True)

        return qs.order_by("sort", "id")



    def list(self, request, *args, **kwargs):

        if not _is_daily_tip_manager(request.user):

            qs = self.get_queryset().filter(is_active=True)

        else:

            qs = self.filter_queryset(self.get_queryset())

        ser = DailyTipCategorySerializer(qs, many=True, request=request)

        return SuccessResponse(data=ser.data, msg="获取成功")





class DailyTipViewSet(SoftDeleteViewSet):

    """日常贴士：单 ViewSet，读写权限由菜单按钮与 get_queryset 区分。

    注意：日常贴士面向全员可见，不按部门隔离数据。
    设为 extra_filter_class = [] 以禁用基类的 DataLevelPermissionMargeFilter。
    """

    extra_filter_class = []  # 禁用部门级数据过滤（贴士为全员可见）


    queryset = DailyTip.objects.all()

    serializer_class = DailyTipListSerializer

    create_serializer_class = DailyTipWriteSerializer

    update_serializer_class = DailyTipWriteSerializer

    retrieve_serializer_class = DailyTipDetailSerializer

    # category 在 get_queryset 中按 code/id 筛选；勿纳入 AutoFilterSet（FK 会把 code 当 id）

    filter_fields = ["status", "importance", "is_pinned", "show_on_home", "title"]



    def get_permissions(self):

        if self.action in (

            "home",

            "list",

            "retrieve",

            "attachment_preview",

            "attachment_stream",

        ):

            return [IsAuthenticated()]

        if self.action in (
            "publish",
            "offline",
            "batch_publish",
            "re_push",
            "upload_attachment",
            "upload_editor_image",
        ):

            return [IsAuthenticated(), CustomPermission()]

        if self.action in ("create", "update", "partial_update", "destroy", "multiple_delete"):

            return [IsAuthenticated(), CustomPermission()]

        return super().get_permissions()



    def get_queryset(self):

        qs = DailyTip.objects.filter(is_deleted=False).select_related("category").prefetch_related(

            "attachments"

        )

        if _is_daily_tip_manager(self.request.user):

            status = self.request.query_params.get("status")

            keyword = (self.request.query_params.get("keyword") or "").strip()

            title = (self.request.query_params.get("title") or keyword).strip()

            importance = (self.request.query_params.get("importance") or "").strip()

            if status:

                qs = qs.filter(status=status)

            qs = _filter_category(qs, self.request, manager=True)

            if title:

                qs = qs.filter(

                    Q(title__icontains=title) | Q(summary__icontains=title)

                )

            if importance:

                qs = qs.filter(importance=importance)

            return public_list_ordering(qs)



        qs = published_visible_qs(self.request.user)

        qs = _filter_category(qs, self.request, manager=False)

        keyword = (self.request.query_params.get("keyword") or "").strip()

        importance = (self.request.query_params.get("importance") or "").strip()

        if keyword:

            qs = qs.filter(Q(title__icontains=keyword) | Q(summary__icontains=keyword))

        if importance:

            qs = qs.filter(importance=importance)

        qs = _filter_by_time_range(qs, self.request)

        qs = _filter_by_date_range(qs, self.request)

        return public_list_ordering(qs)



    def list(self, request, *args, **kwargs):

        qs = self.filter_queryset(self.get_queryset())

        page = self.paginate_queryset(qs)

        ser = DailyTipListSerializer(

            page if page is not None else qs,

            many=True,

            request=request,

        )

        if page is not None:

            return self.get_paginated_response(ser.data)

        return SuccessResponse(data=ser.data, msg="获取成功")



    def retrieve(self, request, *args, **kwargs):

        instance = self.get_object()

        if not _is_daily_tip_manager(request.user):

            if not tip_visible_to_user(instance, request.user):

                return ErrorResponse(msg="贴士不存在或不可见", code=404)

        serializer = self.get_serializer(instance)

        return DetailResponse(data=serializer.data, msg="获取成功")



    @swagger_auto_schema(operation_summary="首页日常贴士 Top N")

    @action(detail=False, methods=["get"], url_path="home")

    def home(self, request):

        try:

            limit = int(request.query_params.get("limit", 5))

        except ValueError:

            limit = 5

        limit = max(1, min(limit, 20))

        qs = published_visible_qs(request.user).filter(show_on_home=True)

        ordered = public_list_ordering(qs)
        pagination = None
        if "page" in request.query_params:
            pagination = HomePageNumberPagination()
            pagination.page_size = limit
            tips = pagination.paginate_queryset(ordered, request, view=self)
        else:
            tips = list(ordered[:limit])

        for t in tips:

            if t.summary and len(t.summary) > 50:

                t.summary = t.summary[:50] + "…"

        ser = DailyTipHomeSerializer(tips, many=True, request=request)

        if pagination is not None:
            return pagination.get_paginated_response(ser.data)

        return DetailResponse(data=ser.data, msg="获取成功")



    @swagger_auto_schema(operation_summary="发布日常贴士")
    @action(methods=["post"], detail=True, permission_classes=[IsAuthenticated, CustomPermission])

    def publish(self, request, pk=None):

        instance = self.get_object()

        if instance.status not in {"draft", "offline"}:

            return ErrorResponse(msg="仅草稿或已下架状态可发布")

        if not (instance.title or "").strip():

            return ErrorResponse(msg="标题不能为空")

        if not (instance.summary or "").strip() and not (instance.content or "").strip():

            return ErrorResponse(msg="摘要与正文至少填写一项")

        target_data = request.data.get("target_data") if request.data else None
        try:
            publish_tip(instance, request, target_data=target_data)
        except ValueError as e:
            return ErrorResponse(msg=str(e))

        ser = DailyTipDetailSerializer(instance, request=request)

        return DetailResponse(data=ser.data, msg="发布成功")



    @swagger_auto_schema(operation_summary="批量发布日常贴士")
    @action(methods=["post"], detail=False, permission_classes=[IsAuthenticated, CustomPermission])

    def batch_publish(self, request):

        ids = request.data.get("ids", [])
        if not ids:
            return ErrorResponse(msg="请选择要发布的贴士")

        target_data = request.data.get("target_data") if request.data else None
        published, failed = batch_publish_tips(ids, request, target_data=target_data)
        return DetailResponse(
            data={"published": published, "failed": failed},
            msg=f"成功发布 {len(published)} 条贴士",
        )



    @swagger_auto_schema(operation_summary="补推日常贴士")
    @action(methods=["post"], detail=True, permission_classes=[IsAuthenticated, CustomPermission])

    def re_push(self, request, pk=None):

        instance = self.get_object()
        if instance.status != "published":
            return ErrorResponse(msg="仅已发布贴士可补推")

        target_data = {
            "scope_type": request.data.get("scope_type"),
            "target_user": request.data.get("target_user", []),
            "target_dept": request.data.get("target_dept", []),
        }
        try:
            count = re_push_tip(instance, request, target_data=target_data)
        except ValueError as e:
            return ErrorResponse(msg=str(e))
        return DetailResponse(msg=f"补推成功，新增 {count} 位接收人")



    @action(methods=["post"], detail=True, permission_classes=[IsAuthenticated, CustomPermission])

    def offline(self, request, pk=None):

        instance = self.get_object()

        if instance.status != "published":

            return ErrorResponse(msg="仅已发布状态可下线")

        instance.status = "offline"

        instance.save(update_fields=["status"])

        return DetailResponse(msg="下架成功")



    @swagger_auto_schema(operation_summary="富文本插图上传")

    @action(methods=["post"], detail=False, url_path="upload_editor_image")

    def upload_editor_image(self, request):

        file = request.FILES.get("file")

        if not file:

            return ErrorResponse(msg="请上传文件")

        size_err = check_editor_upload_size(file)

        if size_err:

            return ErrorResponse(msg=size_err)

        tip_id = request.data.get("tip_id")

        tip = None

        if tip_id:

            tip = DailyTip.objects.filter(id=tip_id, is_deleted=False).first()

            if not tip:

                return ErrorResponse(msg="贴士不存在")

        else:

            default_cat = get_default_category()

            if not default_cat:

                return ErrorResponse(msg="请先配置至少一个贴士分类")

            tip = DailyTip.objects.create(

                title="",

                category=default_cat,

                status="draft",

                creator=request.user,

                modifier=str(request.user.id),

                dept_belong_id=str(getattr(request.user, "dept_id", "") or ""),

            )



        file_engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"

        safe_name = get_valid_filename(file.name or "file")

        try:

            if file_engine == "oss":

                file_url = ali_oss_upload(file, file_name=safe_name)

            elif file_engine == "cos":

                file_url = tencent_cos_upload(file, file_name=safe_name)

            elif file_engine == "minio":

                file_url = minio_upload(file, file_name=safe_name)

            else:

                path = default_storage.save(f"daily_tips/editor/{safe_name}", file)

                file_url = f"{settings.MEDIA_URL}{path}".replace("//", "/")

        except Exception:

            return ErrorResponse(msg="文件上传失败")



        display_url = minio_build_url(file_url) if file_engine == "minio" else file_url

        return DetailResponse(

            data={

                "file_url": file_url,

                "url": display_url,

                "tip_id": tip.id,

            },

            msg="上传成功",

        )



    @swagger_auto_schema(operation_summary="附件上传")

    @action(methods=["post"], detail=False, url_path="upload_attachment")

    def upload_attachment(self, request):

        file = request.FILES.get("file")

        if not file:

            return ErrorResponse(msg="请上传文件")

        tip_id = request.data.get("tip_id")

        tip = None

        if tip_id:

            tip = DailyTip.objects.filter(id=tip_id, is_deleted=False).first()

            if not tip:

                return ErrorResponse(msg="贴士不存在")

        else:

            default_cat = get_default_category()

            if not default_cat:

                return ErrorResponse(msg="请先配置至少一个贴士分类")

            tip = DailyTip.objects.create(

                title="",

                category=default_cat,

                status="draft",

                creator=request.user,

                modifier=str(request.user.id),

                dept_belong_id=str(getattr(request.user, "dept_id", "") or ""),

            )



        file_engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"

        safe_name = get_valid_filename(file.name or "file")

        try:

            if file_engine == "oss":

                file_url = ali_oss_upload(file, file_name=safe_name)

            elif file_engine == "cos":

                file_url = tencent_cos_upload(file, file_name=safe_name)

            elif file_engine == "minio":

                file_url = minio_upload(file, file_name=safe_name)

            else:

                path = default_storage.save(f"daily_tips/{safe_name}", file)

                file_url = f"{settings.MEDIA_URL}{path}".replace("//", "/")

        except Exception:

            return ErrorResponse(msg="文件上传失败")



        mime_type = guess_mime_type(safe_name, getattr(file, "content_type", "") or "")

        attachment = DailyTipAttachment.objects.create(

            tip=tip,

            file_name=safe_name,

            file_url=file_url,

            file_size=getattr(file, "size", None),

            mime_type=mime_type,

            creator=request.user,

            modifier=str(request.user.id),

            dept_belong_id=str(getattr(request.user, "dept_id", "") or ""),

        )

        display_url = minio_build_url(file_url) if file_engine == "minio" else file_url

        return DetailResponse(

            data={

                "id": attachment.id,

                "tip_id": tip.id,

                "file_name": safe_name,

                "file_url": file_url,

                "url": display_url,

                "file_size": attachment.file_size,

                "mime_type": mime_type,

            },

            msg="上传成功",

        )



    @action(

        detail=False,

        methods=["get"],

        url_path=r"attachments/preview/(?P<attachment_id>[^/.]+)",

    )

    def attachment_preview(self, request, attachment_id=None):

        att = (

            DailyTipAttachment.objects.filter(id=attachment_id, is_deleted=False)

            .select_related("tip")

            .first()

        )

        if not att or not att.tip or att.tip.is_deleted:

            return ErrorResponse(msg="附件不存在", code=404)

        if not _is_daily_tip_manager(request.user) and not tip_visible_to_user(att.tip, request.user):

            return ErrorResponse(msg="无权预览该附件", code=403)

        try:

            url = build_attachment_preview_url(att)

        except Exception:

            return ErrorResponse(msg="生成预览地址失败")

        return DetailResponse(

            data={

                "signed_url": url,

                "file_name": att.file_name,

                "mime_type": att.mime_type,

                "expires_in": 300,

            },

            msg="获取成功",

        )



    @action(

        detail=False,

        methods=["get"],

        url_path=r"attachments/stream/(?P<attachment_id>[^/.]+)",

        permission_classes=[AllowAny],

    )

    def attachment_stream(self, request, attachment_id=None):

        """本地存储模式：带 token 的文件流（供前端预览 fetch）。"""

        token = (request.query_params.get("token") or "").strip()

        if not token:

            raise Http404

        signer = TimestampSigner(salt="daily-tip-attachment-preview")

        try:

            unsigned = signer.unsign(token, max_age=300)

        except (BadSignature, SignatureExpired):

            raise Http404 from None

        if str(unsigned) != str(attachment_id):

            raise Http404



        att = DailyTipAttachment.objects.filter(

            id=attachment_id, is_deleted=False

        ).select_related("tip").first()

        if not att or not att.tip or att.tip.is_deleted:

            raise Http404

        if not tip_visible_to_user(att.tip):

            raise Http404



        file_engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"

        if file_engine == "minio":

            raise Http404



        raw = (att.file_url or "").strip()

        if raw.startswith(("http://", "https://")):

            raise Http404

        media_root = settings.MEDIA_ROOT

        rel = raw

        if rel.startswith(settings.MEDIA_URL):

            rel = rel[len(settings.MEDIA_URL) :]

        rel = rel.lstrip("/").replace("/", os.sep)

        full_path = os.path.join(media_root, rel)

        if not os.path.isfile(full_path):

            raise Http404



        content_type = att.mime_type or mimetypes.guess_type(att.file_name or "")[0] or "application/octet-stream"

        response = FileResponse(open(full_path, "rb"), content_type=content_type)

        response["Content-Disposition"] = f'inline; filename="{att.file_name}"'

        return response



    @action(detail=False, methods=["get"], url_path="duty_calendar", permission_classes=[IsAuthenticated])
    def duty_calendar(self, request):
        """排班日历：按年月返回贴士分类为'领导排班'的排班数据"""
        year = int(request.query_params.get("year", timezone.now().year))
        month = int(request.query_params.get("month", timezone.now().month))
        import calendar

        _, last_day = calendar.monthrange(year, month)
        start = f"{year}-{month:02d}-01"
        end = f"{year}-{month:02d}-{last_day:02d}"

        tips = DailyTip.objects.filter(
            is_deleted=False,
            status="published",
            category__name__in=("领导排班", "值班排班", "排班"),
        ).filter(
            Q(publish_start__isnull=True) | Q(publish_start__lte=end),
            Q(publish_end__isnull=True) | Q(publish_end__gte=start),
        ).select_related("category").order_by("publish_start", "-id")

        schedule = []
        for t in tips:
            schedule.append({
                "id": t.id,
                "date": str(t.publish_start) if t.publish_start else "",
                "title": t.title,
                "summary": t.summary or "",
                "category": t.category.name if t.category else "",
            })
        return DetailResponse(data={"year": year, "month": month, "schedules": schedule}, msg="获取成功")

    def destroy(self, request, *args, **kwargs):

        instance = self.get_object()

        modifier = str(request.user.id)

        dept_belong = str(getattr(request.user, "dept_id", "") or "")

        minio_urls: list[str] = []

        with transaction.atomic():

            instance.is_deleted = True

            instance.save(update_fields=["is_deleted"])

            minio_urls = purge_daily_tip_attachments([instance.id], modifier, dept_belong)

        delete_daily_tip_minio_objects(minio_urls)

        return DetailResponse(data=[], msg="删除成功")



    @action(methods=["delete"], detail=False)

    def multiple_delete(self, request, *args, **kwargs):

        keys = request.data.get("keys", None)

        if not keys:

            return ErrorResponse(msg="未获取到keys字段")

        qs = self.get_queryset().filter(id__in=keys)

        tip_ids = list(qs.values_list("id", flat=True))

        modifier = str(request.user.id)

        dept_belong = str(getattr(request.user, "dept_id", "") or "")

        minio_urls: list[str] = []

        with transaction.atomic():

            qs.update(is_deleted=True)

            minio_urls = purge_daily_tip_attachments(tip_ids, modifier, dept_belong)

        delete_daily_tip_minio_objects(minio_urls)

        return SuccessResponse(data=[], msg="删除成功")


# ═════════════════════════════════════════════════════════════
# 领导值班排班 ViewSet
# ═════════════════════════════════════════════════════════════

_WEEKDAY_NAMES = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


class DutyScheduleViewSet(SoftDeleteViewSet):
    """领导值班排班管理 + 日历视图"""

    queryset = DutySchedule.objects.select_related().all()
    serializer_class = DutyScheduleSerializer
    create_serializer_class = DutyScheduleSerializer
    update_serializer_class = DutyScheduleSerializer
    search_fields = ["leader_name", "leader_title", "remark"]
    ordering_fields = ["duty_date", "sort", "id", "create_datetime"]
    filter_fields = ["duty_type", "time_slot"]

    def get_permissions(self):
        # me/today/calendar 为个人查看类接口，登录即可用，无需按钮权限
        if self.action in ("calendar", "today", "me", "list", "retrieve"):
            return [IsAuthenticated()]
        return [IsAuthenticated(), CustomPermission()]

    def get_queryset(self):
        qs = super().get_queryset()
        duty_type = (self.request.query_params.get("duty_type") or "").strip()
        time_slot = (self.request.query_params.get("time_slot") or "").strip()
        leader_name = (self.request.query_params.get("leader_name") or "").strip()
        date_from = (self.request.query_params.get("duty_date__gte") or "").strip()
        date_to = (self.request.query_params.get("duty_date__lte") or "").strip()
        if duty_type:
            qs = qs.filter(duty_type=duty_type)
        if time_slot:
            qs = qs.filter(time_slot=time_slot)
        if leader_name:
            qs = qs.filter(leader_name__icontains=leader_name)
        if date_from:
            qs = qs.filter(duty_date__gte=date_from)
        if date_to:
            qs = qs.filter(duty_date__lte=date_to)
        return qs

    # ── 日历视图：按月返回 ──

    @swagger_auto_schema(operation_summary="值班日历（按月）")
    @action(detail=False, methods=["get"], url_path="calendar")
    def calendar(self, request):
        """GET /api/duty_schedules/calendar/?year=2026&month=7"""
        try:
            year = int(request.query_params.get("year", date.today().year))
            month = int(request.query_params.get("month", date.today().month))
        except (TypeError, ValueError):
            return ErrorResponse(msg="year / month 须为有效数字")

        month = max(1, min(month, 12))

        # 当月所有排班
        schedules = list(
            DutySchedule.objects.filter(
                duty_date__year=year, duty_date__month=month, is_deleted=False
            ).order_by("duty_date", "sort")
        )

        # 按日期分组
        grouped = defaultdict(list)
        for s in schedules:
            grouped[str(s.duty_date)].append(s)

        # 构建日历数据
        cal = cal_module.Calendar()
        month_days = cal.itermonthdates(year, month)

        days = []
        for d in month_days:
            key = str(d)
            day_schedules = grouped.get(key, [])
            days.append({
                "date": key,
                "day_of_week": _WEEKDAY_NAMES[d.weekday()],
                "is_current_month": d.month == month,
                "is_today": d == date.today(),
                "count": len(day_schedules),
                "schedules": DutyScheduleSerializer(
                    day_schedules, many=True, request=request
                ).data,
            })

        return DetailResponse(data={
            "year": year,
            "month": month,
            "days": days,
            "total": len(schedules),
        }, msg="获取成功")

    # ── 今日值班 ──

    @swagger_auto_schema(operation_summary="今日值班")
    @action(detail=False, methods=["get"], url_path="today")
    def today(self, request):
        """返回今日值班人员列表，供首页卡片使用"""
        today = local_today()
        schedules = DutySchedule.objects.filter(
            duty_date=today, is_deleted=False
        ).order_by("sort")

        return DetailResponse(data={
            "date": str(today),
            "day_of_week": _WEEKDAY_NAMES[today.weekday()],
            "count": schedules.count(),
            "schedules": DutyScheduleSerializer(
                schedules, many=True, request=request
            ).data,
        }, msg="获取成功")

    # ── 批量创建（快速录入整月排班） ──

    @swagger_auto_schema(operation_summary="批量创建排班")
    @action(detail=False, methods=["post"], url_path="bulk_create")
    def bulk_create(self, request):
        """
        批量创建排班记录。
        body: {
            "items": [
                {"duty_date":"2026-07-01","leader_name":"张三",...},
                ...
            ]
        }
        """
        items = request.data.get("items") or []
        if not isinstance(items, list) or not items:
            return ErrorResponse(msg="请提供 items（数组）")

        created = []
        failed = []
        pushed = 0
        for i, item in enumerate(items):
            try:
                ser = DutyScheduleSerializer(data=item, request=request)
                ser.is_valid(raise_exception=True)
                obj = ser.save()
                created.append({"id": obj.id, "duty_date": str(obj.duty_date),
                                "leader_name": obj.leader_name})
                # 关联了系统用户时自动推送值班提醒
                try:
                    if obj.user_id and push_duty_reminder(obj, request):
                        pushed += 1
                except Exception:
                    logger.exception(f"排班自动推送失败 id={obj.id}")
            except Exception as e:
                failed.append({"index": i, "error": str(e), "item": item})

        msg = f"成功创建 {len(created)} 条"
        if pushed:
            msg += f"，已推送 {pushed} 条值班提醒"
        if failed:
            msg += f"，失败 {len(failed)} 条"
        return DetailResponse(data={
            "created": created, "failed": failed, "created_count": len(created),
            "pushed_count": pushed,
        }, msg=msg)

    # ── 值班提醒推送（单条 / 批量） ──

    @swagger_auto_schema(operation_summary="推送单条值班提醒")
    @action(detail=True, methods=["post"], url_path="push")
    def push(self, request, pk=None):
        instance = self.get_object()
        if not instance.user_id:
            return ErrorResponse(msg="该排班未关联系统用户，无法推送")
        if instance.push_status == "pushed":
            return ErrorResponse(msg="该排班已推送过，无需重复推送")
        try:
            ok = push_duty_reminder(instance, request)
        except Exception as e:
            logger.exception(f"值班提醒推送失败 id={instance.id}")
            return ErrorResponse(msg=f"推送失败: {e}")
        return DetailResponse(data={"pushed": ok}, msg="推送成功" if ok else "推送跳过")

    @swagger_auto_schema(operation_summary="批量推送值班提醒")
    @action(detail=False, methods=["post"], url_path="batch_push")
    def batch_push(self, request):
        ids = request.data.get("ids") or []
        if not isinstance(ids, list) or not ids:
            return ErrorResponse(msg="请提供 ids（数组）")
        try:
            ids = [int(x) for x in ids]
        except (TypeError, ValueError):
            return ErrorResponse(msg="ids 必须为数字数组")

        qs = DutySchedule.objects.filter(id__in=ids, is_deleted=False)
        pushed = 0
        skipped = 0
        no_user = 0
        failed = []
        for obj in qs:
            if not obj.user_id:
                no_user += 1
                continue
            if obj.push_status == "pushed":
                skipped += 1
                continue
            try:
                if push_duty_reminder(obj, request):
                    pushed += 1
            except Exception as e:
                failed.append({"id": obj.id, "error": str(e)})
        return DetailResponse(data={
            "pushed": pushed, "skipped": skipped, "no_user": no_user, "failed": failed,
        }, msg=f"推送成功 {pushed} 条，跳过 {skipped} 条，无关联用户 {no_user} 条，失败 {len(failed)} 条")

    # ── 指定日期范围查询 ──

    @swagger_auto_schema(operation_summary="日期范围查询排班")
    @action(detail=False, methods=["get"], url_path="range")
    def date_range(self, request):
        """GET /api/duty_schedules/range/?from=2026-07-01&to=2026-07-31"""
        date_from = (request.query_params.get("from") or "").strip()
        date_to = (request.query_params.get("to") or "").strip()
        if not date_from or not date_to:
            return ErrorResponse(msg="请提供 from 和 to（YYYY-MM-DD）")

        try:
            d_from = date.fromisoformat(date_from)
            d_to = date.fromisoformat(date_to)
        except (ValueError, TypeError):
            return ErrorResponse(msg="日期格式须为 YYYY-MM-DD")

        schedules = DutySchedule.objects.filter(
            duty_date__gte=d_from, duty_date__lte=d_to, is_deleted=False
        ).order_by("duty_date", "sort")

        return DetailResponse(data={
            "from": date_from, "to": date_to,
            "count": schedules.count(),
            "schedules": DutyScheduleSerializer(
                schedules, many=True, request=request
            ).data,
        }, msg="获取成功")

    # ── 我的值班（首页个人推送） ──

    @swagger_auto_schema(operation_summary="我的值班（首页个人推送）")
    @action(detail=False, methods=["get"], url_path="me")
    def my_schedule(self, request):
        """返回当前登录用户的未来值班安排，供首页个人卡片使用"""
        user = request.user
        if not user or not user.is_authenticated:
            return ErrorResponse(msg="请先登录")

        today = local_today()
        # 今天及未来的值班
        schedules = DutySchedule.objects.filter(
            user=user,
            duty_date__gte=today,
            is_deleted=False,
        ).order_by("duty_date", "sort")

        # 最近一次值班
        upcoming = schedules.first()
        # 未来30天内值班次数
        future_end = today + timedelta(days=30)
        count_30d = schedules.filter(duty_date__lte=future_end).count()

        return DetailResponse(data={
            "user": {"id": user.id, "username": user.username, "name": user.name},
            "today": str(today),
            "total_upcoming": schedules.count(),
            "count_30d": count_30d,
            "next_duty": DutyScheduleSerializer(
                upcoming, request=request
            ).data if upcoming else None,
            "upcoming": DutyScheduleSerializer(
                schedules[:30], many=True, request=request
            ).data,
        }, msg="获取成功")

    # ── 值班要求（全局文本，管理员可编辑） ──

    DUTY_REQUIREMENT_KEY = "duty_schedule.requirement"

    @swagger_auto_schema(operation_summary="获取值班要求", methods=["get"])
    @swagger_auto_schema(operation_summary="更新值班要求", methods=["put"])
    @action(detail=False, methods=["get", "put"], url_path="requirement")
    def requirement(self, request):
        """全局值班要求文本。

        GET: 所有登录用户可读；PUT: 管理员更新。
        注意：GET/PUT 必须合并为单一 action，同一 url_path 注册两个 action
        会导致 Django 路由只匹配第一条（GET），PUT 请求报 405。
        """
        if request.method == "GET":
            text = dispatch.get_system_config_values(self.DUTY_REQUIREMENT_KEY) or ""
            return DetailResponse(data={"content": str(text).strip()}, msg="获取成功")

        # PUT：仅管理员可编辑（CustomPermission 已按 dutyReqUpdate 按钮校验）
        content = (request.data.get("content") or "").strip()
        from dvadmin.system.models import SystemConfig
        SystemConfig.objects.update_or_create(
            key=self.DUTY_REQUIREMENT_KEY,
            defaults={"value": content, "title": "值班要求", "status": True},
        )
        dispatch.refresh_system_config()
        return DetailResponse(data={"content": content}, msg="保存成功")

