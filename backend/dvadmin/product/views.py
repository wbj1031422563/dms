"""产品管理视图集"""

from dvadmin.utils.viewset import CustomModelViewSet

from dvadmin.product.models import (
    Product,
    ProductAsset,
    ProductVersion,
    ProductViewType,
)
from dvadmin.product.serializers import (
    ProductAssetSerializer,
    ProductSerializer,
    ProductVersionSerializer,
    ProductViewTypeSerializer,
)


def _to_bool(value):
    """把请求参数转 bool，失败返回 None。"""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    s = str(value).strip().lower()
    if s in ("1", "true", "yes", "y"):
        return True
    if s in ("0", "false", "no", "n"):
        return False
    return None


def _to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class ProductViewSet(CustomModelViewSet):
    """产品管理"""
    queryset = Product.objects.select_related(
        "enterprise", "machine_type", "platform",
    ).all()
    serializer_class = ProductSerializer
    search_fields = ["name", "code", "description"]
    ordering_fields = ["sort", "id", "create_datetime"]
    filter_fields = ["enterprise", "machine_type", "platform", "status"]

    def get_queryset(self):
        qs = super().get_queryset()
        status = _to_bool(self.request.query_params.get("status"))
        if status is not None:
            qs = qs.filter(status=status)
        for field in ("enterprise", "machine_type", "platform"):
            v = _to_int(self.request.query_params.get(field))
            if v is not None:
                qs = qs.filter(**{f"{field}_id": v})
        return qs


class ProductVersionViewSet(CustomModelViewSet):
    """产品版本管理"""
    queryset = ProductVersion.objects.select_related("product").all()
    serializer_class = ProductVersionSerializer
    search_fields = ["version", "code", "description"]
    ordering_fields = ["sort", "id", "create_datetime", "release_date"]
    filter_fields = ["product", "status"]

    def get_queryset(self):
        qs = super().get_queryset()
        status = _to_bool(self.request.query_params.get("status"))
        if status is not None:
            qs = qs.filter(status=status)
        product_id = _to_int(self.request.query_params.get("product"))
        if product_id is not None:
            qs = qs.filter(product_id=product_id)
        return qs


class ProductViewTypeViewSet(CustomModelViewSet):
    """产品视图类型管理"""
    queryset = ProductViewType.objects.all()
    serializer_class = ProductViewTypeSerializer
    search_fields = ["name", "code", "description"]
    ordering_fields = ["sort", "id", "create_datetime"]
    filter_fields = ["status"]

    def get_queryset(self):
        qs = super().get_queryset()
        status = _to_bool(self.request.query_params.get("status"))
        if status is not None:
            qs = qs.filter(status=status)
        return qs


class ProductAssetViewSet(CustomModelViewSet):
    """产品-图片绑定记录管理"""
    queryset = ProductAsset.objects.select_related(
        "product__enterprise",
        "product__machine_type",
        "product__platform",
        "version",
        "view_type",
        "gallery_image",
    ).all()
    serializer_class = ProductAssetSerializer
    search_fields = []
    ordering_fields = ["sort", "id", "create_datetime", "is_main"]
    filter_fields = ["product", "version",
                     "view_type", "gallery_image", "is_main"]

    def get_queryset(self):
        qs = super().get_queryset()
        for field in ("product", "version", "view_type", "gallery_image"):
            v = _to_int(self.request.query_params.get(field))
            if v is not None:
                qs = qs.filter(**{f"{field}_id": v})
        is_main = _to_bool(self.request.query_params.get("is_main"))
        if is_main is not None:
            qs = qs.filter(is_main=is_main)
        return qs
