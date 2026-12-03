"""产品管理序列化器"""

from django.db import transaction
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

    def validate(self, attrs):
        """保证产品的企业、业务、平台级联关系一致。"""
        instance = self.instance
        enterprise = attrs.get("enterprise", getattr(instance, "enterprise", None))
        machine_type = attrs.get("machine_type", getattr(instance, "machine_type", None))
        platform = attrs.get("platform", getattr(instance, "platform", None))
        errors = {}
        if enterprise and machine_type and machine_type.enterprise_id not in (None, enterprise.pk):
            errors["machine_type"] = "所选业务类型不属于当前企业。"
        if machine_type and platform and platform.business_id not in (None, machine_type.pk):
            errors["platform"] = "所选平台不属于当前业务类型。"
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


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

    @staticmethod
    def _filter_nullable(queryset, field_name, value):
        if value is None:
            return queryset.filter(**{f"{field_name}__isnull": True})
        return queryset.filter(**{f"{field_name}_id": value.pk})

    def validate(self, attrs):
        instance = self.instance
        product = attrs.get("product", getattr(instance, "product", None))
        gallery_image = attrs.get("gallery_image", getattr(instance, "gallery_image", None))
        version = attrs.get("version", getattr(instance, "version", None))
        view_type = attrs.get("view_type", getattr(instance, "view_type", None))
        errors = {}

        if product and version and version.product_id != product.pk:
            errors["version"] = "所选产品版本不属于当前产品。"
        if version and not version.status:
            current_version_id = getattr(instance, "version_id", None)
            if current_version_id != version.pk:
                errors["version"] = "不能绑定已停用的产品版本。"
        if view_type and not view_type.status:
            current_view_type_id = getattr(instance, "view_type_id", None)
            if current_view_type_id != view_type.pk:
                errors["view_type"] = "不能绑定已停用的视图类型。"

        if product and gallery_image:
            duplicate_qs = ProductAsset.objects.filter(
                product_id=product.pk,
                gallery_image_id=gallery_image.pk,
            )
            duplicate_qs = self._filter_nullable(duplicate_qs, "version", version)
            duplicate_qs = self._filter_nullable(duplicate_qs, "view_type", view_type)
            if instance:
                duplicate_qs = duplicate_qs.exclude(pk=instance.pk)
            if duplicate_qs.exists():
                errors["non_field_errors"] = "该产品、版本、视图类型与图片的绑定记录已存在。"

        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    def _demote_other_main_assets(self, asset):
        if not asset.is_main:
            return
        # 锁定产品行，避免两个并发请求在“无主图”时同时创建主图。
        Product.objects.select_for_update().get(pk=asset.product_id)
        queryset = ProductAsset.objects.select_for_update().filter(
            product_id=asset.product_id,
            is_main=True,
        ).exclude(pk=asset.pk)
        if asset.version_id is None:
            queryset = queryset.filter(version__isnull=True)
        else:
            queryset = queryset.filter(version_id=asset.version_id)
        if asset.view_type_id is None:
            queryset = queryset.filter(view_type__isnull=True)
        else:
            queryset = queryset.filter(view_type_id=asset.view_type_id)
        queryset.update(is_main=False)

    def create(self, validated_data):
        with transaction.atomic():
            asset = super().create(validated_data)
            self._demote_other_main_assets(asset)
            return asset

    def update(self, instance, validated_data):
        with transaction.atomic():
            asset = super().update(instance, validated_data)
            self._demote_other_main_assets(asset)
            return asset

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
