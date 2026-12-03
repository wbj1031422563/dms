from typing import Tuple, Union

from django.db import transaction
from rest_framework import serializers

from dvadmin.gallery.models import (
    GalleryAlbum,
    GalleryEnterprise,
    GalleryImage,
    GalleryMachineType,
    GalleryPlatform,
    GalleryTheme,
)
from dvadmin.gallery.storage import build_gallery_file_url
from dvadmin.gallery.video_utils import is_video_upload, normalize_video_title
from dvadmin.utils.serializers import CustomModelSerializer


def _validate_image_taxonomy(attrs, instance=None):
    """校验图片业务、平台、机型的层级关系。

    图片表暂时仍保留字符串字段以兼容历史数据，因此这里不强制历史值必须
    出现在当前字典中；但新写入的未知值会被拒绝，且已知字典之间必须满足
    业务 -> 平台 -> 机型的父子关系。
    """
    values = {
        "machine_type": attrs.get("machine_type", getattr(instance, "machine_type", "")),
        "platform": attrs.get("platform", getattr(instance, "platform", "")),
        "scene": attrs.get("scene", getattr(instance, "scene", "")),
    }
    errors = {}

    machine = None
    platform = None
    theme = None
    if values["machine_type"]:
        machine = GalleryMachineType.objects.filter(name=values["machine_type"]).first()
        if machine is None and (instance is None or values["machine_type"] != getattr(instance, "machine_type", "")):
            errors["machine_type"] = "业务类型不在图库业务字典中，请先维护字典或保留历史值。"
    if values["platform"]:
        platform = GalleryPlatform.objects.filter(name=values["platform"]).first()
        if platform is None and (instance is None or values["platform"] != getattr(instance, "platform", "")):
            errors["platform"] = "平台不在图库平台字典中，请先维护字典或保留历史值。"
    if values["scene"]:
        theme = GalleryTheme.objects.filter(name=values["scene"]).first()
        if theme is None and (instance is None or values["scene"] != getattr(instance, "scene", "")):
            errors["scene"] = "机型不在图库机型字典中，请先维护字典或保留历史值。"

    if machine and platform and platform.business_id not in (None, machine.pk):
        errors["platform"] = "所选平台不属于当前业务类型。"
    if platform and theme and theme.parent_platform_id not in (None, platform.pk):
        errors["scene"] = "所选机型不属于当前平台。"
    if errors:
        raise serializers.ValidationError(errors)
    return attrs


class GalleryEnterpriseSerializer(CustomModelSerializer):
    class Meta:
        model = GalleryEnterprise
        fields = "__all__"
        read_only_fields = ["id"]


class GalleryMachineTypeSerializer(CustomModelSerializer):
    class Meta:
        model = GalleryMachineType
        fields = "__all__"
        read_only_fields = ["id"]


class GalleryPlatformSerializer(CustomModelSerializer):
    class Meta:
        model = GalleryPlatform
        fields = "__all__"
        read_only_fields = ["id"]


class GalleryThemeSerializer(CustomModelSerializer):
    class Meta:
        model = GalleryTheme
        fields = "__all__"
        read_only_fields = ["id"]


def _request_media_uri(request, path: Union[str, None]) -> Union[str, None]:
    """将存储路径转为可访问 URL（随图库存储引擎：本地 / MinIO）。"""
    return build_gallery_file_url(path, request=request)


def _clean_thumb_size(width: Union[int, str, None], height: Union[int, str, None]) -> Tuple[int, int]:
    """
    将请求中传入的缩略图尺寸标准化并加上边界
    """

    def _safe_int(value, default):
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    w = max(64, min(_safe_int(width, 720), 2400))
    h = max(64, min(_safe_int(height, 720), 2400))
    return w, h


