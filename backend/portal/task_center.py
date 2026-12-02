"""统一任务中心的第一版只读聚合层。

任务中心不重新实现业务流程，而是把现有流程引擎和业务单据整理为
门户可以稳定消费的任务 DTO。业务系统仍然拥有最终状态和数据权限。
"""

from __future__ import annotations

from collections.abc import Iterable

from django.db.models import Q, Prefetch
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.views import APIView, exception_handler

from business_flow.modules.office_supplies.models import OfficeSupplyRequisition
from dvadmin.utils.json_response import DetailResponse
from dvadmin3_flow.models import FlowData, FlowRecord


TASK_TABS = {"pending", "initiated", "completed"}
DEFAULT_LIMIT = 20
MAX_LIMIT = 100
MAX_OFFSET = 10_000
FLOW_STATUS_LABELS = {
    0: "进行中",
    1: "已通过",
    2: "已驳回",
    3: "已撤销",
}


class TaskCenterQuery(serializers.Serializer):
    tab = serializers.ChoiceField(choices=sorted(TASK_TABS), default="pending")
    limit = serializers.IntegerField(min_value=1, max_value=MAX_LIMIT, default=DEFAULT_LIMIT)
    offset = serializers.IntegerField(min_value=0, max_value=MAX_OFFSET, default=0)
    source = serializers.CharField(max_length=64, required=False, allow_blank=True)


def _display_name(user) -> str:
    return (getattr(user, "name", None) or getattr(user, "username", None) or "未知用户").strip()


def _iso(value):
    return value.isoformat() if value else None


def _user_scope_filter(user) -> Q:
    """与 dvadmin3-flow 的待办判定保持一致。"""

    role_ids = list(user.role.filter(status=True).values_list("id", flat=True))
    scope = Q(flowrecord__pre_user__id=user.id)
    if role_ids:
        scope |= Q(flowrecord__pre_role__id__in=role_ids)
    if getattr(user, "dept_id", None):
        scope |= Q(flowrecord__pre_dept__id=user.dept_id)
    return scope


def _flow_records(flow: FlowData) -> list[FlowRecord]:
    records = getattr(flow, "_portal_flow_records", None)
    if records is not None:
        return list(records)
    return list(
        FlowRecord.objects.filter(flow_data_id=flow.id)
        .prefetch_related("pre_user", "pre_role", "pre_dept")
        .order_by("-create_datetime")
    )


def _business_target(flow: FlowData, requisitions_by_flow: dict[int, OfficeSupplyRequisition]):
    content = flow.pre_change_content or {}
    business_id = content.get("id")
    requisition = requisitions_by_flow.get(flow.id)
    if requisition is None and business_id:
        try:
            requisition = OfficeSupplyRequisition.objects.filter(pk=int(business_id)).first()
        except (TypeError, ValueError):
            requisition = None
    if requisition is not None:
        return {
            "kind": "office_supply_requisition",
            "id": requisition.id,
            "label": "耗材领用申请",
            "path": "/office_supply_requisition",
            "query": {"requisition_id": str(requisition.id)},
        }
    return {
        "kind": "flow_data",
        "id": flow.id,
        "label": flow.models_name or "流程实例",
        "path": "/flowTodo",
        "query": {"flow_id": str(flow.id)},
    }


def _flow_task(flow: FlowData, tab: str, requisitions_by_flow: dict[int, OfficeSupplyRequisition]):
    records = _flow_records(flow)
    latest = records[0] if records else None
    target = _business_target(flow, requisitions_by_flow)
    pending = flow.status == 0 and any(record.status == 0 for record in records)
    status = "pending" if pending else "completed"
    if tab == "initiated":
        status = "in_progress" if flow.status == 0 else "completed"
    source = getattr(flow.flow_info, "name", None) or target["label"]
    latest_assignees: list[str] = []
    if latest is not None:
        latest_assignees.extend(_display_name(user) for user in latest.pre_user.all())
        latest_assignees.extend(role.name for role in latest.pre_role.all())
        latest_assignees.extend(dept.name for dept in latest.pre_dept.all())
    return {
        "id": f"flow:{flow.id}",
        "task_type": "approval",
        "source": source,
        "title": flow.name or "未命名流程",
        "summary": f"流程编号 {flow.no}",
        "status": status,
        "status_label": FLOW_STATUS_LABELS.get(flow.status, "未知状态"),
        "created_at": _iso(flow.create_datetime),
        "updated_at": _iso(flow.update_datetime),
        "completed_at": _iso(flow.completed_time),
        "actor": {
            "id": flow.start_user_id,
            "name": _display_name(flow.start_user) if flow.start_user else "未知用户",
        },
        "assignees": latest_assignees,
        "target": target,
        "flow_id": flow.id,
        "can_handle": pending and tab == "pending",
    }


def _draft_task(requisition: OfficeSupplyRequisition):
    target = {
        "kind": "office_supply_requisition",
        "id": requisition.id,
        "label": "耗材领用申请",
        "path": "/office_supply_requisition",
        "query": {"requisition_id": str(requisition.id)},
    }
    actor = requisition.applicant or requisition.creator
    return {
        "id": f"business:office-supply:{requisition.id}",
        "task_type": "business",
        "source": "耗材领用",
        "title": f"耗材领用申请 {requisition.requisition_no}",
        "summary": requisition.purpose or "待提交申请",
        "status": "draft",
        "status_label": requisition.get_status_display(),
        "created_at": _iso(requisition.create_datetime),
        "updated_at": _iso(requisition.update_datetime),
        "completed_at": None,
        "actor": {"id": actor.id if actor else None, "name": _display_name(actor) if actor else "未知用户"},
        "assignees": [],
        "target": target,
        "flow_id": requisition.flow_data_id,
        "can_handle": False,
    }


