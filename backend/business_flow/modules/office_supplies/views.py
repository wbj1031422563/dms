from __future__ import annotations

import datetime
import re
from urllib.parse import quote

from django.contrib.contenttypes.models import ContentType
from django.db import close_old_connections, connection, transaction
from django.db.models import Q
from django.db.utils import OperationalError
from django.http import HttpResponse
from drf_yasg.utils import swagger_auto_schema
from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request

from business_flow.modules.office_supplies.modelFiter import (
    OfficeSupplyFilter,
    OfficeSupplyRequisitionFilter,
)
from business_flow.modules.office_supplies.dict_category import (
    office_supply_category_import_label_map,
    office_supply_category_label,
)
from business_flow.modules.office_supplies.models import (
    OfficeSupply,
    OfficeSupplyRequisition,
    RequisitionStatus,
)
from business_flow.modules.office_supplies.serializers import (
    OfficeSupplyExportSerializer,
    OfficeSupplyImportSerializer,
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
from dvadmin.utils.json_response import DetailResponse, ErrorResponse, SuccessResponse
from dvadmin.utils.request_util import get_verbose_name
from dvadmin.utils.soft_delete_viewset import SoftDeleteViewSet
from dvadmin.system.models import DownloadCenter, MenuButton, RoleMenuButtonPermission
from dvadmin.system.tasks import async_export_data
from dvadmin3_flow.base_model import FlowBaseModel
from dvadmin3_flow.models import FlowAuditUsers, FlowData, FlowInfo, FlowNode, FlowRecord

_MYSQL_GONE_AWAY_MSG = (
    "数据库连接已中断（MySQL 2006，MySQL server has gone away）。请稍后重试。"
    "若反复出现，请检查 MySQL 服务与网络、wait_timeout / max_allowed_packet，以及本机与 192.168.8.222 之间的数据库连接。"
)

_FLOW_DATA_STATUS_LABEL = {
    0: "进行中",
    1: "审核通过",
    2: "审核驳回",
    3: "审核撤销",
}


def _requisition_flow_status_label(req: OfficeSupplyRequisition) -> str:
    fd = req.flow_data
    if fd is None:
        return "未发起"
    return _FLOW_DATA_STATUS_LABEL.get(fd.status, str(fd.status))


def _requisition_export_flat_data(queryset):
    """每条领用明细一行，头表字段在每行重复。"""
    rows: list[dict] = []
    for req in queryset.order_by("-create_datetime", "id"):
        applicant = req.applicant
        applicant_name = ""
        if applicant is not None:
            applicant_name = getattr(applicant, "name", None) or getattr(
                applicant, "username", ""
            ) or ""
        dept_name = ""
        if req.dept_id:
            dept_name = getattr(req.dept, "name", None) or ""
        desc = getattr(req, "description", None) or ""
        base = {
            "requisition_no": req.requisition_no,
            "applicant_name": applicant_name,
            "dept_name": dept_name,
            "status_display": req.get_status_display(),
            "purpose": req.purpose or "",
            "description": desc,
            "flow_status_label": _requisition_flow_status_label(req),
            "stock_deducted_label": "是" if req.stock_deducted else "否",
            "deducted_at": (
                req.deducted_at.strftime("%Y-%m-%d %H:%M:%S")
                if req.deducted_at
                else ""
            ),
            "create_datetime": (
                req.create_datetime.strftime("%Y-%m-%d %H:%M:%S")
                if req.create_datetime
                else ""
            ),
        }
        active_lines = [
            ln for ln in req.lines.all() if not getattr(ln, "is_deleted", False)
        ]
        if not active_lines:
            rows.append(
                {
                    **base,
                    "supply_name": "",
                    "category_snapshot_display": "",
                    "supply_brand": "",
                    "supply_spec": "",
                    "qty": "",
                    "line_remark": "",
                }
            )
            continue
        for line in active_lines:
            sup = line.supply
            rows.append(
                {
                    **base,
                    "supply_name": sup.name if sup else "",
                    "category_snapshot_display": office_supply_category_label(
                        line.category_snapshot
                    ),
                    "supply_brand": (sup.brand if sup and sup.brand else "") or "",
                    "supply_spec": (sup.spec if sup and sup.spec else "") or "",
                    "qty": line.qty,
                    "line_remark": line.remark or "",
                }
            )
    return rows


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


def _office_supply_category_import_choices():
    return {
        "title": "类别",
        "choices": {"data": office_supply_category_import_label_map()},
    }


class OfficeSupplyViewSet(SoftDeleteViewSet):
    """办公耗材台账（CRUD + 软删 + 导入导出）。"""

    queryset = OfficeSupply.objects.all()
    serializer_class = OfficeSupplySerializer
    create_serializer_class = OfficeSupplySerializer
    update_serializer_class = OfficeSupplySerializer
    filterset_class = OfficeSupplyFilter
    search_fields = ("name", "brand", "spec", "remark")

    import_serializer_class = OfficeSupplyImportSerializer
    import_field_dict = {
        "category": _office_supply_category_import_choices(),
        "name": "名称",
        "brand": "品牌",
        "spec": "规格型号",
        "quantity": "当前库存",
        "unit": "计量单位",
        "safety_stock": "安全库存下限",
        "remark": "备注",
    }
    export_field_label = {
        "category_display": "类别",
        "name": "名称",
        "brand": "品牌",
        "spec": "规格型号",
        "quantity": "当前库存",
        "unit": "计量单位",
        "safety_stock": "安全库存下限",
        "remark": "备注",
    }
    export_serializer_class = OfficeSupplyExportSerializer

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
        cat = (request.query_params.get("category") or "").strip()
        if cat:
            qs = qs.filter(category=cat)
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


def _requisition_request_has_full_data_scope(request: Request) -> bool:
    """
    与 DataLevelPermissionsFilter 一致：当前请求路径、方法对应的菜单按钮上，
    用户角色是否配置了「全部数据权限」(data_range=3)。
    """
    user = request.user
    if not getattr(user, "is_authenticated", False) or not hasattr(user, "role"):
        return False
    api = request.path
    method_list = ["GET", "POST", "PUT", "DELETE", "OPTIONS"]
    try:
        method_idx = method_list.index(request.method)
    except ValueError:
        method_idx = 0
    _pk = request.parser_context.get("kwargs", {}).get("pk")
    re_api = api
    if _pk:
        re_api = re.sub(str(_pk), "{id}", api)
    role_id_list = user.role.values_list("id", flat=True)
    menu_button_ids = MenuButton.objects.filter(api=re_api, method=method_idx).values_list(
        "id", flat=True
    )
    if not menu_button_ids:
        return False
    return RoleMenuButtonPermission.objects.filter(
        role__in=role_id_list,
        role__status=1,
        menu_button_id__in=menu_button_ids,
        data_range=3,
    ).exists()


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
        "creator__name",
        "creator__username",
    )

    export_field_label = {
        "requisition_no": "申请单号",
        "applicant_name": "领用人",
        "dept_name": "申领部门",
        "status_display": "业务状态",
        "purpose": "用途说明",
        "description": "描述",
        "flow_status_label": "流程状态",
        "stock_deducted_label": "库存已扣减",
        "deducted_at": "扣减时间",
        "create_datetime": "创建时间",
        "supply_name": "耗材名称",
        "category_snapshot_display": "明细类别",
        "supply_brand": "品牌",
        "supply_spec": "规格型号",
        "qty": "申领数量",
        "line_remark": "明细备注",
    }
    export_serializer_class = None

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self.request.user, "is_superuser", False) or _requisition_request_has_full_data_scope(
            self.request
        ):
            return qs.select_related("applicant", "dept", "flow_data", "creator").prefetch_related(
                "lines__supply"
            )
        user = self.request.user
        return (
            qs.filter(Q(applicant=user) | Q(creator=user))
            .select_related("applicant", "dept", "flow_data", "creator")
            .prefetch_related("lines__supply")
        )

    @swagger_auto_schema(operation_summary="导出（含领用明细，按明细分行）")
    @action(methods=["get"], detail=False)
    def export_data(self, request: Request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        data = _requisition_export_flat_data(queryset)
        try:
            async_export_data.delay(
                data,
                str(
                    f"导出{get_verbose_name(queryset)}-{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}.xlsx"
                ),
                DownloadCenter.objects.create(
                    creator=request.user,
                    task_name=f"{get_verbose_name(queryset)}数据导出任务",
                    dept_belong_id=request.user.dept_id,
                ).pk,
                self.export_field_label,
            )
            return SuccessResponse(msg="导出任务已创建，请前往「下载中心」等待下载")
        except Exception:
            pass
        response = HttpResponse(content_type="application/msexcel")
        response["Access-Control-Expose-Headers"] = "Content-Disposition"
        response["content-disposition"] = (
            f'attachment;filename={quote(str(f"导出{get_verbose_name(queryset)}.xlsx"))}'
        )
        wb = Workbook()
        ws = wb.active
        header_data = ["序号", *self.export_field_label.values()]
        hidden_header = ["#", *self.export_field_label.keys()]
        df_len_max = [self.get_string_len(ele) for ele in header_data]
        row = get_column_letter(len(self.export_field_label) + 1)
        column = 1
        ws.append(header_data)
        for index, results in enumerate(data):
            results_list = []
            for h_index, h_item in enumerate(hidden_header):
                for key, val in results.items():
                    if key == h_item:
                        if val is None or val == "":
                            results_list.append("")
                        else:
                            results_list.append(val)
                        result_column_width = self.get_string_len(val)
                        if h_index != 0 and result_column_width > df_len_max[h_index]:
                            df_len_max[h_index] = result_column_width
            ws.append([index + 1, *results_list])
            column += 1
        for index, width in enumerate(df_len_max):
            ws.column_dimensions[get_column_letter(index + 1)].width = width
        tab = Table(displayName="Table", ref=f"A1:{row}{column}")
        style = TableStyleInfo(
            name="TableStyleLight11",
            showFirstColumn=True,
            showLastColumn=True,
            showRowStripes=True,
            showColumnStripes=True,
        )
        tab.tableStyleInfo = style
        ws.add_table(tab)
        wb.save(response)
        return response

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
        target = self.get_object()

        flow_engine_id: int | None = None
        try:
            with transaction.atomic():
                # 先锁住申请单再检查状态，避免双击或重试请求同时通过 DRAFT 检查，
                # 从而重复创建 FlowData/FlowRecord。
                requisition = self.get_queryset().select_for_update().get(pk=target.pk)
                if requisition.status != RequisitionStatus.DRAFT:
                    return ErrorResponse(msg="仅待提交状态可提交审批")
                if not requisition.lines.exists():
                    return ErrorResponse(msg="请先添加明细")
                validate_stock_for_requisition(requisition)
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
