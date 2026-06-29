# -*- coding: utf-8 -*-

import mimetypes

import os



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

from daily_tips.models import DailyTip, DailyTipAttachment, DailyTipCategory

from daily_tips.serializers import (

    DailyTipCategorySerializer,

    DailyTipDetailSerializer,

    DailyTipHomeSerializer,

    DailyTipListSerializer,

    DailyTipWriteSerializer,

)

from daily_tips.validators import local_today

from daily_tips.services import (

    build_attachment_preview_url,

    delete_daily_tip_minio_objects,

    get_default_category,

    guess_mime_type,

    public_list_ordering,

    published_visible_qs,

    purge_daily_tip_attachments,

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

        start = today - timezone.timedelta(days=7)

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

        if self.action in ("publish", "offline", "upload_attachment", "upload_editor_image"):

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



        qs = published_visible_qs()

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

            if not tip_visible_to_user(instance):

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

        qs = published_visible_qs().filter(show_on_home=True)

        tips = list(public_list_ordering(qs)[:limit])

        for t in tips:

            if t.summary and len(t.summary) > 50:

                t.summary = t.summary[:50] + "…"

        ser = DailyTipHomeSerializer(tips, many=True, request=request)

        return DetailResponse(data=ser.data, msg="获取成功")



    @action(methods=["post"], detail=True, permission_classes=[IsAuthenticated, CustomPermission])

    def publish(self, request, pk=None):

        instance = self.get_object()

        if instance.status not in {"draft", "offline"}:

            return ErrorResponse(msg="仅草稿或已下架状态可发布")

        if not (instance.title or "").strip():

            return ErrorResponse(msg="标题不能为空")

        if not (instance.summary or "").strip() and not (instance.content or "").strip():

            return ErrorResponse(msg="摘要与正文至少填写一项")

        instance.status = "published"

        if not instance.publish_start:

            instance.publish_start = local_today()

        instance.save(update_fields=["status", "publish_start"])

        ser = DailyTipDetailSerializer(instance, request=request)

        return DetailResponse(data=ser.data, msg="发布成功")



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

        if not _is_daily_tip_manager(request.user) and not tip_visible_to_user(att.tip):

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


