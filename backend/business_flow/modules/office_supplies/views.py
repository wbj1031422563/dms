from django.contrib.contenttypes.models import ContentType
from django.db import close_old_connections, connection, transaction
from django.db.models import Q
from django.db.utils import OperationalError
from drf_yasg.utils import swagger_auto_schema
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request

from business_flow.modules.office_supplies.modelFiter import (
    OfficeSupplyFilter,
    OfficeSupplyRequisitionFilter,
)
from business_flow.modules.office_supplies.models import (
    OfficeSupply,
    OfficeSupplyRequisition,
    RequisitionStatus,
)
from business_flow.modules.office_supplies.serializers import (
    OfficeSupplyOptionSerializer,
    OfficeSupplyRequisitionCreateUpdateSerializer,
    OfficeSupplyRequisitionDetailSerializer,
    OfficeSupplyRequisitionListSerializer,
    OfficeSupplySerializer,
)
from business_flow.modules.office_supplies.services import (
    deduct_stock_for_requisition,
    validate_stock_for_requisition,
)
from dvadmin.utils.json_response import DetailResponse, ErrorResponse
from dvadmin.utils.soft_delete_viewset import SoftDeleteViewSet
from dvadmin3_flow.base_model import FlowBaseModel
from dvadmin3_flow.models import FlowAuditUsers, FlowData, FlowInfo, FlowNode, FlowRecord

_MYSQL_GONE_AWAY_MSG = (
    "数据库连接已中断（MySQL 2006，MySQL server has gone away）。请稍后重试。"
    "若反复出现，请检查 MySQL 服务与网络、wait_timeout / max_allowed_packet，以及本机与 192.168.8.222 之间的数据库连接。"
)


def _is_mysql_2006_gone_away(exc: BaseException) -> bool:
    """识别连接断开：部分驱动下 str(e) 为 (2006, '')。"""
    seen: set[int] = set()
    e: BaseException | None = exc
    while e is not None and id(e) not in seen:
        seen.add(id(e))
        if isinstance(e, OperationalError) and e.args:
            if e.args[0] in (2006, "2006"):
                return True
        text = str(e).strip()
        if text.startswith("(2006,") or text == "(2006, '')":
            return True
        e = e.__cause__
    return False


def _run_flow_process_engine(flow_data_id: int) -> None:
    """
    流程引擎在 FlowBaseModel 内会大量递归访问库；与领用单写入放在同一长事务中
    易触发 MySQL 2006。在事务提交后、用新连接执行，并对 2006 做一次重试。
    """
    for attempt in range(2):
        close_old_connections()
        connection.ensure_connection()
        try:
            FlowBaseModel.process_engine(flow_data_id)
            return
        except Exception as e:
            if attempt == 0 and _is_mysql_2006_gone_away(e):
                continue
            raise


def _submit_for_approval(
    request: Request, requisition: OfficeSupplyRequisition
) -> tuple[ErrorResponse | None, int | None]:
    """
    持久化流程起点与领用单状态；不调用 process_engine（由 submit 在事务提交后执行）。

    返回 (错误响应, 待启动引擎的 flow_data_id)；无流程时为 (None, None)。
    """
    content_type = ContentType.objects.get_for_model(OfficeSupplyRequisition)
    flow_info = FlowInfo.objects.filter(
        content_type=content_type, operation="create", status=1, is_deleted=False
    ).first()
    user = request.user

    if not flow_info:
        with transaction.atomic():
            validate_stock_for_requisition(requisition)
            deduct_stock_for_requisition(requisition)
        return None, None

    start_node = FlowNode.objects.filter(flow_info=flow_info, node_type="Start").first()
    if not start_node:
        return ErrorResponse(msg="流程未配置开始节点，无法提交"), None

    flow_data = FlowData.objects.create(
        flow_info=flow_info,
        name=f"{user.name}发起的{flow_info.name}的流程",
        models_name=content_type.name,
        start_user=user,
        creator=user,
        handler=user,
        modifier=str(user.id),
        dept_belong_id=str(user.dept_id) if user.dept_id else None,
        # 与 FlowInfo.operation=create 一致；待办里「操作类型」通常读 pre_change_content.type（勿写 update 以免显示成「修改」）
        pre_change_content={
            "type": "create",
            "id": requisition.id,
            "update_fields": {},
        },
        current_node=start_node.node_dict,
    )
    requisition.flow_data = flow_data
    requisition.status = RequisitionStatus.IN_FLOW
    requisition.modifier = str(user.id)
    requisition.save(update_fields=["flow_data", "status", "modifier", "update_datetime"])

    flow_record = FlowRecord.objects.create(
        flow_data=flow_data,
        current_node_id=start_node.node_id,
        type=start_node.node_type,
        status=1,
        parent_node_id=start_node.parent.node_id if start_node.parent else None,
    )
    flow_record.pre_user.set([user.id])
    FlowAuditUsers.objects.create(
        flow_record=flow_record,
        audit_user=user,
        status=1,
        description="自动审核通过",
    )
    return None, flow_data.id


