import os
import time

from django.core.cache import cache
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.utils.text import get_valid_filename
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from drf_yasg.utils import swagger_auto_schema
from itsdangerous import BadSignature, SignatureExpired, TimestampSigner
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated

from application import dispatch
from django.conf import settings
from dvadmin.utils.editor_upload import check_editor_upload_size
from dvadmin.utils.json_response import DetailResponse, ErrorResponse, SuccessResponse
from dvadmin.utils.aliyunoss import ali_oss_upload
from dvadmin.utils.minio_storage import minio_upload, minio_build_url
from dvadmin.utils.soft_delete_viewset import SoftDeleteViewSet
from dvadmin.utils.tencentcos import tencent_cos_upload
from inform_notic.models import (
    Notice,
    NoticeAttachment,
    NoticeAuditLog,
    NoticeCategory,
    NoticeRecipient,
)
from inform_notic.serializers import (
    InboxListSerializer,
    NoticeAuditLogSerializer,
    NoticeCategorySerializer,
    NoticeCreateUpdateSerializer,
    NoticeDetailSerializer,
    NoticeListSerializer,
)
from dvadmin.utils.content_attachment import guess_mime_type
from inform_notic.services import (
    NOTICE_ATTACHMENT_PREVIEW_SALT,
    batch_publish_notices,
    build_notice_attachment_preview_url,
    delete_notice_minio_objects,
    publish_notice,
    purge_notice_attachments,
    re_push_notice,
    revoke_notice,
    user_can_access_notice_attachment,
)