class GalleryImageSerializer(CustomModelSerializer):
    image_url = serializers.SerializerMethodField(read_only=True)
    thumbnail_url = serializers.SerializerMethodField(read_only=True)
    video_url = serializers.SerializerMethodField(read_only=True)
    album_name = serializers.CharField(source="album.name", read_only=True)
    watermark_text = serializers.CharField(write_only=True, required=False, allow_blank=True)
    thumb_width = serializers.IntegerField(write_only=True, required=False)
    thumb_height = serializers.IntegerField(write_only=True, required=False)
    quality = serializers.IntegerField(write_only=True, required=False)

    class Meta:
        model = GalleryImage
        # 注意：不要使用 "__all__"
        # DRF 在 "__all__" 时会包含反向关系字段（如 product_assets），
        # 在未启用产品模块建表的情况下会触发对 dvadmin_product_asset 的查询并报错。
        fields = [
            "id",
            "description",
            "creator",
            "modifier",
            "dept_belong_id",
            "update_datetime",
            "create_datetime",
            # 业务字段
            "album",
            "album_name",
            "title",
            "caption",
            "alt_text",
            "tags",
            "machine_type",
            "platform",
            "scene",
            "media_type",
            "image",
            "video",
            "duration_seconds",
            "thumbnail",
            "image_url",
            "thumbnail_url",
            "video_url",
            "width",
            "height",
            "file_size",
            "mime_type",
            "dominant_color",
            "processing_info",
            "is_cover",
            # 图片处理参数（仅写入，不在响应中返回）
            "watermark_text",
            "thumb_width",
            "thumb_height",
            "quality",
        ]
        read_only_fields = [
            "id",
            "width",
            "height",
            "file_size",
            "mime_type",
            "dominant_color",
            "processing_info",
        ]
        extra_kwargs = {
            "image": {"required": False, "allow_null": True},
            "video": {"required": False, "allow_null": True},
            "thumbnail": {"required": False, "allow_null": True},
            "duration_seconds": {"required": False},
        }

    def get_image_url(self, instance):
        if getattr(instance, "media_type", "image") == "video":
            return self.get_video_url(instance)
        try:
            path = instance.image.name if instance.image else None
        except Exception:
            path = None
        return _request_media_uri(self.context.get("request"), path)

    def get_thumbnail_url(self, instance):
        try:
            path = instance.thumbnail.name if instance.thumbnail else None
        except Exception:
            path = None
        if not path:
            return self.get_image_url(instance)
        return _request_media_uri(self.context.get("request"), path)

    def get_video_url(self, instance):
        if getattr(instance, "media_type", "image") != "video":
            return None
        try:
            path = instance.video.name if instance.video else None
        except Exception:
            path = None
        return _request_media_uri(self.context.get("request"), path)

    def validate(self, attrs):
        return _validate_image_taxonomy(attrs, self.instance)

    def create(self, validated_data):
        from dvadmin.gallery.models import MEDIA_TYPE_IMAGE, MEDIA_TYPE_VIDEO

        img = validated_data.get("image")
        video = validated_data.get("video")
        if video and (not img or (hasattr(img, "size") and img.size == 0)):
            name = getattr(video, "name", "") or ""
            ctype = getattr(video, "content_type", "") or ""
            if is_video_upload(name, ctype):
                validated_data["media_type"] = MEDIA_TYPE_VIDEO
                validated_data["image"] = None
                validated_data["title"] = normalize_video_title(validated_data.get("title") or name)
            else:
                raise serializers.ValidationError({"video": "请上传有效的视频文件。"})
        elif img and (hasattr(img, "size") and img.size > 0):
            validated_data["media_type"] = MEDIA_TYPE_IMAGE
            validated_data["video"] = None
        else:
            raise serializers.ValidationError({"image": "请上传图片或视频文件。"})
        watermark = validated_data.pop("watermark_text", None)
        thumb_width = validated_data.pop("thumb_width", None)
        thumb_height = validated_data.pop("thumb_height", None)
        quality = max(60, min(validated_data.pop("quality", 88) or 88, 100))
        instance = super().create(validated_data)
        thumb_size = _clean_thumb_size(thumb_width, thumb_height)
        if instance.media_type == MEDIA_TYPE_VIDEO:
            instance.process_video_and_save(quality=quality)
        else:
            instance.process_and_save(thumbnail_size=thumb_size, quality=quality, watermark_text=watermark)
        instance.save()
        # 兜底：若创建时即标记为封面，确保同相册只有一个封面
        if instance.is_cover and instance.album_id:
            from dvadmin.gallery.consistency import sync_album_cover

            sync_album_cover(instance.album_id, preferred_image_id=instance.id)
        return instance

    def update(self, instance, validated_data):
        watermark = validated_data.pop("watermark_text", None)
        thumb_width = validated_data.pop("thumb_width", None)
        thumb_height = validated_data.pop("thumb_height", None)
        quality = max(60, min(validated_data.pop("quality", 88) or 88, 100))
        old_album_id = instance.album_id
        with transaction.atomic():
            instance = super().update(instance, validated_data)
            from dvadmin.gallery.consistency import sync_album_cover

            # 图片换相册或取消封面时，先修复原相册，避免原相册继续指向该图片。
            if old_album_id and old_album_id != instance.album_id:
                sync_album_cover(old_album_id)

            # 设置封面、移动封面、取消封面都通过同一处逻辑收敛。
            if instance.album_id:
                sync_album_cover(
                    instance.album_id,
                    preferred_image_id=instance.id if instance.is_cover else None,
                )
        from dvadmin.gallery.models import MEDIA_TYPE_VIDEO

        if instance.media_type == MEDIA_TYPE_VIDEO and instance.video:
            instance.process_video_and_save(quality=quality)
            instance.save(update_fields=["thumbnail", "width", "height", "file_size", "mime_type", "dominant_color", "processing_info", "duration_seconds"])
        elif any([watermark, thumb_width, thumb_height]):
            thumb_size = _clean_thumb_size(thumb_width, thumb_height)
            instance.process_and_save(thumbnail_size=thumb_size, quality=quality, watermark_text=watermark)
            instance.save()
        return instance