class OfficeSupplyViewSet(SoftDeleteViewSet):
    """办公耗材台账（CRUD + 软删）。"""

    queryset = OfficeSupply.objects.all()
    serializer_class = OfficeSupplySerializer
    create_serializer_class = OfficeSupplySerializer
    update_serializer_class = OfficeSupplySerializer
    filterset_class = OfficeSupplyFilter
    search_fields = ("name", "brand", "spec", "remark")

    @swagger_auto_schema(operation_summary="耗材下拉（领用单选耗材，仅需登录）")
    @action(
        detail=False,
        methods=["get"],
        url_path="options",
        permission_classes=[IsAuthenticated],
    )
    def options(self, request):
        """
        支持 query：
        - category：分类编码，与 search 组合做级联筛选；
        - search：名称/品牌/规格模糊；
        - ids：逗号分隔主键，用于编辑回显时保证已选耗材出现在列表中；
        - limit：默认 80，最大 2000。
        """
        limit = int(request.query_params.get("limit") or 80)
        limit = min(max(limit, 1), 2000)
        qs = OfficeSupply.objects.filter(is_deleted=False)
        cat = request.query_params.get("category")
        if cat is not None and str(cat).strip() != "":
            try:
                qs = qs.filter(category=int(cat))
            except (TypeError, ValueError):
                pass
        search = (request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(
                Q(name__icontains=search)
                | Q(brand__icontains=search)
                | Q(spec__icontains=search)
            )
        ordered = qs.order_by("category", "name", "id")
        rows = list(ordered[:limit])

        raw_ids = (request.query_params.get("ids") or "").strip()
        extra_pks = []
        if raw_ids:
            for p in raw_ids.split(","):
                try:
                    extra_pks.append(int(p.strip()))
                except ValueError:
                    continue
        if extra_pks:
            seen = {r.id for r in rows}
            for obj in OfficeSupply.objects.filter(is_deleted=False, pk__in=extra_pks):
                if obj.id not in seen:
                    rows.insert(0, obj)
                    seen.add(obj.id)
            rows = rows[:limit]

        ser = OfficeSupplyOptionSerializer(rows, many=True)
        return DetailResponse(data=ser.data, msg="获取成功")


class OfficeSupplyRequisitionViewSet(SoftDeleteViewSet):
    """耗材领用申请。"""

    queryset = OfficeSupplyRequisition.objects.all()
    serializer_class = OfficeSupplyRequisitionListSerializer
    create_serializer_class = OfficeSupplyRequisitionCreateUpdateSerializer
    update_serializer_class = OfficeSupplyRequisitionCreateUpdateSerializer
    retrieve_serializer_class = OfficeSupplyRequisitionDetailSerializer
    filterset_class = OfficeSupplyRequisitionFilter
    search_fields = (
        "requisition_no",
        "purpose",
        "description",
        "applicant__name",
        "applicant__username",
        "dept__name",
    )

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self.request.user, "is_superuser", False):
            return qs.select_related("applicant", "dept", "flow_data").prefetch_related(
                "lines__supply"
            )
        return (
            qs.filter(applicant=self.request.user)
            .select_related("applicant", "dept", "flow_data")
            .prefetch_related("lines__supply")
        )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.status != RequisitionStatus.DRAFT:
            return ErrorResponse(msg="仅待提交状态可删除")
        return super().destroy(request, *args, **kwargs)

    @swagger_auto_schema(operation_summary="提交审批")
    @action(methods=["post"], detail=True)
    def submit(self, request, pk=None, *args, **kwargs):
        # 避免复用已被服务端关闭的空闲连接；必要时重建连接再查库
        close_old_connections()
        connection.ensure_connection()
        requisition = self.get_object()
        if requisition.status != RequisitionStatus.DRAFT:
            return ErrorResponse(msg="仅待提交状态可提交审批")
        if not requisition.lines.exists():
            return ErrorResponse(msg="请先添加明细")
        try:
            validate_stock_for_requisition(requisition)
        except Exception as e:
            if _is_mysql_2006_gone_away(e):
                return ErrorResponse(msg=_MYSQL_GONE_AWAY_MSG)
            return ErrorResponse(msg=str(e))

        flow_engine_id: int | None = None
        try:
            with transaction.atomic():
                resp, flow_engine_id = _submit_for_approval(request, requisition)
                if resp is not None:
                    return resp
        except Exception as e:
            if _is_mysql_2006_gone_away(e):
                return ErrorResponse(msg=_MYSQL_GONE_AWAY_MSG)
            return ErrorResponse(msg=str(e))

        if flow_engine_id is not None:
            try:
                _run_flow_process_engine(flow_engine_id)
            except Exception as e:
                if _is_mysql_2006_gone_away(e):
                    return ErrorResponse(msg=_MYSQL_GONE_AWAY_MSG)
                return ErrorResponse(msg=str(e))

        requisition.refresh_from_db()
        ser = OfficeSupplyRequisitionDetailSerializer(
            requisition, context={"request": request}
        )
        return DetailResponse(data=ser.data, msg="提交成功")

    @swagger_auto_schema(operation_summary="撤销申请（审批中，发起人）")
    @action(methods=["post"], detail=True)
    def cancel(self, request, pk=None, *args, **kwargs):
        """
        发起人撤销审批中的领用单：将当前待审 FlowRecord 置为审核撤销，
        由 FlowRecord.save 触发 process_engine，FlowData 终态与领用单状态由既有 signal 同步。
        """
        close_old_connections()
        connection.ensure_connection()
        requisition = self.get_object()
        if requisition.status != RequisitionStatus.IN_FLOW:
            return ErrorResponse(msg="仅审批中状态可撤销申请")
        if requisition.stock_deducted:
            return ErrorResponse(msg="库存已处理，无法撤销")
        fd = requisition.flow_data
        if not fd:
            return ErrorResponse(msg="未关联审批实例，无法撤销")
        if fd.status != 0:
            return ErrorResponse(msg="流程已结束，无法撤销")

        user = request.user
        if not getattr(user, "is_superuser", False):
            if fd.start_user_id != getattr(user, "id", None):
                return ErrorResponse(msg="仅发起人可撤销申请")

        flow_record = (
            FlowRecord.objects.filter(flow_data_id=fd.id, status=0)
            .order_by("-create_datetime")
            .first()
        )
        if not flow_record:
            return ErrorResponse(msg="当前没有可撤销的审批节点")

        try:
            flow_record.status = 3
            flow_record.save()
            FlowAuditUsers.objects.create(
                flow_record=flow_record,
                audit_user=user,
                status=3,
                description="发起人撤销申请",
            )
        except Exception as e:
            if _is_mysql_2006_gone_away(e):
                return ErrorResponse(msg=_MYSQL_GONE_AWAY_MSG)
            return ErrorResponse(msg=str(e))

        requisition.refresh_from_db()
        ser = OfficeSupplyRequisitionDetailSerializer(
            requisition, context={"request": request}
        )
        return DetailResponse(data=ser.data, msg="已撤销申请")