class NoticeViewSet(SoftDeleteViewSet):
    """通知管理（发布者视角）"""

    queryset = Notice.objects.all()
    serializer_class = NoticeListSerializer
    create_serializer_class = NoticeCreateUpdateSerializer
    update_serializer_class = NoticeCreateUpdateSerializer
    retrieve_serializer_class = NoticeDetailSerializer

    def get_queryset(self):
        qs = Notice.objects.filter(creator=self.request.user)
        status = self.request.query_params.get("status")
        title = (self.request.query_params.get("title") or "").strip()
        publish_at_start = self.request.query_params.get("publish_at_start")
        publish_at_end = self.request.query_params.get("publish_at_end")
        create_datetime_start = self.request.query_params.get("create_datetime_start")
        create_datetime_end = self.request.query_params.get("create_datetime_end")

        if status:
            qs = qs.filter(status=status)
        if title:
            qs = qs.filter(title__icontains=title)
        if publish_at_start:
            dt = parse_datetime(publish_at_start)
            if dt:
                qs = qs.filter(publish_at__gte=dt)
        if publish_at_end:
            dt = parse_datetime(publish_at_end)
            if dt:
                qs = qs.filter(publish_at__lte=dt)
        if create_datetime_start:
            dt = parse_datetime(create_datetime_start)
            if dt:
                qs = qs.filter(create_datetime__gte=dt)
        if create_datetime_end:
            dt = parse_datetime(create_datetime_end)
            if dt:
                qs = qs.filter(create_datetime__lte=dt)

        if status == "published":
            qs = qs.order_by("-publish_at", "-id")
        elif status == "draft":
            qs = qs.order_by("-create_datetime", "-id")
        elif status in {"revoked", "archived"}:
            qs = qs.order_by("-update_datetime", "-id")
        if self.action == "retrieve":
            qs = qs.prefetch_related(
                "attachments",
                "target_user",
                "target_dept",
                "target_role",
            ).select_related("category")
        else:
            # 列表页 category_name 依赖 category 外键，必须 select_related 避免 N+1
            qs = qs.select_related("category")
        return qs

    def perform_create(self, serializer):
        super().perform_create(serializer)
        NoticeAuditLog.objects.create(
            notice=serializer.instance,
            action="create",
            operator=self.request.user,
            detail="创建草稿",
            creator=self.request.user,
            modifier=str(self.request.user.id),
        )

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.status not in {"draft", "revoked"}:
            return ErrorResponse(msg="仅草稿或已撤回状态可编辑")
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        modifier = str(request.user.id)
        dept_belong = str(getattr(request.user, "dept_id", "") or "")
        minio_urls: list[str] = []
        with transaction.atomic():
            NoticeAuditLog.objects.create(
                notice=instance,
                action="delete",
                operator=request.user,
                detail="软删除通知",
                creator=request.user,
                modifier=modifier,
            )
            instance.is_deleted = True
            instance.save(update_fields=["is_deleted"])
            NoticeRecipient.objects.filter(notice=instance, is_deleted=False).update(
                is_deleted=True,
                modifier=modifier,
                dept_belong_id=dept_belong,
            )
            minio_urls = purge_notice_attachments([instance.id], modifier, dept_belong)
        delete_notice_minio_objects(minio_urls)
        cache.set("last_db_change_time", time.time(), timeout=None)
        return DetailResponse(data=[], msg="删除成功")

    @swagger_auto_schema(operation_summary="批量删除")
    @action(methods=["delete"], detail=False)
    def multiple_delete(self, request, *args, **kwargs):
        keys = request.data.get("keys", None)
        if not keys:
            return ErrorResponse(msg="未获取到keys字段")
        qs = self.get_queryset().filter(id__in=keys)
        notice_ids = list(qs.values_list("id", flat=True))
        modifier = str(request.user.id)
        dept_belong = str(getattr(request.user, "dept_id", "") or "")
        minio_urls: list[str] = []
        with transaction.atomic():
            notices_list = list(qs)
            NoticeAuditLog.objects.bulk_create([
                NoticeAuditLog(
                    notice=n,
                    action="delete",
                    operator=request.user,
                    detail="批量软删除",
                    creator=request.user,
                    modifier=modifier,
                )
                for n in notices_list
            ])
            qs.update(is_deleted=True)
            NoticeRecipient.objects.filter(
                notice_id__in=notice_ids, is_deleted=False
            ).update(
                is_deleted=True,
                modifier=modifier,
                dept_belong_id=dept_belong,
            )
            minio_urls = purge_notice_attachments(notice_ids, modifier, dept_belong)
        delete_notice_minio_objects(minio_urls)
        cache.set("last_db_change_time", time.time(), timeout=None)
        return SuccessResponse(data=[], msg="删除成功")

    @action(methods=["post"], detail=True, permission_classes=[IsAuthenticated])
    def publish(self, request, pk=None):
        instance = self.get_object()
        if instance.status not in {"draft", "revoked"}:
            return ErrorResponse(msg="仅草稿或已撤回状态可发布")
        try:
            publish_notice(instance, request)
        except ValueError as e:
            return ErrorResponse(msg=str(e))
        return DetailResponse(msg="发布成功")

    @swagger_auto_schema(operation_summary="批量发布")
    @action(methods=["post"], detail=False, permission_classes=[IsAuthenticated])
    def batch_publish(self, request):
        ids = request.data.get("ids", [])
        if not ids:
            return ErrorResponse(msg="请选择要发布的通知")
        published, failed = batch_publish_notices(ids, request)
        return DetailResponse(
            data={"published": published, "failed": failed},
            msg=f"成功发布 {len(published)} 条通知",
        )

    @swagger_auto_schema(operation_summary="补推通知")
    @action(methods=["post"], detail=True, permission_classes=[IsAuthenticated])
    def re_push(self, request, pk=None):
        instance = self.get_object()
        if instance.status != "published":
            return ErrorResponse(msg="仅已发布通知可补推")
        target_data = {
            "scope_type": request.data.get("scope_type"),
            "target_user": request.data.get("target_user", []),
            "target_role": request.data.get("target_role", []),
            "target_dept": request.data.get("target_dept", []),
        }
        try:
            count = re_push_notice(instance, request, target_data=target_data)
        except ValueError as e:
            return ErrorResponse(msg=str(e))
        return DetailResponse(msg=f"补推成功，新增 {count} 位接收人")

    @action(methods=["post"], detail=False, permission_classes=[IsAuthenticated])
    def upload_editor_image(self, request):
        file = request.FILES.get("file")
        if not file:
            return ErrorResponse(msg="请上传文件")
        size_err = check_editor_upload_size(file)
        if size_err:
            return ErrorResponse(msg=size_err)
        notice_id = request.data.get("notice_id")
        notice = None
        if notice_id:
            notice = Notice.objects.filter(id=notice_id, creator=request.user).first()
            if not notice:
                return ErrorResponse(msg="通知不存在或无权限")
        else:
            notice = Notice.objects.create(
                title="",
                content="",
                notice_type="normal",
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
                path = default_storage.save(f"notice_editor/{safe_name}", file)
                file_url = f"{settings.MEDIA_URL}{path}".replace("//", "/")
        except Exception:
            return ErrorResponse(msg="文件上传失败")

        attachment = NoticeAttachment.objects.create(
            notice=notice,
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
            data={"id": attachment.id, "url": display_url, "notice_id": notice.id},
            msg="上传成功",
        )

    @swagger_auto_schema(operation_summary="独立附件上传")
    @action(methods=["post"], detail=False, url_path="upload_attachment")
    def upload_attachment(self, request):
        file = request.FILES.get("file")
        if not file:
            return ErrorResponse(msg="请上传文件")
        notice_id = request.data.get("notice_id")
        notice = None
        if notice_id:
            notice = Notice.objects.filter(
                id=notice_id, creator=request.user, is_deleted=False
            ).first()
            if not notice:
                return ErrorResponse(msg="通知不存在或无权限")
        else:
            notice = Notice.objects.create(
                title="",
                content="",
                notice_type="normal",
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
                path = default_storage.save(
                    f"notice_attachments/{safe_name}", file
                )
                file_url = f"{settings.MEDIA_URL}{path}".replace("//", "/")
        except Exception:
            return ErrorResponse(msg="文件上传失败")

        mime_type = guess_mime_type(safe_name, getattr(file, "content_type", "") or "")
        attachment = NoticeAttachment.objects.create(
            notice=notice,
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
                "notice_id": notice.id,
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
        permission_classes=[IsAuthenticated],
    )
    def attachment_preview(self, request, attachment_id=None):
        att = (
            NoticeAttachment.objects.filter(id=attachment_id, is_deleted=False)
            .select_related("notice")
            .first()
        )
        if (
            not att
            or not att.notice
            or att.notice.is_deleted
            or att.kind != "download"
        ):
            return ErrorResponse(msg="附件不存在", code=404)
        if not user_can_access_notice_attachment(request.user, att):
            return ErrorResponse(msg="无权预览该附件", code=403)
        try:
            url = build_notice_attachment_preview_url(att)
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
        signer = TimestampSigner(salt=NOTICE_ATTACHMENT_PREVIEW_SALT)
        try:
            unsigned = signer.unsign(token, max_age=300)
        except (BadSignature, SignatureExpired):
            raise Http404 from None
        if str(unsigned) != str(attachment_id):
            raise Http404

        att = (
            NoticeAttachment.objects.filter(id=attachment_id, is_deleted=False)
            .select_related("notice")
            .first()
        )
        if (
            not att
            or not att.notice
            or att.notice.is_deleted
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

    @action(methods=["post"], detail=True, permission_classes=[IsAuthenticated])
    def revoke(self, request, pk=None):
        instance = self.get_object()
        if instance.status != "published":
            return ErrorResponse(msg="仅已发布状态可撤回")
        revoke_notice(instance, request)
        return DetailResponse(msg="撤回成功")

    @action(methods=["post"], detail=True, permission_classes=[IsAuthenticated])
    def archive(self, request, pk=None):
        instance = self.get_object()
        if instance.status not in {"published", "revoked"}:
            return ErrorResponse(msg="仅已发布或已撤回状态可归档")
        now = timezone.now()
        instance.status = "archived"
        instance.update_datetime = now
        instance.save(update_fields=["status", "update_datetime"])
        NoticeAuditLog.objects.create(
            notice=instance,
            action="archive",
            operator=request.user,
            detail="归档通知",
            creator=request.user,
            modifier=str(request.user.id),
        )
        cache.set("last_db_change_time", time.time(), timeout=None)
        return DetailResponse(msg="归档成功")

    @action(methods=["get"], detail=True, permission_classes=[IsAuthenticated])
    def read_stats(self, request, pk=None):
        instance = self.get_object()
        result = NoticeRecipient.objects.filter(notice=instance).aggregate(
            total=Count("id"),
            read=Count("id", filter=Q(read_status="read")),
        )
        total = result["total"]
        read = result["read"]
        return DetailResponse(
            data={
                "total": total,
                "read": read,
                "unread": total - read,
            }
        )


class InboxViewSet(SoftDeleteViewSet):
    """通知中心（接收者视角）"""

    permission_classes = [IsAuthenticated]
    # 仅按 recipient 与 get_queryset 过滤，不使用菜单数据权限（避免 dept_belong_id 与 MenuButton 绑定导致列表为空）
    extra_filter_class = []

    queryset = NoticeRecipient.objects.all()
    serializer_class = InboxListSerializer

    def get_queryset(self):
        qs = (
            NoticeRecipient.objects.filter(
                recipient=self.request.user,
                notice__status="published",
            )
            .select_related("notice", "notice__creator")
            .prefetch_related("notice__attachments")
            .order_by("-notice__publish_at", "-id")
        )
        rs = self.request.query_params.get("read_status")
        title = (self.request.query_params.get("title") or "").strip()
        publish_at_start = self.request.query_params.get("publish_at_start")
        publish_at_end = self.request.query_params.get("publish_at_end")
        if rs:
            qs = qs.filter(read_status=rs)
        nt = self.request.query_params.get("notice_type")
        if nt:
            qs = qs.filter(notice__notice_type=nt)
        if title:
            qs = qs.filter(notice__title__icontains=title)
        if publish_at_start:
            dt = parse_datetime(publish_at_start)
            if dt:
                qs = qs.filter(notice__publish_at__gte=dt)
        if publish_at_end:
            dt = parse_datetime(publish_at_end)
            if dt:
                qs = qs.filter(notice__publish_at__lte=dt)
        return qs

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.read_status == "unread":
            instance.read_status = "read"
            instance.read_at = timezone.now()
            instance.save(update_fields=["read_status", "read_at"])
        serializer = NoticeDetailSerializer(
            instance.notice, context=self.get_serializer_context()
        )
        return DetailResponse(data=serializer.data, msg="获取成功")

    def destroy(self, request, *args, **kwargs):
        return ErrorResponse(msg="不支持删除收件箱记录")

    @swagger_auto_schema(operation_summary="批量删除")
    @action(methods=["delete"], detail=False)
    def multiple_delete(self, request, *args, **kwargs):
        return ErrorResponse(msg="不支持批量删除收件箱记录")

    @action(
        detail=False,
        methods=["get"],
        url_path=r"attachments/preview/(?P<attachment_id>[^/.]+)",
        permission_classes=[IsAuthenticated],
    )
    def attachment_preview(self, request, attachment_id=None):
        att = (
            NoticeAttachment.objects.filter(id=attachment_id, is_deleted=False)
            .select_related("notice")
            .first()
        )
        if (
            not att
            or not att.notice
            or att.notice.is_deleted
            or att.kind != "download"
        ):
            return ErrorResponse(msg="附件不存在", code=404)
        if not user_can_access_notice_attachment(request.user, att):
            return ErrorResponse(msg="无权预览该附件", code=403)
        try:
            url = build_notice_attachment_preview_url(att)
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

    @action(methods=["get"], detail=False)
    def unread_count(self, request):
        count = NoticeRecipient.objects.filter(
            recipient=request.user,
            read_status="unread",
            notice__status="published",
        ).count()
        return DetailResponse(data={"count": count})

    @action(methods=["get"], detail=False, url_path="find_by_notice")
    def find_by_notice(self, request):
        """根据 notice_id 查找当前用户的收件人行并返回详情（同时标记已读）"""
        notice_id = request.query_params.get("notice_id")
        if not notice_id:
            return ErrorResponse(msg="缺少 notice_id 参数")
        recipient = NoticeRecipient.objects.filter(
            notice_id=notice_id,
            recipient=request.user,
            notice__status="published",
        ).select_related("notice").first()
        if not recipient:
            return ErrorResponse(msg="未找到该通知，可能已撤回或您不在接收范围内")
        if recipient.read_status == "unread":
            recipient.read_status = "read"
            recipient.read_at = timezone.now()
            recipient.save(update_fields=["read_status", "read_at"])
        serializer = NoticeDetailSerializer(
            recipient.notice, context=self.get_serializer_context()
        )
        return DetailResponse(data=serializer.data, msg="获取成功")


class NoticeCategoryViewSet(SoftDeleteViewSet):
    queryset = NoticeCategory.objects.all()
    serializer_class = NoticeCategorySerializer
    create_serializer_class = NoticeCategorySerializer
    update_serializer_class = NoticeCategorySerializer

    def get_queryset(self):
        qs = NoticeCategory.objects.all()
        keyword = (self.request.query_params.get("keyword") or "").strip()
        if keyword:
            qs = qs.filter(Q(name__icontains=keyword) | Q(code__icontains=keyword))
        return qs.order_by("sort", "id")


class NoticeAuditLogViewSet(SoftDeleteViewSet):
    """通知审计日志（仅展示当前用户创建的通知相关日志，超管可查看全部）"""

    permission_classes = [IsAuthenticated]
    queryset = NoticeAuditLog.objects.all().select_related("notice", "operator")
    serializer_class = NoticeAuditLogSerializer
    create_serializer_class = NoticeAuditLogSerializer
    update_serializer_class = NoticeAuditLogSerializer

    def get_queryset(self):
        qs = NoticeAuditLog.objects.select_related("notice", "operator").all()
        user = self.request.user
        if not getattr(user, "is_superuser", False):
            qs = qs.filter(
                Q(operator=user) | Q(notice__creator=user)
            )
        return qs.order_by("-create_datetime")
