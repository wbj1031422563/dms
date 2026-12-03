"""门户图文投放管理、受众判定与私有图片读取。"""
from datetime import datetime
from io import BytesIO
import mimetypes

from django.db import transaction
from django.db.models import Count, Max, Q
from django.conf import settings
from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework import serializers
from rest_framework.exceptions import MethodNotAllowed
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.views import APIView

from dvadmin.utils.json_response import DetailResponse, ErrorResponse
from dvadmin.utils.permission import has_api_permission
from dvadmin.gallery.models import GalleryImage, MEDIA_TYPE_IMAGE
from dvadmin.gallery.storage import build_gallery_file_url
from inform_notic.models import Notice, NoticeRecipient
from portal.contracts import fingerprint
from portal.models import PortalAuditLog, PortalPage, PortalPromotion, PortalPromotionImage, PortalPromotionReceipt
from portal.navigation import _reference_catalog
from portal.promotion_schema import PromotionConfig, PromotionEventSerializer
from portal.rollout import evaluate_home_rollout
from portal.topics import is_topic_code, topic_pages, visible_topics
from sso_apps.visibility import user_org_ids

MAX_IMAGE_BYTES = 2 * 1024 * 1024


def _now():
    return datetime.now(timezone.get_default_timezone())


def _can_manage(user):
    home_id = PortalPage.objects.filter(code="home").values_list("pk", flat=True).first()
    return home_id is not None and has_api_permission(user, f"/api/portal/pages/{home_id}/", "PUT")


def _page_visible(user, code):
    if code == "home":
        page = PortalPage.objects.filter(code=code, status=1).first()
        return bool(page and evaluate_home_rollout(page, user)["use_engine"])
    return is_topic_code(code) and visible_topics(user).filter(code=code).exists()


def _audience_matches(config, user):
    scope = config.get("scope_type")
    ids = config.get("target_ids", [])
    if scope == 3:
        return True
    if scope == 1:
        return user.role.filter(pk__in=ids).exists()
    return scope == 2 and bool(user_org_ids(user).intersection(ids))


def _eligible(item, user, page, now):
    config = item.published
    if not item.enabled or not item.published_version or page not in config.get("pages", []):
        return False
    for key in ("starts_at", "ends_at"):
        raw = config.get(key)
        if raw:
            try:
                value = parse_datetime(raw)
                if value is None or timezone.is_naive(value):
                    return False
            except (ValueError, TypeError):
                return False
            if (key == "starts_at" and now < value) or (key == "ends_at" and now >= value):
                return False
    return _audience_matches(config, user)


def _period(item, now):
    return timezone.localdate(now).isoformat() if item.published.get("frequency") == "daily" else "once"


def _image_ids(config):
    return {block.get("image_id") for block in config.get("blocks", []) if block.get("kind") == "image" and block.get("image_id")}


def _shared_gallery_images():
    return GalleryImage.objects.filter(
        media_type=MEDIA_TYPE_IMAGE,
        album__status=True,
        album__is_public=True,
        image__isnull=False,
    ).select_related("album")


def _gallery_image_available(image):
    return bool(
        image
        and image.media_type == MEDIA_TYPE_IMAGE
        and image.album_id
        and image.album.status
        and image.album.is_public
        and image.image
    )


def _image_data(image):
    return {
        "id": image.pk,
        "name": image.name,
        "source": "gallery" if image.gallery_image_id else "private",
        "gallery_image_id": image.gallery_image_id,
    }


def _check_images(item, config):
    ids = _image_ids(config)
    images = list(item.images.filter(pk__in=ids).select_related("gallery_image__album"))
    if ids and len(images) != len(ids):
        raise serializers.ValidationError({"blocks": "存在不属于当前投放的图片"})
    if any(image.gallery_image_id and not _gallery_image_available(image.gallery_image) for image in images):
        raise serializers.ValidationError({"blocks": "引用的共享图库图片已下架或不可用"})


