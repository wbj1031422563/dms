from django.db import models

from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel


class VehicleBasic(SoftDeleteCoreModel):
    """
    车辆基础信息（主表）
    """

    product_type = models.CharField(max_length=128, verbose_name="产品类别")
    platform = models.CharField(max_length=128, verbose_name="平台")
    model_type = models.CharField(max_length=128, verbose_name="机型")
    dispatch_number = models.CharField(max_length=128, verbose_name="出场编号")
    dimension = models.CharField(max_length=128, blank=True, default="", verbose_name="长*宽*高(m)")
    weight = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="整机重量")
    axle_load = models.CharField(max_length=128, blank=True, default="", verbose_name="前/后轴荷")
    wheel_load = models.CharField(max_length=128, blank=True, default="", verbose_name="前/后轮荷")
    center = models.CharField(max_length=255, blank=True, default="", verbose_name="质心参数")

    class Meta:
        db_table = "input_vehicle_basic"
        verbose_name = "车辆信息主表"
        verbose_name_plural = verbose_name
        ordering = ("-create_datetime", "id")

    def __str__(self):
        return f"{self.model_type}-{self.dispatch_number}"


class VehicleModule(SoftDeleteCoreModel):
    """
    车辆模块参数（子表）
    """

    basic_info = models.ForeignKey(
        VehicleBasic,
        on_delete=models.CASCADE,
        related_name="modules",
        db_constraint=False,
        verbose_name="车辆基础信息",
    )
    module_name = models.CharField(max_length=128, verbose_name="模块名称")
    module_param = models.CharField(max_length=128, verbose_name="模块参数")
    param_value = models.CharField(max_length=255, blank=True, default="", verbose_name="参数值")

    class Meta:
        db_table = "input_vehicle_module"
        verbose_name = "车辆模块参数"
        verbose_name_plural = verbose_name
        ordering = ("id",)

    def __str__(self):
        return f"{self.module_name}:{self.module_param}"
