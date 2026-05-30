from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from business_flow.modules.office_supplies.models import (
    OfficeSupply,
    OfficeSupplyRequisition,
    RequisitionStatus,
)


def generate_requisition_no() -> str:
    from django.utils import timezone as tz

    prefix = "LY" + tz.now().strftime("%Y%m%d")
    qs = OfficeSupplyRequisition.all_objects.filter(requisition_no__startswith=prefix).order_by(
        "requisition_no"
    )
    last = qs.last()
    if last:
        try:
            seq = int(last.requisition_no[len(prefix) :])
        except ValueError:
            seq = 0
    else:
        seq = 0
    return f"{prefix}{seq + 1:06d}"


def validate_stock_for_requisition(requisition: OfficeSupplyRequisition) -> None:
    """提交/审批前软校验：库存是否足够。"""
    lines = requisition.lines.select_related("supply").all()
    for line in lines:
        if line.supply.quantity < line.qty:
            raise ValidationError(
                f"耗材「{line.supply.name}」库存不足（当前 {line.supply.quantity}，申领 {line.qty}）"
            )


def deduct_stock_for_requisition(requisition: OfficeSupplyRequisition) -> None:
    """审批通过后扣减库存（幂等、行锁）。"""
    if requisition.stock_deducted:
        return
    with transaction.atomic():
        req = (
            OfficeSupplyRequisition.objects.select_for_update()
            .filter(pk=requisition.pk)
            .first()
        )
        if not req or req.stock_deducted:
            return
        lines = req.lines.select_related("supply").all()
        for line in lines:
            updated = (
                OfficeSupply.objects.select_for_update()
                .filter(id=line.supply_id, quantity__gte=line.qty, is_deleted=False)
                .update(quantity=F("quantity") - line.qty)
            )
            if not updated:
                supply = OfficeSupply.objects.get(pk=line.supply_id)
                raise ValidationError(
                    f"耗材「{supply.name}」库存不足，无法扣减"
                )
        req.stock_deducted = True
        req.deducted_at = timezone.now()
        req.status = RequisitionStatus.APPROVED
        req.save(update_fields=["stock_deducted", "deducted_at", "status", "update_datetime"])
