import os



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

from django.conf import settings

from dvadmin.utils.aliyunoss import ali_oss_upload

from dvadmin.utils.json_response import DetailResponse, ErrorResponse, SuccessResponse

from dvadmin.utils.minio_storage import minio_upload, minio_build_url

from dvadmin.utils.pagination import CustomPagination
from dvadmin.utils.home_pagination import HomePageNumberPagination

from dvadmin.utils.editor_upload import check_editor_upload_size

from dvadmin.utils.soft_delete_viewset import SoftDeleteViewSet

from dvadmin.utils.tencentcos import tencent_cos_upload

from dvadmin.system.models import Dept, Users
from inform_bulletin.models import BulletinAttachment, BulletinCategory, BulletinItem

from dvadmin.utils.content_attachment import guess_mime_type

from inform_bulletin.services import (

    BULLETIN_ATTACHMENT_PREVIEW_SALT,

    build_bulletin_attachment_preview_url,

    delete_bulletin_minio_objects,

    purge_bulletin_attachments,

    user_can_access_bulletin_attachment,

)

from inform_bulletin.serializers import (

    BulletinAdminDetailSerializer,

    BulletinAdminListSerializer,

    BulletinAdminWriteSerializer,

    BulletinCategorySerializer,

    bulletin_has_readable_body,

    BulletinPublicDetailSerializer,

    BulletinPublicListSerializer,

)





def _collect_children_dept_ids(parent_ids):
    """递归收集所有子部门ID"""
    collected = set(parent_ids)
    current = list(parent_ids)
    while current:
        children = Dept.objects.filter(parent_id__in=current, status=True).values_list('id', flat=True)
        children = list(children)
        if not children:
            break
        collected.update(children)
        current = children
    return collected


def _resolve_bulletin_target_user_ids(instance):
    """根据宣传栏的 scope_type 和目标范围解析出所有可见用户ID"""
    scope = getattr(instance, 'scope_type', 2)
    if scope == 2:  # 全员
        return None
    user_ids = set()
    if scope in (0, 3):
        user_ids.update(instance.target_user.values_list('id', flat=True))
    if scope in (1, 3):
        dept_ids = list(instance.target_dept.values_list('id', flat=True))
        if dept_ids:
            all_dept_ids = _collect_children_dept_ids(dept_ids)
            user_ids.update(Users.objects.filter(dept_id__in=all_dept_ids).values_list('id', flat=True))
    return user_ids


def _visible_for_user_qs(user):
    """按接收范围过滤可见宣传栏。

    scope_type: 0 指定用户 / 1 按部门 / 2 全员 / 3 指定用户+部门。
    按部门可见时：用户所在部门或其任意上级部门被选中即视为可见。
    """
    qs = _published_visible_qs()
    if not user or not user.is_authenticated or getattr(user, "is_superuser", False):
        return qs

    # 用户部门祖先链
    ancestor_ids = set()
    cur = getattr(user, "dept_id", None)
    while cur:
        ancestor_ids.add(cur)
        cur = Dept.objects.filter(id=cur, status=True).values_list("parent_id", flat=True).first()

    q = Q(scope_type__isnull=True) | Q(scope_type=2)  # legacy / 全员
    q |= Q(scope_type=0, target_user__id=user.id)  # 指定用户
    q |= Q(scope_type=1, target_dept__id__in=ancestor_ids)  # 按部门
    q |= Q(scope_type=3, target_user__id=user.id) | Q(scope_type=3, target_dept__id__in=ancestor_ids)  # 组合
    return qs.filter(q).distinct()


def _published_visible_qs():

    now = timezone.now()

    return (

        BulletinItem.objects.filter(

            status="published",

            is_deleted=False,

        )

        .filter(Q(expire_at__isnull=True) | Q(expire_at__gt=now))

        .select_related("category")

    )





def _filter_bulletins_by_category_param(qs, request):

    """查询参数 category 或 category_id：分类主键；category_code：分类编码。"""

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





class BulletinPublicViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):

    """

    全员可读业务接口（需登录）：首页跑马灯、列表、详情。

    """



    permission_classes = [IsAuthenticated]

    pagination_class = CustomPagination

    serializer_class = BulletinPublicDetailSerializer

    lookup_field = "pk"



    def get_queryset(self):
        return _visible_for_user_qs(self.request.user)
    @swagger_auto_schema(operation_summary="首页跑马灯")

    @action(detail=False, methods=["get"], url_path="home")

    def home(self, request):

        try:

            limit = int(request.query_params.get("limit", 50))

        except ValueError:

            limit = 50

        limit = max(1, min(limit, 50))

        qs = (

            _visible_for_user_qs(request.user)
            .select_related("category")

            .filter(show_on_home=True)

            .order_by("-weight", "-publish_at", "-id")

        )

        pagination = None
        if "page" in request.query_params:
            pagination = HomePageNumberPagination()
            pagination.page_size = limit
            items = pagination.paginate_queryset(qs, request, view=self)
        else:
            items = qs[:limit]

        ser = BulletinPublicListSerializer(items, many=True, request=request)

        if pagination is not None:
            return pagination.get_paginated_response(ser.data)

        return DetailResponse(data=ser.data, msg="获取成功")



    @swagger_auto_schema(operation_summary="宣传栏列表（分页）")

    @action(detail=False, methods=["get"], url_path="list")

    def bulletin_list(self, request):

        qs = _visible_for_user_qs(request.user).order_by("-weight", "-publish_at", "-id")

        qs = _filter_bulletins_by_category_param(qs, request)

        title = (request.query_params.get("title") or "").strip()

        if title:

            qs = qs.filter(title__icontains=title)

        qs = _filter_by_publish_at_range(qs, request)

        page = self.paginate_queryset(qs)

        if page is not None:

            ser = BulletinPublicListSerializer(page, many=True, request=request)

            return self.get_paginated_response(ser.data)

        ser = BulletinPublicListSerializer(qs, many=True, request=request)

        return SuccessResponse(data=ser.data, msg="获取成功")



    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        # 定向宣传：非目标用户不可见（超管除外）
        if not getattr(request.user, "is_superuser", False):
            visible_ids = _resolve_bulletin_target_user_ids(instance)
            if visible_ids is not None and request.user.id not in visible_ids:
                raise Http404("宣传不存在或不可见")
        serializer = self.get_serializer(instance)

        return DetailResponse(data=serializer.data, msg="获取成功")



    @action(

        detail=False,

        methods=["get"],

        url_path=r"attachments/preview/(?P<attachment_id>[^/.]+)",

    )

    def attachment_preview(self, request, attachment_id=None):

        att = (

            BulletinAttachment.objects.filter(id=attachment_id, is_deleted=False)

            .select_related("bulletin")

            .first()

        )

        if not att or not att.bulletin or att.bulletin.is_deleted or att.kind != "download":

            return ErrorResponse(msg="附件不存在", code=404)

        if not user_can_access_bulletin_attachment(request.user, att):

            return ErrorResponse(msg="无权预览该附件", code=403)

        try:

            url = build_bulletin_attachment_preview_url(att)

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

        signer = TimestampSigner(salt=BULLETIN_ATTACHMENT_PREVIEW_SALT)

        try:

            unsigned = signer.unsign(token, max_age=300)

        except (BadSignature, SignatureExpired):

            raise Http404 from None

        if str(unsigned) != str(attachment_id):

            raise Http404

        att = (

            BulletinAttachment.objects.filter(id=attachment_id, is_deleted=False)

            .select_related("bulletin")

            .first()

        )

        if (

            not att

            or not att.bulletin

            or att.bulletin.is_deleted

            or att.kind != "download"

        ):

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