def _gallery_signature(image):
    if image is None:
        return None
    return {
        "gallery_image_id": image.pk,
        "updated_at": image.update_datetime.isoformat() if image.update_datetime else None,
        "image_name": getattr(image.image, "name", "") if image.image else "",
        "thumbnail_name": getattr(image.thumbnail, "name", "") if image.thumbnail else "",
        "file_size": image.file_size,
        "mime_type": image.mime_type,
        "width": image.width,
        "height": image.height,
    }


def _gallery_asset_snapshots(item, config):
    ids = _image_ids(config)
    images = item.images.filter(pk__in=ids).select_related("gallery_image")
    return {
        str(image.pk): _gallery_signature(image.gallery_image)
        for image in images
        if image.gallery_image_id and image.gallery_image is not None
    }


def _image_unavailable_reason(item):
    ids = _image_ids(item.published)
    images = list(item.images.filter(pk__in=ids).select_related("gallery_image__album"))
    if len(images) != len(ids):
        return "投放引用的图片记录不存在"
    snapshots = item.published.get("asset_snapshots", {})
    for image in images:
        if not image.gallery_image_id:
            continue
        if not _gallery_image_available(image.gallery_image):
            return "共享图库图片已下架或不可用"
        expected = snapshots.get(str(image.pk))
        if expected and expected != _gallery_signature(image.gallery_image):
            return "共享图库素材版本已变化，请重新选材并发布"
    return None


def _images_available(item):
    return _image_unavailable_reason(item) is None


class PromotionImageLinkSerializer(serializers.Serializer):
    gallery_image_id = serializers.IntegerField(min_value=1)


def _action_options(user):
    options = list(_reference_catalog(user).values())
    options.extend(_notice_action_options())
    return options


def _notice_reference(notice):
    return {
        "kind": "notice",
        "id": notice.pk,
        "name": notice.title,
        "notice_type": notice.notice_type,
    }


def _notice_action_options():
    """管理端只列出已发布公告，运行时仍会按收件人权限重新校验。"""
    return [
        _notice_reference(notice)
        for notice in Notice.objects.filter(
            status="published", is_deleted=False
        ).order_by("-publish_at", "-id")[:200]
    ]


def _visible_notice(notice_id, user):
    query = (
        NoticeRecipient.objects.filter(
            notice_id=notice_id,
            recipient=user,
            is_deleted=False,
            notice__status="published",
            notice__is_deleted=False,
        )
        .select_related("notice")
    )
    publish_at = _now()
    if not settings.USE_TZ:
        publish_at = timezone.make_naive(publish_at)
    return query.filter(notice__publish_at__lte=publish_at).first()


def _resolve_action(action, user):
    if not isinstance(action, dict):
        return None
    kind, item_id = action.get("kind"), action.get("id")
    if not isinstance(item_id, int):
        return None
    if kind == "notice":
        recipient = _visible_notice(item_id, user)
        if recipient is None:
            return None
        reference = _notice_reference(recipient.notice)
        return {
            **reference,
            "label": action.get("label") or reference["name"],
        }
    if kind not in {"topic", "menu", "app"}:
        return None
    references = {"topic": set(), "menu": set(), "app": set()}
    references[kind] = {item_id}
    reference = _reference_catalog(user, references).get((kind, item_id))
    if reference is None:
        return None
    result = {
        "kind": kind,
        "id": item_id,
        "name": reference["name"],
        "label": action.get("label") or reference["name"],
    }
    if kind == "topic":
        result["code"] = reference["code"]
    elif kind == "menu":
        result["path"] = reference["path"]
    else:
        result["app"] = reference["app"]
    return result


def _validate_action(action, user):
    if action is None:
        return
    if action.get("kind") == "notice" and isinstance(action.get("id"), int):
        valid = any(option["id"] == action["id"] for option in _notice_action_options())
    else:
        valid = _resolve_action(action, user) is not None
    if not valid:
        raise serializers.ValidationError({"action": "点击动作引用已失效、未发布或无权配置"})


def _version(item):
    return fingerprint([item.draft, item.published_version, item.enabled])