def _flow_queryset(tab: str, user):
    records = Prefetch(
        "flowrecord_set",
        queryset=FlowRecord.objects.order_by("-create_datetime").prefetch_related(
            "pre_user", "pre_role", "pre_dept"
        ),
        to_attr="_portal_flow_records",
    )
    qs = FlowData.objects.select_related("flow_info", "start_user").prefetch_related(records)
    if tab == "pending":
        return qs.filter(_user_scope_filter(user), flowrecord__status=0).distinct().order_by(
            "-update_datetime", "-create_datetime", "-id"
        )
    if tab == "completed":
        return qs.filter(flowrecord__flowauditusers__audit_user_id=user.id).distinct().order_by(
            "-update_datetime", "-create_datetime", "-id"
        )
    return qs.filter(start_user=user).order_by("-update_datetime", "-create_datetime", "-id")


def _flow_source_filter(queryset, source: str):
    needle = str(source or "").strip()
    if not needle:
        return queryset
    return queryset.filter(
        Q(name__icontains=needle)
        | Q(models_name__icontains=needle)
        | Q(flow_info__name__icontains=needle)
    )


def _draft_source_filter(queryset, source: str):
    needle = str(source or "").strip()
    if not needle:
        return queryset
    return queryset.filter(Q(requisition_no__icontains=needle) | Q(purpose__icontains=needle))


def _sort_tasks(items: Iterable[dict]) -> list[dict]:
    return sorted(items, key=lambda item: item.get("updated_at") or item.get("created_at") or "", reverse=True)


def build_task_center(user, tab: str, source: str = "") -> dict:
    flow_queryset = _flow_queryset(tab, user)
    flow_ids = list(flow_queryset.values_list("id", flat=True))
    requisitions_by_flow = {
        req.flow_data_id: req
        for req in OfficeSupplyRequisition.objects.filter(flow_data_id__in=flow_ids).select_related(
            "applicant", "creator"
        )
    }
    items = [_flow_task(flow, tab, requisitions_by_flow) for flow in flow_queryset]

    if tab == "initiated":
        # 待提交的耗材草稿尚未进入流程引擎，也要能从统一任务中心继续处理。
        draft_queryset = OfficeSupplyRequisition.objects.filter(
            Q(applicant=user) | Q(creator=user), status=0, flow_data__isnull=True
        ).select_related("applicant", "creator")
        items.extend(_draft_task(requisition) for requisition in draft_queryset)

    if source.strip():
        needle = source.strip().lower()
        items = [item for item in items if needle in item["source"].lower()]

    all_items = _sort_tasks(items)
    counts = {
        "pending": _flow_queryset("pending", user).count(),
        "initiated": _flow_queryset("initiated", user).count()
        + OfficeSupplyRequisition.objects.filter(
            Q(applicant=user) | Q(creator=user), status=0, flow_data__isnull=True
        ).count(),
        "completed": _flow_queryset("completed", user).count(),
    }
    return {"items": all_items, "counts": counts}


def build_task_center_page(user, tab: str, source: str = "", *, offset: int = 0, limit: int = DEFAULT_LIMIT) -> dict:
    """Build one task page without materializing the user's entire task set."""
    offset = min(max(0, int(offset or 0)), MAX_OFFSET)
    limit = max(1, min(int(limit or DEFAULT_LIMIT), MAX_LIMIT))
    candidate_size = offset + limit
    flow_queryset = _flow_source_filter(_flow_queryset(tab, user), source)
    flow_page = list(flow_queryset[:candidate_size])
    flow_ids = [flow.id for flow in flow_page]
    requisitions_by_flow = {
        req.flow_data_id: req
        for req in OfficeSupplyRequisition.objects.filter(flow_data_id__in=flow_ids).select_related(
            "applicant", "creator"
        )
    }
    items = [_flow_task(flow, tab, requisitions_by_flow) for flow in flow_page]

    draft_queryset = OfficeSupplyRequisition.objects.filter(
        Q(applicant=user) | Q(creator=user), status=0, flow_data__isnull=True
    ).select_related("applicant", "creator").order_by("-update_datetime", "-create_datetime", "-id")
    if tab == "initiated":
        items.extend(
            _draft_task(requisition)
            for requisition in _draft_source_filter(draft_queryset, source)[:candidate_size]
        )

    counts = {
        "pending": _flow_source_filter(_flow_queryset("pending", user), source).count(),
        "initiated": _flow_source_filter(_flow_queryset("initiated", user), source).count()
        + _draft_source_filter(draft_queryset, source).count(),
        "completed": _flow_source_filter(_flow_queryset("completed", user), source).count(),
    }
    all_items = _sort_tasks(items)
    total = counts[tab]
    return {
        "items": all_items[offset : offset + limit],
        "counts": counts,
        "offset": offset,
        "limit": limit,
        "total": total,
        "has_more": offset + limit < total,
    }


class PortalTaskCenterView(APIView):
    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    def get_exception_handler(self):
        # 任务列表会根据 HTTP 状态决定是否清除缓存，不能把认证/参数错误折叠成 200。
        return exception_handler

    def get(self, request):
        query = TaskCenterQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        values = query.validated_data
        payload = build_task_center_page(
            request.user,
            values["tab"],
            values.get("source", ""),
            offset=values["offset"],
            limit=values["limit"],
        )
        data = {
            "items": payload["items"],
            "counts": payload["counts"],
            "tab": values["tab"],
            "offset": payload["offset"],
            "limit": payload["limit"],
            "has_more": payload["has_more"],
            "total": payload["total"],
        }
        response = DetailResponse(data=data)
        response["Cache-Control"] = "private, no-store"
        return response