class BulletinAdminViewSet(SoftDeleteViewSet):

    """宣传栏维护（编辑端）：草稿、发布、下架、归档。"""



    queryset = BulletinItem.objects.all()

    serializer_class = BulletinAdminListSerializer

    create_serializer_class = BulletinAdminWriteSerializer

    update_serializer_class = BulletinAdminWriteSerializer

    retrieve_serializer_class = BulletinAdminDetailSerializer



    def get_queryset(self):

        # 与工具软件管理一致：不按创建人硬过滤，可见范围由角色数据权限决定

        qs = BulletinItem.objects.filter(is_deleted=False)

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

        qs = _filter_bulletins_by_category_param(qs, self.request)

        if title:

            qs = qs.filter(title__icontains=title)

        qs = _filter_by_publish_at_range(qs, self.request)

        qs = _filter_by_datetime_range(

            qs, self.request, "create_datetime", "create_datetime_start", "create_datetime_end"

        )

        qs = qs.select_related("category")

        if status == "published":

            return qs.order_by("-weight", "-publish_at", "-id")

        if status == "draft":

            return qs.order_by("-create_datetime", "-id")

        if status in {"offline", "archived"}:

            return qs.order_by("-update_datetime", "-id")

        return qs.order_by("-weight", "-update_datetime", "-id")



    def perform_create(self, serializer):

        super().perform_create(serializer)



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

            data = (

                {k: v for k, v in request.data.items() if k in allowed}

                if not partial

                else {k: v for k, v in request.data.items() if k in allowed}

            )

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

            minio_urls = purge_bulletin_attachments(

                [instance.id], modifier, dept_belong

            )

        delete_bulletin_minio_objects(minio_urls)

        return DetailResponse(data=[], msg="删除成功")



    @swagger_auto_schema(operation_summary="批量删除")

    @action(methods=["delete"], detail=False)

    def multiple_delete(self, request, *args, **kwargs):

        keys = request.data.get("keys", None)

        if not keys:

            return ErrorResponse(msg="未获取到keys字段")

        qs = self.get_queryset().filter(id__in=keys)

        bulletin_ids = list(qs.values_list("id", flat=True))

        modifier = str(request.user.id)

        dept_belong = str(getattr(request.user, "dept_id", "") or "")

        minio_urls: list[str] = []

        with transaction.atomic():

            qs.update(is_deleted=True)

            minio_urls = purge_bulletin_attachments(

                bulletin_ids, modifier, dept_belong

            )

        delete_bulletin_minio_objects(minio_urls)

        return SuccessResponse(data=[], msg="删除成功")



    @action(methods=["post"], detail=True, permission_classes=[IsAuthenticated])

    def publish(self, request, pk=None):

        instance = self.get_object()

        if instance.status not in {"draft", "offline"}:

            return ErrorResponse(msg="仅草稿或已下架状态可发布")

        if not (instance.title or "").strip():

            return ErrorResponse(msg="标题不能为空")

        if not bulletin_has_readable_body(instance):

            return ErrorResponse(msg="发布需填写正文、外链或封面图至少其一")

        instance.status = "published"

        instance.publish_at = timezone.now()

        instance.save(update_fields=["status", "publish_at"])

        ser = BulletinAdminDetailSerializer(instance, request=request)

        return DetailResponse(data=ser.data, msg="发布成功")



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



    @action(methods=["post"], detail=False, permission_classes=[IsAuthenticated])

    def upload_editor_image(self, request):

        file = request.FILES.get("file")

        if not file:

            return ErrorResponse(msg="请上传文件")

        size_err = check_editor_upload_size(file)

        if size_err:

            return ErrorResponse(msg=size_err)

        bulletin_id = request.data.get("bulletin_id")

        bulletin = None

        if bulletin_id:

            bulletin = BulletinItem.objects.filter(

                id=bulletin_id, is_deleted=False

            ).first()

            if not bulletin:

                return ErrorResponse(msg="宣传条目不存在或无权限")

        else:

            bulletin = BulletinItem.objects.create(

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

                path = default_storage.save(f"bulletin_editor/{safe_name}", file)

                file_url = f"{settings.MEDIA_URL}{path}".replace("//", "/")

        except Exception:

            return ErrorResponse(msg="文件上传失败")



        attachment = BulletinAttachment.objects.create(

            bulletin=bulletin,

            kind="editor",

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

                "bulletin_id": bulletin.id,

            },

            msg="上传成功",

        )



    @swagger_auto_schema(operation_summary="独立附件上传")

    @action(methods=["post"], detail=False, url_path="upload_attachment")

    def upload_attachment(self, request):

        file = request.FILES.get("file")

        if not file:

            return ErrorResponse(msg="请上传文件")

        bulletin_id = request.data.get("bulletin_id")

        bulletin = None

        if bulletin_id:

            bulletin = BulletinItem.objects.filter(

                id=bulletin_id, is_deleted=False

            ).first()

            if not bulletin:

                return ErrorResponse(msg="宣传条目不存在或无权限")

        else:

            bulletin = BulletinItem.objects.create(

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

                path = default_storage.save(f"bulletin_attachments/{safe_name}", file)

                file_url = f"{settings.MEDIA_URL}{path}".replace("//", "/")

        except Exception:

            return ErrorResponse(msg="文件上传失败")

        mime_type = guess_mime_type(safe_name, getattr(file, "content_type", "") or "")

        attachment = BulletinAttachment.objects.create(

            bulletin=bulletin,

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

                "bulletin_id": bulletin.id,

                "file_name": safe_name,

                "file_url": file_url,

                "url": display_url,

                "file_size": attachment.file_size,

                "mime_type": mime_type,

            },

            msg="上传成功",

        )



    @swagger_auto_schema(operation_summary="封面图上传（写入附件表，删除时可清理 MinIO）")

    @action(methods=["post"], detail=False, permission_classes=[IsAuthenticated])

    def upload_cover_image(self, request):

        """编辑上传封面：走与正文插图相同存储引擎，避免用户手写图片 URL。"""

        file = request.FILES.get("file")

        if not file:

            return ErrorResponse(msg="请上传图片文件")

        size_err = check_editor_upload_size(file, images_only=True)

        if size_err:

            return ErrorResponse(msg=size_err)

        bulletin_id = request.data.get("bulletin_id")

        bulletin = None

        if bulletin_id:

            bulletin = BulletinItem.objects.filter(

                id=bulletin_id, is_deleted=False

            ).first()

            if not bulletin:

                return ErrorResponse(msg="宣传条目不存在或无权限")

        else:

            bulletin = BulletinItem.objects.create(

                title="",

                summary="",

                content="",

                status="draft",

                creator=request.user,

                modifier=str(request.user.id),

                dept_belong_id=str(getattr(request.user, "dept_id", "") or ""),

            )



        file_engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"

        safe_name = get_valid_filename(file.name or "image")

        try:

            if file_engine == "oss":

                file_url = ali_oss_upload(file, file_name=safe_name)

            elif file_engine == "cos":

                file_url = tencent_cos_upload(file, file_name=safe_name)

            elif file_engine == "minio":

                file_url = minio_upload(file, file_name=safe_name)

            else:

                path = default_storage.save(f"bulletin_cover/{safe_name}", file)

                file_url = f"{settings.MEDIA_URL}{path}".replace("//", "/")

        except Exception:

            return ErrorResponse(msg="图片上传失败")



        attachment = BulletinAttachment.objects.create(

            bulletin=bulletin,

            kind="cover",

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

                "bulletin_id": bulletin.id,

            },

            msg="上传成功",

        )





class BulletinCategoryViewSet(SoftDeleteViewSet):

    """宣传栏分类维护。"""



    queryset = BulletinCategory.objects.all()

    serializer_class = BulletinCategorySerializer

    create_serializer_class = BulletinCategorySerializer

    update_serializer_class = BulletinCategorySerializer



    def get_queryset(self):

        qs = BulletinCategory.objects.filter(is_deleted=False)

        keyword = (self.request.query_params.get("keyword") or "").strip()

        if keyword:

            qs = qs.filter(Q(name__icontains=keyword) | Q(code__icontains=keyword))

        return qs.order_by("sort", "id")