def _receipt_metrics(promotion_id):
    metrics = PortalPromotionReceipt.objects.filter(promotion_id=promotion_id).aggregate(
        displayed=Count("id"),
        dismissed=Count("id", filter=Q(dismissed_at__isnull=False)),
        last_displayed_at=Max("displayed_at"),
    )
    return {
        "displayed": metrics["displayed"] or 0,
        "dismissed": metrics["dismissed"] or 0,
        "last_displayed_at": metrics["last_displayed_at"],
    }


def _runtime_status(item):
    if item.published_version <= 0:
        return {"code": "draft", "label": "未发布", "reason": "尚未生成正式版本"}
    if not item.enabled:
        return {"code": "disabled", "label": "已停用", "reason": "管理员已停用该投放"}

    config = item.published or {}
    now = _now()
    for key, code, label, reason in (
        ("starts_at", "scheduled", "待生效", "尚未到达开始时间"),
        ("ends_at", "expired", "已失效", "已超过结束时间"),
    ):
        raw = config.get(key)
        if not raw:
            continue
        value = parse_datetime(raw)
        if value is None or timezone.is_naive(value):
            return {"code": "invalid_schedule", "label": "时间异常", "reason": f"{key} 不是有效的带时区时间"}
        if key == "starts_at" and now < value:
            return {"code": code, "label": label, "reason": reason}
        if key == "ends_at" and now >= value:
            return {"code": code, "label": label, "reason": reason}

    asset_reason = _image_unavailable_reason(item)
    if asset_reason:
        return {"code": "asset_unavailable", "label": "素材不可用", "reason": asset_reason}
    return {"code": "active", "label": "运行中", "reason": "满足正式版本、启用和素材条件"}


def _detail(item, user=None):
    data = {
        "id": item.pk,
        "draft": item.draft,
        "version": _version(item),
        "published_version": item.published_version,
        "enabled": item.enabled,
        "images": [_image_data(image) for image in item.images.order_by("-id")],
        "metrics": _receipt_metrics(item.pk),
        "runtime_status": _runtime_status(item),
    }
    if user is not None:
        data["action_options"] = _action_options(user)
    return data


def _audit(item, request, action):
    PortalAuditLog.objects.create(
        action=action, target_type="promotion", target_id=str(item.pk), creator=request.user,
        summary=("发布" if action == "promotion_publish" else "停用") + f"门户投放：{item.published.get('title', '')}",
        after_data={"version": item.published_version, "enabled": item.enabled},
    )


