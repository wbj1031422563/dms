from dvadmin.system.models import Dept
import os

from django.conf import settings
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.utils.text import get_valid_filename
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from drf_yasg.utils import swagger_auto_schema
from itsdangerous import BadSignature, SignatureExpired, TimestampSigner
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated

from application import dispatch
from dvadmin.utils.aliyunoss import ali_oss_upload
from dvadmin.utils.editor_upload import check_editor_upload_size
from dvadmin.utils.json_response import DetailResponse, ErrorResponse, SuccessResponse
from dvadmin.utils.minio_storage import minio_build_url, minio_upload
from dvadmin.utils.pagination import CustomPagination
from dvadmin.utils.soft_delete_viewset import SoftDeleteViewSet
from dvadmin.utils.tencentcos import tencent_cos_upload
from party_committee.models import (
    PartyCommitteeAttachment,
    PartyCommitteeCategory,
    PartyCommitteeItem,
)
from party_committee.serializers import (
    PartyCommitteeAdminDetailSerializer,
    PartyCommitteeAdminListSerializer,
    PartyCommitteeAdminWriteSerializer,
    PartyCommitteeCategorySerializer,
    party_committee_has_readable_body,
    PartyCommitteePublicDetailSerializer,
    PartyCommitteePublicListSerializer,
)
from dvadmin.utils.content_attachment import guess_mime_type
from party_committee.services import (
    PARTY_ATTACHMENT_PREVIEW_SALT,
    batch_publish_items,
    build_party_attachment_preview_url,
    delete_party_committee_minio_objects,
    publish_item,
    purge_party_committee_attachments,
    re_push_item,
    user_can_access_party_attachment,
)


def _published_visible_qs(user=None):
    now = timezone.now()
    qs = (
        PartyCommitteeItem.objects.filter(
            status="published",
            is_deleted=False,
        )
        .filter(Q(expire_at__isnull=True) | Q(expire_at__gt=now))
        .select_related("category")
    )
    if user is None or getattr(user, "is_superuser", False):
        return qs

    # 全员/legacy 默认可见；定向条目仅对目标用户可见
    # 按部门可见：用户所在部门或其任意上级部门被选中即视为可见
    # （选"研究总院"时，其下所有科室人员均可见）
    ancestor_dept_ids = set()
    cur = getattr(user, "dept_id", None)
    while cur:
        ancestor_dept_ids.add(cur)
        cur = Dept.objects.filter(id=cur, status=True).values_list("parent_id", flat=True).first()
    public_q = Q(scope_type__isnull=True) | Q(scope_type=3)
    targeted_user_q = Q(scope_type=0, target_user__id=user.id)
    targeted_dept_q = Q(
        scope_type=2, target_dept__id__in=ancestor_dept_ids
    )
    targeted_combined_q = (
        Q(scope_type=4)
        & (Q(target_user__id=user.id) | Q(target_dept__id__in=ancestor_dept_ids))
    )
    targeted_role_q = Q(
        scope_type=1, target_role__id__in=user.role.values_list("id", flat=True)
    )
    return qs.filter(
        public_q
        | targeted_user_q
        | targeted_dept_q
        | targeted_combined_q
        | targeted_role_q
    ).distinct()


def _filter_items_by_category_param(qs, request):
    raw_id = (request.query_params.get("category_id") or "").strip()
    raw = (request.query_params.get("category") or "").strip()
    if raw_id.isdigit():
        return qs.filter(category_id=int(raw_id))
    if raw.isdigit():
        return qs.filter(category_id=int(raw))
    code = (request.query_params.get("category_code") or "").strip()
    if code:
        return qs.filter(category__code=code)
    name = (request.query_params.get("category_name") or "").strip()
    if name:
        return qs.filter(category__name=name)
    return qs