class GalleryAlbumSerializer(CustomModelSerializer):
    cover_image_url = serializers.SerializerMethodField(read_only=True)
    image_count = serializers.IntegerField(source="images.count", read_only=True)
    images = GalleryImageSerializer(many=True, read_only=True)

    class Meta:
        model = GalleryAlbum
        fields = "__all__"
        read_only_fields = ["id"]

    def validate(self, attrs):
        cover_image = attrs.get("cover_image", serializers.empty)
        if cover_image is not serializers.empty and cover_image is not None:
            if self.instance is None:
                raise serializers.ValidationError({"cover_image": "新建相册后再设置封面图片。"})
            if cover_image.album_id != self.instance.pk:
                raise serializers.ValidationError({"cover_image": "封面图片必须属于当前相册。"})
        return attrs

    def update(self, instance, validated_data):
        cover_image = validated_data.get("cover_image", serializers.empty)
        with transaction.atomic():
            instance = super().update(instance, validated_data)
            from dvadmin.gallery.consistency import sync_album_cover

            if cover_image is serializers.empty:
                sync_album_cover(instance.pk)
            elif cover_image is None:
                sync_album_cover(instance.pk)
            else:
                sync_album_cover(instance.pk, preferred_image_id=cover_image.pk)
        return instance

    def get_cover_image_url(self, instance):
        request = self.context.get("request")
        # 优先使用设置的封面图
        # 注意：历史/脏数据可能导致 cover_image_id 指向不存在的图片记录，
        # 访问 instance.cover_image 会抛 GalleryImage.DoesNotExist，需降级处理。
        try:
            cover = instance.cover_image
        except GalleryImage.DoesNotExist:
            cover = None
        if cover:
            s = GalleryImageSerializer(cover, context=self.context)
            return s.data.get("thumbnail_url") or s.data.get("image_url")
        # 其次使用相册中的第一张图片
        first_image = instance.images.order_by("-is_cover", "id").first()
        if first_image:
            return _request_media_uri(request, getattr(first_image.thumbnail or first_image.image, "name", None))
        return None

