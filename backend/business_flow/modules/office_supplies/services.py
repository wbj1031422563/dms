from types import SimpleNamespace

from django.core.exceptions import ValidationError
from django.db import close_old_connections, connection, transaction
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


def submit_requisition_for_agent(requisition_id: int, user) -> dict:
    """Submit one user-owned draft through the existing business flow logic.

    Agent Runtime uses this domain adapter instead of making a loopback HTTP
    request. The adapter deliberately reuses the same validation, transaction
    and flow-engine code as the regular REST endpoint.
    """
    from business_flow.modules.office_supplies.views import (
        _is_mysql_2006_gone_away,
        _run_flow_process_engine,
        _submit_for_approval,
    )

    close_old_connections()
    connection.ensure_connection()
    requisition = (
        OfficeSupplyRequisition.objects.select_related("flow_data")
        .prefetch_related("lines__supply")
        .filter(pk=requisition_id)
        .first()
    )
    if requisition is None:
        raise ValidationError("耗材领用申请不存在")
    if not getattr(user, "is_superuser", False) and requisition.applicant_id != user.id and requisition.creator_id != user.id:
        raise ValidationError("你无权提交这条耗材领用申请")
    if requisition.status != RequisitionStatus.DRAFT:
        raise ValidationError("仅待提交状态可提交审批")
    if not requisition.lines.exists():
        raise ValidationError("请先添加明细")
    validate_stock_for_requisition(requisition)

    flow_engine_id = None
    try:
        with transaction.atomic():
            response, flow_engine_id = _submit_for_approval(SimpleNamespace(user=user), requisition)
            if response is not None:
                detail = getattr(response, "data", None) or {}
                raise ValidationError(str(detail.get("msg") or "提交审批失败"))
    except Exception as exc:
        if _is_mysql_2006_gone_away(exc):
            raise ValidationError("数据库连接已中断，提交未完成，请稍后重试") from exc
        raise

    if flow_engine_id is not None:
        try:
            _run_flow_process_engine(flow_engine_id)
        except Exception as exc:
            if _is_mysql_2006_gone_away(exc):
                raise ValidationError("流程引擎连接已中断，申请已进入待处理状态，请到任务中心确认") from exc
            raise

    requisition.refresh_from_db()
    return {
        "id": requisition.id,
        "requisition_no": requisition.requisition_no,
        "status": requisition.status,
        "status_label": requisition.get_status_display(),
        "flow_data_id": requisition.flow_data_id,
        "stock_deducted": bool(requisition.stock_deducted),
        "target": {"path": "/office_supply_requisition", "query": {"requisition": requisition.id}},
    }
