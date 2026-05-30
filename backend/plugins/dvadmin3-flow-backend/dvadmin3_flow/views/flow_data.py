from django.contrib.contenttypes.models import ContentType
from django.db.models import Q, F
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated

from dvadmin.utils.json_response import DetailResponse, SuccessResponse, ErrorResponse
from dvadmin.utils.serializers import CustomModelSerializer
from dvadmin.utils.viewset import CustomModelViewSet
from dvadmin3_flow.models import FlowData, FlowRecord, FlowAuditUsers, FlowNode


def _flow_initiator_display_name(flow_data: FlowData) -> str:
    """
    流程时间轴 / 列表里「发起人」展示名。

    办公耗材领用：业务上的「提出人」多为申领人 applicant，可能与「点提交审批」的
    登录账号（FlowData.start_user）不一致，故优先展示申领人。
    """
    su = flow_data.start_user
    base = ""
    if su is not None:
        base = (getattr(su, "name", None) or getattr(su, "username", None) or "").strip()
    try:
        from business_flow.modules.office_supplies.models import OfficeSupplyRequisition

        fi = getattr(flow_data, "flow_info", None)
        if fi is None:
            return base or "—"
        if fi.content_type_id != ContentType.objects.get_for_model(OfficeSupplyRequisition).id:
            return base or "—"
        req = (
            OfficeSupplyRequisition.objects.filter(flow_data=flow_data)
            .select_related("applicant")
            .first()
        )
        if req and req.applicant_id:
            ap = req.applicant
            ap_name = (getattr(ap, "name", None) or getattr(ap, "username", None) or "").strip()
            if ap_name:
                return ap_name
    except Exception:
        pass
    return base or "—"


def _hydrate_update_fields_for_display(request, flow_data: FlowData, model_class, update_fields: dict) -> tuple[dict, dict]:
    """
    预变更内容为空但业务主键已落库时，从业务表回填供审批端 form_data 展示。
    领用单等「先保存再提交流程」场景下，create 流程的 update_fields 往往为空。
    返回 (update_fields, extra_verbose) — extra 合并进 field_verbose_names。
    """
    extra_verbose: dict[str, str] = {}
    if update_fields:
        return update_fields, extra_verbose
    raw = flow_data.pre_change_content or {}
    pk_val = raw.get("id")
    if pk_val is None:
        return update_fields, extra_verbose
    try:
        obj = model_class.objects.get(pk=pk_val)
    except model_class.DoesNotExist:
        return update_fields, extra_verbose

    label = model_class._meta.label_lower
    if label == "business_flow.officesupplyrequisition":
        from business_flow.modules.office_supplies.serializers import (
            OfficeSupplyRequisitionDetailSerializer,
        )

        ser = OfficeSupplyRequisitionDetailSerializer(obj, context={"request": request})
        d = ser.data
        lines_txt = []
        for line in d.get("lines") or []:
            name = line.get("supply_name") or ""
            qty = line.get("qty")
            cat = (line.get("category_snapshot_display") or "").strip()
            if cat:
                lines_txt.append(f"{name} × {qty}（{cat}）")
            else:
                lines_txt.append(f"{name} × {qty}")
        update_fields = {
            "requisition_no": d.get("requisition_no"),
            "purpose": d.get("purpose"),
            "description": (d.get("description") or "") or "—",
            "applicant_name": d.get("applicant_name"),
            "dept_name": (d.get("dept_name") or "") or "—",
            "lines_detail": "\n".join(lines_txt) if lines_txt else "—",
        }
        extra_verbose.update(
            {
                "requisition_no": "申请单号",
                "purpose": "用途",
                "description": "说明",
                "applicant_name": "申领人",
                "dept_name": "申请部门",
                "lines_detail": "申领明细",
            }
        )
        return update_fields, extra_verbose

    from django.forms.models import model_to_dict

    return model_to_dict(obj), extra_verbose


