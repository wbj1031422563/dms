"""
产品管理模型

包含：
- Product             产品
- ProductVersion      产品版本
- ProductViewType     视图类型
- ProductAsset        产品-图片绑定记录
"""

from django.db import models
from dvadmin.utils.models import CoreModel


# ────────────────────────────── 产品 ──────────────────────────────

class Product(CoreModel):
    """产品"""
    name = models.CharField("产品名称", max_length=180,
                            help_text="产品名称")
    code = models.CharField("产品编码", max_length=80, unique=True,
                            help_text="产品编码（唯一）")
    enterprise = models.ForeignKey(
        "gallery.GalleryEnterprise",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="所属企业",
        help_text="所属企业/事业部",
        related_name="products",
        db_constraint=False,
    )
    machine_type = models.ForeignKey(
        "gallery.GalleryMachineType",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="所属机型",
        help_text="所属机型",
        related_name="products",
        db_constraint=False,
    )
    platform = models.ForeignKey(
        "gallery.GalleryPlatform",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="所属平台",
        help_text="所属平台/渠道",
        related_name="products",
        db_constraint=False,
    )
    description = models.TextField("产品描述", blank=True, help_text="产品描述")
    sort = models.IntegerField("排序", default=1, help_text="排序")
    status = models.BooleanField("是否启用", default=True, help_text="是否启用")

    class Meta:
        verbose_name = "产品"
        verbose_name_plural = verbose_name
        db_table = "dvadmin_product"
        ordering = ("sort", "id")

    def __str__(self):
        return f"{self.name}({self.code})"


# ────────────────────────────── 产品版本 ──────────────────────────────

class ProductVersion(CoreModel):
    """产品版本"""
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        verbose_name="所属产品",
        help_text="所属产品",
        related_name="versions",
        db_constraint=False,
    )
    version = models.CharField("版本号", max_length=64, help_text="版本号，如 v1.0.0")
    code = models.CharField("版本编码", max_length=80, blank=True,
                            help_text="版本编码（可选，用于唯一标识）")
    release_date = models.DateField("发布日期", null=True, blank=True,
                                    help_text="发布日期")
    description = models.TextField("版本描述", blank=True, help_text="版本描述")
    sort = models.IntegerField("排序", default=1, help_text="排序")
    status = models.BooleanField("是否启用", default=True, help_text="是否启用")

    class Meta:
        verbose_name = "产品版本"
        verbose_name_plural = verbose_name
        db_table = "dvadmin_product_version"
        ordering = ("product_id", "sort", "-id")
        unique_together = (("product", "version"),)

    def __str__(self):
        return f"{self.product_id}-{self.version}"


# ────────────────────────────── 视图类型 ──────────────────────────────

class ProductViewType(CoreModel):
    """视图类型（如 正面图 / 侧面图 / 后视图 / 内饰图 等）"""
    name = models.CharField("视图名称", max_length=80, unique=True,
                            help_text="视图名称")
    code = models.CharField("视图编码", max_length=80, blank=True,
                            help_text="视图编码（可选）")
    description = models.CharField("说明", max_length=255, blank=True,
                                   help_text="说明")
    sort = models.IntegerField("排序", default=1, help_text="排序")
    status = models.BooleanField("是否启用", default=True, help_text="是否启用")

    class Meta:
        verbose_name = "产品视图类型"
        verbose_name_plural = verbose_name
        db_table = "dvadmin_product_view_type"
        ordering = ("sort", "id")

    def __str__(self):
        return self.name


# ────────────────────────────── 产品-图片绑定记录 ──────────────────────────────

class ProductAsset(CoreModel):
    """
    产品-图片绑定记录（即"绑定记录"）。

    将 gallery 模块中的 GalleryImage 与 Product / ProductVersion / ProductViewType
    建立多对多关联，描述某张图片归属于哪个产品的哪个版本下哪个视图类型。
    """
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        verbose_name="产品",
        help_text="产品",
        related_name="assets",
        db_constraint=False,
    )
    gallery_image = models.ForeignKey(
        "gallery.GalleryImage",
        on_delete=models.CASCADE,
        verbose_name="图库图片",
        help_text="图库图片",
        related_name="product_assets",
        db_constraint=False,
    )
    version = models.ForeignKey(
        ProductVersion,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="所属版本",
        help_text="所属版本",
        related_name="assets",
        db_constraint=False,
    )
    view_type = models.ForeignKey(
        ProductViewType,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="视图类型",
        help_text="视图类型",
        related_name="assets",
        db_constraint=False,
    )
    sort = models.IntegerField("排序", default=1, help_text="排序")
    is_main = models.BooleanField("是否主图", default=False, help_text="是否主图")

    class Meta:
        verbose_name = "产品图片绑定"
        verbose_name_plural = verbose_name
        db_table = "dvadmin_product_asset"
        ordering = ("-is_main", "sort", "-id")
        unique_together = (("product", "gallery_image", "version", "view_type"),)

    def __str__(self):
        return f"{self.product_id}-{self.gallery_image_id}"
