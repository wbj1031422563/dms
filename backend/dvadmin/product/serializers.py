"""产品管理序列化器"""

from rest_framework import serializers

from dvadmin.product.models import (
    Product,
    ProductAsset,
    ProductVersion,
    ProductViewType,
)
from dvadmin.gallery.storage import build_gallery_file_url
from dvadmin.utils.serializers import CustomModelSerializer


class ProductSerializer(CustomModelSerializer):
    enterprise_name = serializers.CharField(
        source="enterprise.name", read_only=True, default="")
    machine_type_name = serializers.CharField(
        source="machine_type.name", read_only=True, default="")
    platform_name = serializers.CharField(
        source="platform.name", read_only=True, default="")

    class Meta:
        model = Product
        fields = "__all__"
        read_only_fields = ["id"]


class ProductVersionSerializer(CustomModelSerializer):
    product_name = serializers.CharField(
        source="product.name", read_only=True, default="")
    product_code = serializers.CharField(
        source="product.code", read_only=True, default="")

    class Meta:
        model = ProductVersion
        fields = "__all__"
        read_only_fields = ["id"]


class ProductViewTypeSerializer(CustomModelSerializer):
    class Meta:
        model = ProductViewType
        fields = "__all__"
        read_only_fields = ["id"]


class ProductAssetSerializer(CustomModelSerializer):
    product_name = serializers.CharField(
        source="product.name", read_only=True, default="")
    product_enterprise_name = serializers.CharField(
        source="product.enterprise.name", read_only=True, default="")
    product_machine_type_name = serializers.CharField(
        source="product.machine_type.name", read_only=True, default="")
    product_platform_name = serializers.CharField(
        source="product.platform.name", read_only=True, default="")
    version_name = serializers.CharField(
        source="version.version", read_only=True, default="")
    view_type_name = serializers.CharField(
        source="view_type.name", read_only=True, default="")
    image_title = serializers.CharField(
        source="gallery_image.title", read_only=True, default="")
    image_url = serializers.SerializerMethodField()
    thumbnail_url = serializers.SerializerMethodField()

    class Meta:
        model = ProductAsset
        fields = "__all__"
        read_only_fields = ["id"]

    def _build_url(self, file_field):
        if not file_field:
            return ""
        try:
            path = file_field.name
        except Exception:
            return ""
        url = build_gallery_file_url(path, request=self.context.get("request"))
        return url or ""

    def get_image_url(self, obj):
        if not obj.gallery_image_id:
            return ""
        gi = obj.gallery_image
        if getattr(gi, "media_type", "image") == "video":
            return self._build_url(getattr(gi, "video", None)) or self._build_url(getattr(gi, "thumbnail", None))
        return self._build_url(getattr(gi, "image", None))

    def get_thumbnail_url(self, obj):
        if not obj.gallery_image_id:
            return ""
        gi = obj.gallery_image
        thumb = self._build_url(getattr(gi, "thumbnail", None))
        if thumb:
            return thumb
        if getattr(gi, "media_type", "image") == "video":
            return self._build_url(getattr(gi, "video", None))
        return self._build_url(getattr(gi, "image", None))