class FlowDataSerializer(CustomModelSerializer):
    """
    流程管理 创建/更新时的列化器
    """

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["current_node"] = instance.current_node
        data["status"] = instance.status
        display = _flow_initiator_display_name(instance)
        data["start_user_name"] = display
        # 详情页顶部「提交人 | 提交于」多数绑定 CoreModel.creator_name，与 start_user 一致为提交账号；
        # 耗材领用业务上应体现申领人（提出人）。
        data["creator_name"] = display
        # 查询最新的一条记录表
        flow_record_obj = FlowRecord.objects.filter(flow_data_id=data.get('id')).order_by('-create_datetime').first()
        if flow_record_obj:
            data['pre_user'] = flow_record_obj.pre_user.all().values_list('name',flat=True)
            data['pre_dept'] = flow_record_obj.pre_dept.all().values_list('name',flat=True)
            data['pre_role'] = flow_record_obj.pre_role.all().values_list('name',flat=True)
        # 返回已审核人信息
        data['audit_users'] = FlowAuditUsers.objects.filter(flow_record__flow_data_id=data.get('id')).values('id',
                                                                                                             'audit_user',
                                                                                                             'status',
                                                                                                             'description',
                                                                                                             'create_datetime')
        return data

    class Meta:
        model = FlowData
        fields = [
            "id",
            "no",
            "name",
            "models_name",
            "start_user",
            "completed_time",
            "update_datetime",
            "create_datetime",
            "creator_name",
        ]