class PromotionAdminView(APIView):
    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    def get(self, request, pk=None):
        if not _can_manage(request.user):
            return ErrorResponse(msg="无权维护门户投放", code=403, status=403)
        if pk is None:
            pages = PortalPage.objects.filter(code="home").values("code", "name")
            items = list(PortalPromotion.objects.defer("published"))
            promotion_ids = [item.pk for item in items]
            metric_rows = PortalPromotionReceipt.objects.filter(
                promotion_id__in=promotion_ids
            ).values("promotion_id").annotate(
                displayed=Count("id"),
                dismissed=Count("id", filter=Q(dismissed_at__isnull=False)),
                last_displayed_at=Max("displayed_at"),
            )
            metric_map = {
                row["promotion_id"]: {
                    "displayed": row["displayed"] or 0,
                    "dismissed": row["dismissed"] or 0,
                    "last_displayed_at": row["last_displayed_at"],
                }
                for row in metric_rows
            }
            return DetailResponse(data={
                "pages": list(pages) + list(topic_pages().values("code", "name")),
                "action_options": _action_options(request.user),
                "items": [{
                    "id": item.pk, "title": item.draft.get("title", ""), "mode": item.draft.get("mode", "dialog"),
                    "enabled": item.enabled, "published_version": item.published_version,
                    "metrics": metric_map.get(item.pk, {"displayed": 0, "dismissed": 0, "last_displayed_at": None}),
                    "runtime_status": _runtime_status(item),
                } for item in items],
            })
        item = PortalPromotion.objects.filter(pk=pk).first()
        if item is None:
            return ErrorResponse(msg="投放不存在", code=404, status=404)
        return DetailResponse(data=_detail(item, request.user))

    def post(self, request, pk=None):
        if pk is not None:
            raise MethodNotAllowed("POST")
        if not _can_manage(request.user):
            return ErrorResponse(msg="无权维护门户投放", code=403, status=403)
        serializer = PromotionConfig(data=request.data)
        serializer.is_valid(raise_exception=True)
        _validate_action(serializer.validated_data.get("action"), request.user)
        if _image_ids(serializer.validated_data):
            raise serializers.ValidationError({"blocks": "新建草稿后再上传图片"})
        item = PortalPromotion.objects.create(draft=serializer.data, creator=request.user)
        return DetailResponse(data=_detail(item, request.user))

    @transaction.atomic
    def put(self, request, pk=None):
        if pk is None:
            raise MethodNotAllowed("PUT")
        if not _can_manage(request.user):
            return ErrorResponse(msg="无权维护门户投放", code=403, status=403)
        item = PortalPromotion.objects.select_for_update().filter(pk=pk).first()
        if item is None:
            return ErrorResponse(msg="投放不存在", code=404, status=404)
        if not isinstance(request.data, dict) or request.data.get("version") != _version(item):
            return ErrorResponse(msg="投放草稿已变化，请重新加载", code=409, status=409)
        serializer = PromotionConfig(data=request.data.get("draft"))
        serializer.is_valid(raise_exception=True)
        _validate_action(serializer.validated_data.get("action"), request.user)
        _check_images(item, serializer.validated_data)
        item.draft = serializer.data
        item.save(update_fields=["draft", "update_datetime"])
        return DetailResponse(data=_detail(item, request.user))


class PromotionStateView(APIView):
    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    @transaction.atomic
    def post(self, request, pk, operation):
        if not _can_manage(request.user):
            return ErrorResponse(msg="无权维护门户投放", code=403, status=403)
        item = PortalPromotion.objects.select_for_update().filter(pk=pk).first()
        if item is None:
            return ErrorResponse(msg="投放不存在", code=404, status=404)
        if not isinstance(request.data, dict) or request.data.get("version") != _version(item):
            return ErrorResponse(msg="投放草稿或发布状态已变化，请重新加载", code=409, status=409)
        if operation == "publish":
            serializer = PromotionConfig(data=item.draft)
            serializer.is_valid(raise_exception=True)
            config = serializer.validated_data
            _validate_action(config.get("action"), request.user)
            blocks = config["blocks"]
            if not blocks or any(
                (block["kind"] == "image" and not block["image_id"])
                or (block["kind"] == "text" and not "".join(run["insert"] for run in block["ops"]).strip())
                for block in blocks
            ):
                raise serializers.ValidationError({"blocks": "发布前请补全每个文字或图片块"})
            if config["ends_at"] and config["ends_at"] <= _now():
                raise serializers.ValidationError({"ends_at": "投放结束时间已过"})
            _check_images(item, config)
            item.published = {
                **serializer.data,
                "asset_snapshots": _gallery_asset_snapshots(item, config),
            }
            item.published_version += 1
            item.enabled = True
        else:
            item.enabled = False
        item.save(update_fields=["published", "published_version", "enabled", "update_datetime"])
        _audit(item, request, "promotion_publish" if operation == "publish" else "promotion_disable")
        return DetailResponse(data=_detail(item, request.user))


class PromotionActiveView(APIView):
    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    def get(self, request):
        page = request.query_params.get("page", "home")
        if not _page_visible(request.user, page):
            return DetailResponse(data=None)
        now = _now()
        candidates = [
            item for item in PortalPromotion.objects.filter(enabled=True, published_version__gt=0).defer("draft")
            if _eligible(item, request.user, page, now) and _images_available(item)
        ]
        displayed = set(PortalPromotionReceipt.objects.filter(
            user=request.user, promotion_id__in=[item.pk for item in candidates],
            period__in=["once", timezone.localdate(now).isoformat()],
        ).values_list("promotion_id", "version", "period"))
        for item in sorted(candidates, key=lambda row: (-row.published.get("priority", 50), row.pk)):
            if (item.pk, item.published_version, _period(item, now)) not in displayed:
                content = {key: item.published[key] for key in ("title", "mode", "position", "blocks", "ends_at")}
                content["action"] = _resolve_action(item.published.get("action"), request.user)
                return DetailResponse(data={"id": item.pk, "version": item.published_version, **content})
        return DetailResponse(data=None)


