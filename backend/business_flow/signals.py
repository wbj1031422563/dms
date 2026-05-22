"""
business_flow 信号：办公耗材领用与 dvadmin3_flow 的衔接。
"""

from django.contrib.contenttypes.models import ContentType
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from business_flow.modules.office_supplies.models import (
    OfficeSupplyRequisition,
    RequisitionStatus,
)
from business_flow.modules.office_supplies.services import (
    deduct_stock_for_requisition,
    validate_stock_for_requisition,
)
from dvadmin3_flow.models import FlowData, FlowRecord


def _requisition_ct():
    return ContentType.objects.get_for_model(OfficeSupplyRequisition)


@receiver(pre_save, sender=FlowData)
def office_supply_flowdata_validate_before_pass(sender, instance, **kwargs):
    """审批流将 FlowData 置为「审核通过」前，硬校验库存，避免无法扣减仍标记通过。"""
    if not instance.pk:
        return
    try:
        old = FlowData.objects.get(pk=instance.pk)
    except FlowData.DoesNotExist:
        return
    if old.status != 0 or instance.status != 1:
        return
    if instance.flow_info.content_type_id != _requisition_ct().id:
        return
    req = OfficeSupplyRequisition.objects.filter(flow_data=instance).first()
    if req and not req.stock_deducted:
        validate_stock_for_requisition(req)


@receiver(post_save, sender=FlowData)
def office_supply_flowdata_sync_requisition(sender, instance, **kwargs):
    """FlowData 终审态：通过则扣减库存；撤销则同步领用单为已撤销。"""
    if instance.flow_info.content_type_id != _requisition_ct().id:
        return
    req = OfficeSupplyRequisition.objects.filter(flow_data=instance).first()
    if not req:
        return

    if instance.status == 1 and not req.stock_deducted:
        deduct_stock_for_requisition(req)

    if (
        instance.status == 3
        and req.status == RequisitionStatus.IN_FLOW
        and not req.stock_deducted
    ):
        OfficeSupplyRequisition.objects.filter(pk=req.pk).update(
            status=RequisitionStatus.CANCELLED
        )


@receiver(post_save, sender=FlowRecord)
def office_supply_flowrecord_reject_sync(sender, instance, **kwargs):
    """
    驳回时流程引擎未必更新 FlowData 状态，在此同步领用单与 FlowData。
    """
    if instance.status != 2:
        return
    fd = instance.flow_data
    if not fd or fd.flow_info.content_type_id != _requisition_ct().id:
        return
    req = OfficeSupplyRequisition.objects.filter(flow_data=fd).first()
    if (
        not req
        or req.stock_deducted
        or req.status != RequisitionStatus.IN_FLOW
    ):
        return
    OfficeSupplyRequisition.objects.filter(pk=req.pk).update(
        status=RequisitionStatus.REJECTED
    )
    FlowData.objects.filter(pk=fd.pk, status=0).update(
        status=2,
        completed_time=timezone.now(),
    )
