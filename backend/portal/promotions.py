"""门户图文投放管理、受众判定与私有图片读取。"""
from datetime import datetime
from io import BytesIO

from django.db import transaction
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


def _check_images(item, config):
    ids = _image_ids(config)
    if ids and item.images.filter(pk__in=ids).count() != len(ids):
        raise serializers.ValidationError({"blocks": "存在不属于当前投放的图片"})


def _action_options(user):
    return list(_reference_catalog(user).values())


def _resolve_action(action, user):
    if not isinstance(action, dict):
        return None
    kind, item_id = action.get("kind"), action.get("id")
    if kind not in {"topic", "menu", "app"} or not isinstance(item_id, int):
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
    if action is not None and _resolve_action(action, user) is None:
        raise serializers.ValidationError({"action": "点击动作引用已失效、未发布或无权配置"})


def _version(item):
    return fingerprint([item.draft, item.published_version, item.enabled])


def _detail(item, user=None):
    data = {
        "id": item.pk,
        "draft": item.draft,
        "version": _version(item),
        "published_version": item.published_version,
        "enabled": item.enabled,
        "images": list(item.images.order_by("-id").values("id", "name")),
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
            return DetailResponse(data={
                "pages": list(pages) + list(topic_pages().values("code", "name")),
                "action_options": _action_options(request.user),
                "items": [{
                    "id": item.pk, "title": item.draft.get("title", ""), "mode": item.draft.get("mode", "dialog"),
                    "enabled": item.enabled, "published_version": item.published_version,
                } for item in PortalPromotion.objects.defer("published")],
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
            item.published = serializer.data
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
            if _eligible(item, request.user, page, now)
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
        if item is None or not _page_visible(request.user, page) or not _eligible(item, request.user, page, now):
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
        return DetailResponse(data={"id": image.pk, "name": image.name})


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
        image = item.images.filter(pk=image_id).first() if allowed else None
        if image is None:
            return ErrorResponse(msg="图片不存在或无权访问", code=404, status=404)
        return HttpResponse(image.content, content_type=image.content_type, headers={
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