class FlowDataViewSet(CustomModelViewSet):
    """
    流程管理接口:
    """
    queryset = FlowData.objects.select_related("start_user", "flow_info")
    permission_classes = [IsAuthenticated]
    serializer_class = FlowDataSerializer
    extra_filter_class = []

    @action(methods=['get'], detail=False, permission_classes=[IsAuthenticated])
    def get_all_flow_data(self, request):
        """
        获取所有审批流程数据
        :param request:
        :return:
        """
        self.extra_filter_class = []
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True, request=request)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(queryset, many=True, request=request)
        return SuccessResponse(data=serializer.data, msg="获取成功")

    @action(methods=['get'], detail=True, permission_classes=[IsAuthenticated])
    def get_pre_change_content(self,request,pk):
        """
        获取预审核数据
        """
        instance = FlowData.objects.get(id=pk)
        model_class = instance.flow_info.content_type.model_class()
        field_verbose_names = {}
        for field in model_class._meta.get_fields():
            if hasattr(field, 'verbose_name'):
                field_verbose_names[field.name] = field.verbose_name

        update_fields = (instance.pre_change_content or {}).get("update_fields") or {}
        extra_verbose: dict[str, str]
        update_fields, extra_verbose = _hydrate_update_fields_for_display(
            request, instance, model_class, dict(update_fields)
        )
        field_verbose_names.update(extra_verbose)

        def get_verbose_names_from_dicts(dict1, dict2):
            verbose_names = {}
            for field, value in dict2.items():
                if field in dict1:
                    verbose_names[dict1[field]] = value
                else:
                    verbose_names[field] = value
            return verbose_names

        verbose_names = get_verbose_names_from_dicts(field_verbose_names, update_fields)
        instance.pre_change_content["form_data"]=verbose_names
        result = instance.pre_change_content
        return DetailResponse(data=result)

    @action(methods=['get'], detail=True, permission_classes=[IsAuthenticated])
    def get_flow_record(self,request,pk):
        instance = FlowData.objects.select_related("start_user", "flow_info").get(id=pk)
        display_initiator = _flow_initiator_display_name(instance)
        flow_record = FlowRecord.objects.filter(flow_data_id=pk).order_by("id")
        result = list()
        for record in flow_record:
            node_data = FlowNode.objects.filter(flow_info_id=instance.flow_info_id,node_id=record.current_node_id).values()
            audit_users = FlowAuditUsers.objects.filter(flow_record_id=record.id).values(
                "description",
                "status",
                "create_datetime",
                name=F("audit_user__name"),
            )
            ts = getattr(record, "create_datetime", None)
            result.append({
                "startUserName": display_initiator,
                "nodeData":node_data[0],
                "auditUsers":list(audit_users),
                "preInfo":{
                    "pre_user": record.pre_user.all().values('id', 'name'),
                    "pre_dept": record.pre_dept.all().values('id', 'name'),
                    "pre_role": record.pre_role.all().values('id', 'name'),
                },
                "nodeStatus":record.status,
                "create_datetime": ts.isoformat() if ts else None,
            })
        return DetailResponse(data=result)

    @action(methods=['get'], detail=True, permission_classes=[IsAuthenticated])
    def get_flow_process(self, request, pk):
        instance = FlowData.objects.get(id=pk)
        result = FlowNode.get_flow_node(instance.flow_info)
        return DetailResponse(data=result)

    @action(methods=['get'], detail=False, permission_classes=[IsAuthenticated])
    def my_pending_handle(self, request):
        """
        获取待我处理数据
        :param request:
        :return:
        """
        # 0待我处理；1我已处理；2我已提交；3抄送我的
        status = int(request.query_params.get('handle_status', 0))
        filter = Q(flowrecord__pre_user__id=request.user.id)
        if request.user:
            filter |= Q(flowrecord__pre_role__id__in=list(request.user.role.all().values_list('id', flat=True)))
        if request.user.dept:
            filter |= Q(flowrecord__pre_dept__id=request.user.dept.id)
        # queryset = self.filter_queryset(self.get_queryset())
        queryset = self.get_queryset()
        if status == 0:
            filter = Q(filter) & Q(flowrecord__status=0)
            queryset = queryset.filter(filter)
        elif status == 1:
            queryset = queryset.filter(flowrecord__flowauditusers__audit_user_id=request.user.id)
        elif status == 2:
            queryset = self.filter_queryset(self.get_queryset()).filter(start_user=self.request.user).filter(filter)
        elif status == 3:
            filter = Q(filter) & Q(flowrecord__type='Cc')
            queryset = queryset.filter(filter)
        page = self.paginate_queryset(queryset.distinct())
        if page is not None:
            serializer = self.get_serializer(page, many=True, request=request)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(queryset, many=True, request=request)
        return SuccessResponse(data=serializer.data, msg="获取成功")

    @action(methods=['post'], detail=True, permission_classes=[IsAuthenticated])
    def handle_pass(self, request,pk, *args, **kwargs):
        """
        处理通过
        :param request:
        :return:
        """
        reason = request.data.get("reason","无")
        instance = FlowData.objects.get(id=pk)
        if instance.status != 0:
            return ErrorResponse(msg="流程数据状态错误")
        filter = Q(flowrecord__pre_user=request.user.id)
        if request.user:
            filter |= Q(flowrecord__pre_role__in=list(request.user.role.all().values_list('id', flat=True)))
        if request.user.dept:
            filter |= Q(flowrecord__pre_dept=request.user.dept.id)
        if not FlowData.objects.filter(id=instance.id).filter(filter).exists():
            return ErrorResponse(msg="当前数据您无权限审核")
        # 进行审核
        flow_record_obj = FlowRecord.objects.filter(flow_data=instance.id).first()
        flow_record_obj.status = 1
        flow_record_obj.save()
        FlowAuditUsers.objects.create(**{
            "flow_record": flow_record_obj,
            "audit_user": self.request.user,
            "status": 1,
            "description": f"审核通过,处理意见:{reason}",
        })

        return DetailResponse(data=None, msg="处理通过")

    @action(methods=['post'], detail=True, permission_classes=[IsAuthenticated])
    def handle_reject(self, request, pk,*args, **kwargs):
        """
        处理驳回
        :param request:
        :return:
        """
        reason = request.data.get("reason")
        instance = FlowData.objects.get(id=pk)
        if instance.status != 0:
            return ErrorResponse(msg="流程数据状态错误")
        filter = Q(flowrecord__pre_user=request.user.id)
        if request.user:
            filter |= Q(flowrecord__pre_role__in=list(request.user.role.all().values_list('id', flat=True)))
        if request.user.dept:
            filter |= Q(flowrecord__pre_dept=request.user.dept.id)
        if not FlowData.objects.filter(id=instance.id).filter(filter).exists():
            return ErrorResponse(msg="当前数据您无权限审核")
        # 进行审核
        flow_record_obj = FlowRecord.objects.filter(flow_data=instance.id).first()
        flow_record_obj.status = 2
        flow_record_obj.save()
        FlowAuditUsers.objects.create(**{
            "flow_record": flow_record_obj,
            "audit_user": self.request.user,
            "status": 2,
            "description": reason,
        })
        return DetailResponse(data=None, msg="处理驳回")

    @action(methods=['post'], detail=False, permission_classes=[IsAuthenticated])
    def handle_cancel(self, request, *args, **kwargs):
        """
        审核撤销
        :param request:
        :return:
        """
        instance = FlowData.objects.get(id=request.data.get('id'))
        if instance.status != 0:
            return ErrorResponse(msg="流程数据状态错误")
        filter = Q(flowrecord__pre_user=request.user.id)
        if request.user:
            filter |= Q(flowrecord__pre_role__in=list(request.user.role.all().values_list('id', flat=True)))
        if request.user.dept:
            filter |= Q(flowrecord__pre_dept=request.user.dept.id)
        if not FlowData.objects.filter(id=instance.id).filter(filter).exists():
            return ErrorResponse(msg="当前数据您无权限审核")
        # 进行审核撤销
        flow_record_obj = FlowRecord.objects.filter(flow_data=instance.id).first()
        flow_record_obj.status = 3
        flow_record_obj.save()
        FlowAuditUsers.objects.create(**{
            "flow_record": flow_record_obj,
            "audit_user": self.request.user,
            "status": 3,
            "description": "手动审核撤销",
        })
        return DetailResponse(data=None, msg="处理撤销")