class PromotionEventView(APIView):
    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    @transaction.atomic
    def post(self, request, pk):
        serializer = PromotionEventSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        page, version, event = (serializer.validated_data[key] for key in ("page", "version", "event"))
        item = PortalPromotion.objects.select_for_update().filter(pk=pk, published_version=version).first()
        now = _now()
        if item is None or not _page_visible(request.user, page) or not _eligible(item, request.user, page, now) or not _images_available(item):
            return DetailResponse(data={"accepted": False})
        fields = {"promotion": item, "user": request.user, "version": version, "period": _period(item, now)}
        if event == "displayed":
            _, created = PortalPromotionReceipt.objects.get_or_create(**fields)
            return DetailResponse(data={"accepted": created})
        changed = PortalPromotionReceipt.objects.filter(**fields, dismissed_at__isnull=True).update(dismissed_at=timezone.now())
        return DetailResponse(data={"accepted": bool(changed)})


def _read_image(upload):
    if upload is None or upload.size > MAX_IMAGE_BYTES:
        raise serializers.ValidationError({"file": "请选择不超过 2 MB 的 PNG、JPEG 或 WebP 图片"})
    try:
        with Image.open(upload) as source:
            if source.format not in {"PNG", "JPEG", "WEBP"} or getattr(source, "is_animated", False):
                raise serializers.ValidationError({"file": "仅支持静态 PNG、JPEG 或 WebP 图片"})
            if source.width * source.height > 12_000_000:
                raise serializers.ValidationError({"file": "图片尺寸过大，请缩小后上传"})
            image = ImageOps.exif_transpose(source)
            image.thumbnail((1600, 1600))
            has_alpha = "A" in image.getbands() or "transparency" in image.info
            image = image.convert("RGBA" if has_alpha else "RGB")
            image.info.clear()
            output = BytesIO()
            image.save(output, format="PNG" if has_alpha else "JPEG", **({} if has_alpha else {"quality": 88}))
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError, ValueError):
        raise serializers.ValidationError({"file": "无法读取图片，请检查文件格式"})
    if output.tell() > MAX_IMAGE_BYTES:
        raise serializers.ValidationError({"file": "图片处理后超过 2 MB，请压缩后上传"})
    return "image/png" if has_alpha else "image/jpeg", output.getvalue()


class PromotionAssetCatalogView(APIView):
    """门户管理员可选择的公开图库图片，不开放原图库的任意文件读取。"""

    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    def get(self, request):
        if not _can_manage(request.user):
            return ErrorResponse(msg="无权维护门户投放", code=403, status=403)
        query = (request.query_params.get("q") or "").strip()
        try:
            limit = min(max(int(request.query_params.get("limit", 60)), 1), 100)
        except (TypeError, ValueError):
            limit = 60
        queryset = _shared_gallery_images()
        if query:
            queryset = queryset.filter(
                Q(title__icontains=query)
                | Q(caption__icontains=query)
                | Q(alt_text__icontains=query)
                | Q(tags__icontains=query)
                | Q(album__name__icontains=query)
            )
        items = []
        for image in queryset.order_by("-create_datetime", "id")[:limit]:
            thumbnail = image.thumbnail or image.image
            items.append({
                "id": image.pk,
                "title": image.title or f"图库图片-{image.pk}",
                "album_id": image.album_id,
                "album_name": image.album.name,
                "alt_text": image.alt_text,
                "thumbnail_url": build_gallery_file_url(getattr(thumbnail, "name", None), request=request),
            })
        return DetailResponse(data={"items": items, "has_more": queryset.count() > len(items)})


