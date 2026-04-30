from django.conf import settings
from django.db import models
from django.db.models import Q

from dvadmin.utils.models import table_prefix
from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel


class OfficeSupplyCategory(models.IntegerChoices):
    """耗材类别（可控枚举）"""

    PEN = 10, "笔类"
    NOTEBOOK = 20, "本类"
    DESKTOP = 30, "桌面用品"
    AUX = 40, "辅助用品"
    FINANCE = 50, "财务用品"
    ARCHIVE = 60, "文件档案管理类"
    LOW_CONSUME = 70, "办公低耗品类"


class OfficeSupply(SoftDeleteCoreModel):
    """办公耗材台账"""

    category = models.PositiveSmallIntegerField(
        choices=OfficeSupplyCategory.choices,
        verbose_name="类别",
        help_text="类别",
    )
    name = models.CharField(max_length=128, verbose_name="名称", help_text="名称")
    brand = models.CharField(
        max_length=64, null=True, blank=True, verbose_name="品牌", help_text="品牌"
    )
    spec = models.CharField(
        max_length=128,
        null=True,
        blank=True,
        verbose_name="规格型号",
        help_text="规格型号",
    )
    quantity = models.IntegerField(default=0, verbose_name="当前库存", help_text="当前库存")
    unit = models.CharField(max_length=32, verbose_name="计量单位", help_text="计量单位")
    safety_stock = models.IntegerField(
        null=True,
        blank=True,
        verbose_name="安全库存下限",
        help_text="安全库存下限",
    )
    remark = models.CharField(
        max_length=255, null=True, blank=True, verbose_name="备注", help_text="备注"
    )

    class Meta:
        db_table = table_prefix + "office_supply"
        verbose_name = "办公耗材"
        verbose_name_plural = verbose_name
        ordering = ("category", "name", "id")
        constraints = [
            models.CheckConstraint(check=Q(quantity__gte=0), name="office_supply_qty_nonnegative"),
            models.UniqueConstraint(
                fields=("category", "name", "brand", "spec"),
                name="office_supply_natural_key",
                condition=Q(is_deleted=False),
            ),
        ]


class RequisitionStatus(models.IntegerChoices):
    DRAFT = 0, "待提交"
    IN_FLOW = 1, "审批中"
    APPROVED = 2, "已通过"
    REJECTED = 3, "已驳回"
    CANCELLED = 4, "已撤销"


class OfficeSupplyRequisition(SoftDeleteCoreModel):
    """耗材领用申请（头表）；不继承 FlowBaseModel，审批在 View 层手动触发。"""

    IS_FLOW = True

    requisition_no = models.CharField(
        max_length=64, unique=True, verbose_name="申请单号", help_text="申请单号"
    )
    applicant = models.ForeignKey(
        to=settings.AUTH_USER_MODEL,
        verbose_name="申领人",
        help_text="申领人",
        on_delete=models.PROTECT,
        db_constraint=False,
        related_name="office_supply_requisitions",
    )
    dept = models.ForeignKey(
        to="system.Dept",
        null=True,
        blank=True,
        verbose_name="申领部门",
        help_text="申领部门",
        on_delete=models.SET_NULL,
        db_constraint=False,
    )
    purpose = models.CharField(
        max_length=255, null=True, blank=True, verbose_name="用途说明", help_text="用途说明"
    )
    status = models.IntegerField(
        choices=RequisitionStatus.choices,
        default=RequisitionStatus.DRAFT,
        verbose_name="业务状态",
        help_text="业务状态",
    )
    stock_deducted = models.BooleanField(default=False, verbose_name="库存已扣减", help_text="库存已扣减")
    deducted_at = models.DateTimeField(
        null=True, blank=True, verbose_name="扣减时间", help_text="扣减时间"
    )
    flow_data = models.ForeignKey(
        "dvadmin3_flow.FlowData",
        null=True,
        blank=True,
        verbose_name="审批实例",
        help_text="审批实例",
        on_delete=models.SET_NULL,
        db_constraint=False,
        related_name="office_supply_requisitions",
    )

    class Meta:
        db_table = table_prefix + "office_supply_requisition"
        verbose_name = "耗材领用申请"
        verbose_name_plural = verbose_name
        ordering = ("-create_datetime",)


class OfficeSupplyRequisitionLine(SoftDeleteCoreModel):
    """领用申请明细"""

    requisition = models.ForeignKey(
        OfficeSupplyRequisition,
        verbose_name="领用申请",
        help_text="领用申请",
        on_delete=models.CASCADE,
        related_name="lines",
    )
    supply = models.ForeignKey(
        OfficeSupply,
        verbose_name="耗材",
        help_text="耗材",
        on_delete=models.PROTECT,
        db_constraint=False,
        related_name="requisition_lines",
    )
    category_snapshot = models.PositiveSmallIntegerField(
        choices=OfficeSupplyCategory.choices,
        verbose_name="类别快照",
        help_text="提交时类别快照",
    )
    qty = models.IntegerField(verbose_name="申领数量", help_text="申领数量")
    remark = models.CharField(
        max_length=255, null=True, blank=True, verbose_name="行备注", help_text="行备注"
    )

    class Meta:
        db_table = table_prefix + "office_supply_requisition_line"
        verbose_name = "耗材领用申请明细"
        verbose_name_plural = verbose_name
        constraints = [
            models.CheckConstraint(check=Q(qty__gt=0), name="office_supply_req_line_qty_positive"),
        ]