def _filter_by_datetime_range(qs, request, field_name, start_key, end_key):
    start = request.query_params.get(start_key)
    end = request.query_params.get(end_key)
    if start:
        dt = parse_datetime(start)
        if dt:
            qs = qs.filter(**{f"{field_name}__gte": dt})
    if end:
        dt = parse_datetime(end)
        if dt:
            qs = qs.filter(**{f"{field_name}__lte": dt})
    return qs


def _filter_by_publish_at_range(qs, request, field_name="publish_at"):
    return _filter_by_datetime_range(qs, request, field_name, "publish_at_start", "publish_at_end")


class PartyCommitteePublicViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """全员可读：首页党委区、列表、详情。"""

    permission_classes = [IsAuthenticated]
    pagination_class = CustomPagination
    serializer_class = PartyCommitteePublicDetailSerializer
    lookup_field = "pk"

    def get_queryset(self):
        return _published_visible_qs(self.request.user)

    @swagger_auto_schema(operation_summary="首页党委宣传预览")
    @action(detail=False, methods=["get"], url_path="home")
    def home(self, request):
        try:
            limit = int(request.query_params.get("limit", 50))
        except ValueError:
            limit = 50
        limit = max(1, min(limit, 50))
        qs = (
            _published_visible_qs(request.user)
            .select_related("category")
            .filter(show_on_home=True)
            .order_by("-weight", "-publish_at", "-id")[:limit]
        )
        ser = PartyCommitteePublicListSerializer(qs, many=True, request=request)
        return DetailResponse(data=ser.data, msg="获取成功")

    @swagger_auto_schema(operation_summary="党委宣传列表（分页）")
    @action(detail=False, methods=["get"], url_path="list")
    def item_list(self, request):
        qs = _published_visible_qs(request.user).order_by("-weight", "-publish_at", "-id")
        qs = _filter_items_by_category_param(qs, request)
        title = (request.query_params.get("title") or "").strip()
        if title:
            qs = qs.filter(title__icontains=title)
        qs = _filter_by_publish_at_range(qs, request)
        page = self.paginate_queryset(qs)
        if page is not None:
            ser = PartyCommitteePublicListSerializer(page, many=True, request=request)
            return self.get_paginated_response(ser.data)
        ser = PartyCommitteePublicListSerializer(qs, many=True, request=request)
        return SuccessResponse(data=ser.data, msg="获取成功")

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance)
        return DetailResponse(data=serializer.data, msg="获取成功")

    @action(
        detail=False,
        methods=["get"],
        url_path=r"attachments/preview/(?P<attachment_id>[^/.]+)",
        permission_classes=[IsAuthenticated],
    )
    def attachment_preview(self, request, attachment_id=None):
        att = (
            PartyCommitteeAttachment.objects.filter(id=attachment_id, is_deleted=False)
            .select_related("item")
            .first()
        )
        if not att or not att.item or att.item.is_deleted or att.kind != "download":
            return ErrorResponse(msg="附件不存在", code=404)
        if not user_can_access_party_attachment(request.user, att):
            return ErrorResponse(msg="无权预览该附件", code=403)
        try:
            url = build_party_attachment_preview_url(att)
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
        token = (request.query_params.get("token") or "").strip()
        if not token:
            raise Http404
        signer = TimestampSigner(salt=PARTY_ATTACHMENT_PREVIEW_SALT)
        try:
            unsigned = signer.unsign(token, max_age=300)
        except (BadSignature, SignatureExpired):
            raise Http404 from None
        if str(unsigned) != str(attachment_id):
            raise Http404
        att = (
            PartyCommitteeAttachment.objects.filter(id=attachment_id, is_deleted=False)
            .select_related("item")
            .first()
        )
        if not att or not att.item or att.item.is_deleted or att.kind != "download":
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
        return FileResponse(open(full_path, "rb"), as_attachment=False)