class PromotionImageLinkView(APIView):
    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    def post(self, request, pk):
        if not _can_manage(request.user):
            return ErrorResponse(msg="无权维护门户投放", code=403, status=403)
        serializer = PromotionImageLinkSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            item = PortalPromotion.objects.select_for_update().filter(pk=pk).first()
            if item is None:
                return ErrorResponse(msg="投放不存在", code=404, status=404)
            gallery_image = _shared_gallery_images().filter(pk=serializer.validated_data["gallery_image_id"]).first()
            if not gallery_image:
                return ErrorResponse(msg="图库图片不存在、未公开或已下架", code=404, status=404)
            existing = item.images.filter(gallery_image=gallery_image).first()
            if existing:
                return DetailResponse(data=_image_data(existing))
            if item.images.count() >= 24:
                raise serializers.ValidationError({"gallery_image_id": "已达到图片数量上限，请清理未使用图片"})
            image, _ = item.images.get_or_create(
                gallery_image=gallery_image,
                defaults={
                    "name": (gallery_image.title or gallery_image.album.name or f"图库图片-{gallery_image.pk}")[:128],
                    "content_type": gallery_image.mime_type or "image/jpeg",
                },
            )
        return DetailResponse(data=_image_data(image))


class PromotionUploadView(APIView):
    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    def post(self, request, pk):
        if not _can_manage(request.user):
            return ErrorResponse(msg="无权维护门户投放", code=403, status=403)
        upload = request.FILES.get("file")
        content_type, content = _read_image(upload)
        with transaction.atomic():
            item = PortalPromotion.objects.select_for_update().filter(pk=pk).first()
            if item is None:
                return ErrorResponse(msg="投放不存在", code=404, status=404)
            if item.images.count() >= 24:
                raise serializers.ValidationError({"file": "已达到图片数量上限，请清理未使用图片"})
            image = item.images.create(name=upload.name[:128], content_type=content_type, content=content)
        return DetailResponse(data=_image_data(image))


class PromotionImageView(APIView):
    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    def get(self, request, pk, image_id):
        item = PortalPromotion.objects.filter(pk=pk).defer("draft").first()
        allowed = False
        if item is not None:
            if request.query_params.get("preview") == "1":
                allowed = _can_manage(request.user)
            else:
                page = request.query_params.get("page", "home")
                allowed = (
                    request.query_params.get("version") == str(item.published_version)
                    and image_id in _image_ids(item.published)
                    and _page_visible(request.user, page)
                    and _eligible(item, request.user, page, _now())
                )
        image = item.images.select_related("gallery_image__album").filter(pk=image_id).first() if allowed else None
        if image is None:
            return ErrorResponse(msg="图片不存在或无权访问", code=404, status=404)
        if image.gallery_image_id:
            if not _gallery_image_available(image.gallery_image):
                return ErrorResponse(msg="共享图库图片已下架或不可用", code=404, status=404)
            source = image.gallery_image.thumbnail or image.gallery_image.image
            try:
                with source.open("rb") as stream:
                    content = stream.read()
            except (OSError, ValueError):
                return ErrorResponse(msg="共享图库图片读取失败", code=404, status=404)
            content_type = image.gallery_image.mime_type or mimetypes.guess_type(source.name)[0] or "image/jpeg"
        else:
            content = image.content
            content_type = image.content_type
        return HttpResponse(content, content_type=content_type, headers={
            "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        })

    @transaction.atomic
    def delete(self, request, pk, image_id):
        if not _can_manage(request.user):
            return ErrorResponse(msg="无权维护门户投放", code=403, status=403)
        item = PortalPromotion.objects.select_for_update().filter(pk=pk).first()
        if item is None:
            return ErrorResponse(msg="投放不存在", code=404, status=404)
        if image_id in (_image_ids(item.draft) | _image_ids(item.published)):
            return ErrorResponse(msg="草稿或正式版本正在使用该图片", code=409, status=409)
        item.images.filter(pk=image_id).delete()
        return DetailResponse(data={"deleted": True})
