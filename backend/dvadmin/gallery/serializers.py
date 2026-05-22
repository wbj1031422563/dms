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
from dvadmin.utils.serializers import CustomModelSerializer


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
            "image",
            "thumbnail",
            "image_url",
            "thumbnail_url",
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
            # 更新元信息时允许不提交文件；创建时仍会在 create() 内校验 image 必填
            "image": {"required": False, "allow_null": True},
            "thumbnail": {"required": False, "allow_null": True},
        }

    def get_image_url(self, instance):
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

    def create(self, validated_data):
        img = validated_data.get("image")
        if not img or (hasattr(img, "size") and img.size == 0):
            raise serializers.ValidationError({"image": "请选择要上传的图片，不可为空。"})
        watermark = validated_data.pop("watermark_text", None)
        thumb_width = validated_data.pop("thumb_width", None)
        thumb_height = validated_data.pop("thumb_height", None)
        quality = max(60, min(validated_data.pop("quality", 88) or 88, 100))
        instance = super().create(validated_data)
        thumb_size = _clean_thumb_size(thumb_width, thumb_height)
        instance.process_and_save(thumbnail_size=thumb_size, quality=quality, watermark_text=watermark)
        instance.save()
        # 兜底：若创建时即标记为封面，确保同相册只有一个封面
        if instance.is_cover and instance.album_id:
            with transaction.atomic():
                GalleryImage.objects.filter(album_id=instance.album_id, is_cover=True).exclude(id=instance.id).update(
                    is_cover=False
                )
                GalleryAlbum.objects.filter(id=instance.album_id).update(cover_image_id=instance.id)
        return instance

    def update(self, instance, validated_data):
        watermark = validated_data.pop("watermark_text", None)
        thumb_width = validated_data.pop("thumb_width", None)
        thumb_height = validated_data.pop("thumb_height", None)
        quality = max(60, min(validated_data.pop("quality", 88) or 88, 100))
        instance = super().update(instance, validated_data)
        # 兜底：若通过更新接口把某张图设为封面，也要清理同相册其它封面
        if instance.is_cover and instance.album_id:
            with transaction.atomic():
                GalleryImage.objects.filter(album_id=instance.album_id, is_cover=True).exclude(id=instance.id).update(
                    is_cover=False
                )
                GalleryAlbum.objects.filter(id=instance.album_id).update(cover_image_id=instance.id)
        if any([watermark, thumb_width, thumb_height]):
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