class PartyCommitteeAdminViewSet(SoftDeleteViewSet):
    """党委宣传维护：草稿、发布、下架、归档。"""

    queryset = PartyCommitteeItem.objects.all()
    serializer_class = PartyCommitteeAdminListSerializer
    create_serializer_class = PartyCommitteeAdminWriteSerializer
    update_serializer_class = PartyCommitteeAdminWriteSerializer
    retrieve_serializer_class = PartyCommitteeAdminDetailSerializer

    def get_queryset(self):
        # 与工具软件管理一致：不按创建人硬过滤，可见范围由角色数据权限决定
        qs = PartyCommitteeItem.objects.filter(is_deleted=False)
        status = self.request.query_params.get("status")
        lifecycle = (self.request.query_params.get("lifecycle") or "").strip()
        title = (self.request.query_params.get("title") or "").strip()
        if status:
            qs = qs.filter(status=status)
        if lifecycle in {"active", "expired"}:
            now = timezone.now()
            qs = qs.filter(status="published")
            if lifecycle == "active":
                qs = qs.filter(Q(expire_at__isnull=True) | Q(expire_at__gt=now))
            else:
                qs = qs.filter(expire_at__isnull=False, expire_at__lte=now)
        qs = _filter_items_by_category_param(qs, self.request)
        if title:
            qs = qs.filter(title__icontains=title)
        qs = _filter_by_publish_at_range(qs, self.request)
        qs = _filter_by_datetime_range(
            qs, self.request, "create_datetime", "create_datetime_start", "create_datetime_end"
        )
        qs = qs.select_related("category")
        if self.action == "retrieve":
            qs = qs.prefetch_related("target_user", "target_dept", "target_role")
        if status == "published":
            return qs.order_by("-weight", "-publish_at", "-id")
        if status == "draft":
            return qs.order_by("-create_datetime", "-id")
        if status in {"offline", "archived"}:
            return qs.order_by("-update_datetime", "-id")
        return qs.order_by("-weight", "-update_datetime", "-id")

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        if instance.status == "published":
            allowed = {
                "summary",
                "weight",
                "show_on_home",
                "expire_at",
                "description",
                "category",
                "cover",
            }
            data = {k: v for k, v in request.data.items() if k in allowed}
            if not data:
                return ErrorResponse(
                    msg="已发布条目仅允许修改摘要、分类、权重、首页展示、过期时间、封面图与描述"
                )
            serializer = self.get_serializer(
                instance, data=data, request=request, partial=True
            )
            serializer.is_valid(raise_exception=True)
            self.perform_update(serializer)
            return DetailResponse(data=serializer.data, msg="更新成功")
        if instance.status == "archived":
            return ErrorResponse(msg="已归档条目不可编辑")
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        modifier = str(request.user.id)
        dept_belong = str(getattr(request.user, "dept_id", "") or "")
        minio_urls: list[str] = []
        with transaction.atomic():
            instance.is_deleted = True
            instance.save(update_fields=["is_deleted"])
            minio_urls = purge_party_committee_attachments(
                [instance.id], modifier, dept_belong
            )
        delete_party_committee_minio_objects(minio_urls)
        return DetailResponse(data=[], msg="删除成功")

    @swagger_auto_schema(operation_summary="批量删除")
    @action(methods=["delete"], detail=False)
    def multiple_delete(self, request, *args, **kwargs):
        keys = request.data.get("keys", None)
        if not keys:
            return ErrorResponse(msg="未获取到keys字段")
        qs = self.get_queryset().filter(id__in=keys)
        item_ids = list(qs.values_list("id", flat=True))
        modifier = str(request.user.id)
        dept_belong = str(getattr(request.user, "dept_id", "") or "")
        minio_urls: list[str] = []
        with transaction.atomic():
            qs.update(is_deleted=True)
            minio_urls = purge_party_committee_attachments(
                item_ids, modifier, dept_belong
            )
        delete_party_committee_minio_objects(minio_urls)
        return SuccessResponse(data=[], msg="删除成功")

    @swagger_auto_schema(operation_summary="发布")
    @action(methods=["post"], detail=True, permission_classes=[IsAuthenticated])
    def publish(self, request, pk=None):
        instance = self.get_object()
        if instance.status not in {"draft", "offline"}:
            return ErrorResponse(msg="仅草稿或已下架状态可发布")
        if not (instance.title or "").strip():
            return ErrorResponse(msg="标题不能为空")
        if not party_committee_has_readable_body(instance):
            return ErrorResponse(msg="发布需填写正文、外链或封面图至少其一")

        scope_type = request.data.get("scope_type")
        target_user = request.data.get("target_user")
        target_dept = request.data.get("target_dept")
        target_role = request.data.get("target_role")
        if scope_type is not None:
            instance.scope_type = int(scope_type)
            instance.save(update_fields=["scope_type"])
        if target_user is not None:
            instance.target_user.set(target_user or [])
        if target_dept is not None:
            instance.target_dept.set(target_dept or [])
        if target_role is not None:
            instance.target_role.set(target_role or [])

        try:
            publish_item(instance, request)
        except ValueError as e:
            return ErrorResponse(msg=str(e))
        ser = PartyCommitteeAdminDetailSerializer(instance, request=request)
        return DetailResponse(data=ser.data, msg="发布成功")

    @swagger_auto_schema(operation_summary="批量发布")
    @action(methods=["post"], detail=False, permission_classes=[IsAuthenticated])
    def batch_publish(self, request):
        ids = request.data.get("ids", [])
        if not ids:
            return ErrorResponse(msg="请选择要发布的党委宣传")
        published, failed = batch_publish_items(ids, request)
        return DetailResponse(
            data={"published": published, "failed": failed},
            msg=f"成功发布 {len(published)} 条党委宣传",
        )

    @swagger_auto_schema(operation_summary="补推党委宣传")
    @action(methods=["post"], detail=True, permission_classes=[IsAuthenticated])
    def re_push(self, request, pk=None):
        instance = self.get_object()
        if instance.status != "published":
            return ErrorResponse(msg="仅已发布党委宣传可补推")
        target_data = {
            "scope_type": request.data.get("scope_type"),
            "target_user": request.data.get("target_user", []),
            "target_role": request.data.get("target_role", []),
            "target_dept": request.data.get("target_dept", []),
        }
        try:
            count = re_push_item(instance, request, target_data=target_data)
        except ValueError as e:
            return ErrorResponse(msg=str(e))
        return DetailResponse(msg=f"补推成功，新增 {count} 位接收人")

    @action(methods=["post"], detail=True, permission_classes=[IsAuthenticated])
    def offline(self, request, pk=None):
        instance = self.get_object()
        if instance.status != "published":
            return ErrorResponse(msg="仅已发布状态可下架")
        now = timezone.now()
        instance.status = "offline"
        instance.update_datetime = now
        instance.save(update_fields=["status", "update_datetime"])
        return DetailResponse(msg="下架成功")

    @action(methods=["post"], detail=True, permission_classes=[IsAuthenticated])
    def archive(self, request, pk=None):
        instance = self.get_object()
        if instance.status not in {"published", "offline"}:
            return ErrorResponse(msg="仅已发布或已下架状态可归档")
        now = timezone.now()
        instance.status = "archived"
        instance.update_datetime = now
        instance.save(update_fields=["status", "update_datetime"])
        return DetailResponse(msg="归档成功")

    def _upload_image(self, request, storage_subdir: str, *, editor_media: bool = False):
        file = request.FILES.get("file")
        if not file:
            return ErrorResponse(msg="请上传文件" if editor_media else "请上传图片文件")
        size_err = check_editor_upload_size(file, images_only=not editor_media)
        if size_err:
            return ErrorResponse(msg=size_err)
        item_id = request.data.get("item_id")
        item = None
        if item_id:
            item = PartyCommitteeItem.objects.filter(
                id=item_id, is_deleted=False
            ).first()
            if not item:
                return ErrorResponse(msg="宣传条目不存在或无权限")
        else:
            item = PartyCommitteeItem.objects.create(
                title="",
                summary="",
                content="",
                status="draft",
                creator=request.user,
                modifier=str(request.user.id),
                dept_belong_id=str(getattr(request.user, "dept_id", "") or ""),
            )

        file_engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
        safe_name = get_valid_filename(file.name or ("file" if editor_media else "image"))
        try:
            if file_engine == "oss":
                file_url = ali_oss_upload(file, file_name=safe_name)
            elif file_engine == "cos":
                file_url = tencent_cos_upload(file, file_name=safe_name)
            elif file_engine == "minio":
                file_url = minio_upload(file, file_name=safe_name)
            else:
                path = default_storage.save(f"{storage_subdir}/{safe_name}", file)
                file_url = f"{settings.MEDIA_URL}{path}".replace("//", "/")
        except Exception:
            return ErrorResponse(msg="文件上传失败" if editor_media else "图片上传失败")

        attachment = PartyCommitteeAttachment.objects.create(
            item=item,
            kind="cover" if not editor_media else "editor",
            file_name=safe_name,
            file_url=file_url,
            file_size=getattr(file, "size", None),
            creator=request.user,
            modifier=str(request.user.id),
            dept_belong_id=str(getattr(request.user, "dept_id", "") or ""),
        )
        display_url = minio_build_url(file_url) if file_engine == "minio" else file_url
        return DetailResponse(
            data={
                "id": attachment.id,
                "file_url": file_url,
                "url": display_url,
                "item_id": item.id,
            },
            msg="上传成功",
        )

    @swagger_auto_schema(operation_summary="独立附件上传")
    @action(methods=["post"], detail=False, url_path="upload_attachment")
    def upload_attachment(self, request):
        file = request.FILES.get("file")
        if not file:
            return ErrorResponse(msg="请上传文件")
        item_id = request.data.get("item_id")
        item = None
        if item_id:
            item = PartyCommitteeItem.objects.filter(
                id=item_id, is_deleted=False
            ).first()
            if not item:
                return ErrorResponse(msg="宣传条目不存在或无权限")
        else:
            item = PartyCommitteeItem.objects.create(
                title="",
                summary="",
                content="",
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
                path = default_storage.save(f"party_committee_attachments/{safe_name}", file)
                file_url = f"{settings.MEDIA_URL}{path}".replace("//", "/")
        except Exception:
            return ErrorResponse(msg="文件上传失败")
        mime_type = guess_mime_type(safe_name, getattr(file, "content_type", "") or "")
        attachment = PartyCommitteeAttachment.objects.create(
            item=item,
            kind="download",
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
                "item_id": item.id,
                "file_name": safe_name,
                "file_url": file_url,
                "url": display_url,
                "file_size": attachment.file_size,
                "mime_type": mime_type,
            },
            msg="上传成功",
        )

    @action(methods=["post"], detail=False, permission_classes=[IsAuthenticated])
    def upload_editor_image(self, request):
        return self._upload_image(request, "party_committee_editor", editor_media=True)

    @swagger_auto_schema(operation_summary="封面图上传")
    @action(methods=["post"], detail=False, permission_classes=[IsAuthenticated])
    def upload_cover_image(self, request):
        return self._upload_image(request, "party_committee_cover")


class PartyCommitteeCategoryViewSet(SoftDeleteViewSet):
    """党委宣传分类维护。"""

    queryset = PartyCommitteeCategory.objects.all()
    serializer_class = PartyCommitteeCategorySerializer
    create_serializer_class = PartyCommitteeCategorySerializer
    update_serializer_class = PartyCommitteeCategorySerializer

    def get_queryset(self):
        qs = PartyCommitteeCategory.objects.filter(is_deleted=False)
        keyword = (self.request.query_params.get("keyword") or "").strip()
        if keyword:
            qs = qs.filter(Q(name__icontains=keyword) | Q(code__icontains=keyword))
        return qs.order_by("sort", "id")
