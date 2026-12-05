from django.utils import timezone
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated

from dvadmin.utils.json_response import DetailResponse, ErrorResponse
from dvadmin.utils.soft_delete_viewset import SoftDeleteViewSet
from agent_registry.permissions import AgentRegistryAdminPermission, is_agent_registry_admin
from sso_apps.capability_catalog import build_capability_catalog, build_capability_catalog_summary
from sso_apps.models import SsoAppCapability, SsoAppCapabilityInvocation
from sso_apps.serializers import (
    SsoAppCapabilityCreateUpdateSerializer,
    SsoAppCapabilitySerializer,
    SsoAppCapabilityInvocationSerializer,
)
from sso_apps.visibility import visible_sso_capabilities
from sso_apps.capability_executor import SubsystemApiError, call_readonly_capability


class SsoAppCapabilityViewSet(SoftDeleteViewSet):
    """子系统 API 能力登记、审核和运行时目录投影。"""

    queryset = SsoAppCapability.objects.select_related("app").filter(app__is_deleted=False)
    serializer_class = SsoAppCapabilitySerializer
    create_serializer_class = SsoAppCapabilityCreateUpdateSerializer
    update_serializer_class = SsoAppCapabilityCreateUpdateSerializer
    search_fields = ["code", "name", "path", "description"]
    filterset_fields = [
        "app",
        "method",
        "operation",
        "risk_level",
        "review_status",
        "is_enabled",
        "requires_confirmation",
    ]

    def get_queryset(self):
        queryset = super().get_queryset()
        app_id = str(self.request.query_params.get("app_id") or "").strip()
        if app_id:
            try:
                queryset = queryset.filter(app_id=int(app_id))
            except ValueError:
                queryset = queryset.none()
        system_code = str(self.request.query_params.get("system_code") or "").strip()
        if system_code:
            queryset = queryset.filter(app__system_code=system_code)
        return queryset

    @staticmethod
    def _review_guard(request):
        if not is_agent_registry_admin(request.user):
            return ErrorResponse(msg="只有管理员可以审核和启用 API 能力", code=403, status=403)
        return None

    @staticmethod
    def _reviewer_name(request):
        return str(
            getattr(request.user, "name", "")
            or getattr(request.user, "username", "")
            or request.user
        )[:64]

    @staticmethod
    def _validate_candidate(capability):
        serializer = SsoAppCapabilityCreateUpdateSerializer(
            instance=capability,
            data={},
            partial=True,
        )
        serializer.is_valid(raise_exception=True)

    @action(detail=True, methods=["post"], url_path="submit-review")
    def submit_review(self, request, pk=None):
        capability = self.get_object()
        if capability.review_status == "approved" and capability.is_enabled:
            return ErrorResponse(msg="运行中的能力需要先停用后再重新提交审核")
        capability.review_status = "pending"
        capability.is_enabled = False
        capability.review_note = ""
        capability.reviewed_by = ""
        capability.reviewed_at = None
        capability.save(update_fields=["review_status", "is_enabled", "review_note", "reviewed_by", "reviewed_at", "update_datetime"])
        return DetailResponse(data=SsoAppCapabilitySerializer(capability).data, msg="已提交能力审核")

    @action(detail=True, methods=["post"], url_path="approve")
    def approve(self, request, pk=None):
        guard = self._review_guard(request)
        if guard:
            return guard
        capability = self.get_object()
        if capability.review_status != "pending":
            return ErrorResponse(msg="只有待审核能力可以通过审核")
        try:
            self._validate_candidate(capability)
        except Exception as exc:
            return ErrorResponse(msg=f"能力定义校验未通过：{exc}")
        capability.review_status = "approved"
        capability.is_enabled = False
        capability.review_note = str(request.data.get("review_note") or "审核通过，等待管理员启用")[:512]
        capability.reviewed_by = self._reviewer_name(request)
        capability.reviewed_at = timezone.now()
        capability.save(update_fields=["review_status", "is_enabled", "review_note", "reviewed_by", "reviewed_at", "update_datetime"])
        return DetailResponse(data=SsoAppCapabilitySerializer(capability).data, msg="能力已审核通过，请确认后启用")

    @action(detail=True, methods=["post"], url_path="reject")
    def reject(self, request, pk=None):
        guard = self._review_guard(request)
        if guard:
            return guard
        capability = self.get_object()
        if capability.review_status != "pending":
            return ErrorResponse(msg="只有待审核能力可以驳回")
        capability.review_status = "rejected"
        capability.is_enabled = False
        capability.review_note = str(request.data.get("review_note") or "请补充能力定义和安全边界")[:512]
        capability.reviewed_by = self._reviewer_name(request)
        capability.reviewed_at = timezone.now()
        capability.save(update_fields=["review_status", "is_enabled", "review_note", "reviewed_by", "reviewed_at", "update_datetime"])
        return DetailResponse(data=SsoAppCapabilitySerializer(capability).data, msg="能力已驳回")

    @action(detail=True, methods=["post"], url_path="enable")
    def enable(self, request, pk=None):
        guard = self._review_guard(request)
        if guard:
            return guard
        capability = self.get_object()
        if capability.review_status != "approved":
            return ErrorResponse(msg="只有已审核能力可以启用")
        if not capability.app.is_enabled:
            return ErrorResponse(msg="所属系统未启用，不能单独启用能力")
        capability.is_enabled = True
        capability.save(update_fields=["is_enabled", "update_datetime"])
        return DetailResponse(data=SsoAppCapabilitySerializer(capability).data, msg="能力已进入运行时目录")

    @action(detail=True, methods=["post"], url_path="disable")
    def disable(self, request, pk=None):
        guard = self._review_guard(request)
        if guard:
            return guard
        capability = self.get_object()
        capability.is_enabled = False
        capability.save(update_fields=["is_enabled", "update_datetime"])
        return DetailResponse(data=SsoAppCapabilitySerializer(capability).data, msg="能力已停用")

    @action(detail=True, methods=["post"], url_path="probe", permission_classes=[IsAuthenticated, AgentRegistryAdminPermission])
    def probe(self, request, pk=None):
        """Allow an administrator to verify one enabled readonly capability."""
        capability = self.get_object()
        if capability.operation != "read" or capability.method != "GET":
            return ErrorResponse(msg="试调用只允许 GET 只读能力，写入型能力必须绑定流程动作", code=4000, status=400)
        if capability.review_status != "approved" or not capability.is_enabled:
            return ErrorResponse(msg="只有已审核并启用的能力可以试调用", code=4000, status=400)
        arguments = request.data.get("arguments", {})
        if not isinstance(arguments, dict):
            return ErrorResponse(msg="arguments 必须是 JSON 对象", code=4000, status=400)
        try:
            result = call_readonly_capability(
                request.user,
                capability.code,
                arguments,
                request_id=str(request.headers.get("X-Request-ID") or "")[:96],
                trace_id=str(request.headers.get("X-Trace-ID") or "")[:96],
                source="admin_probe",
            )
        except SubsystemApiError as exc:
            return ErrorResponse(msg=f"{exc.code}: {exc.message}", code=4000, status=400)
        return DetailResponse(
            data={"capability": SsoAppCapabilitySerializer(capability).data, "result": result},
            msg="只读 API 试调用成功",
        )

    @action(detail=False, methods=["get"], url_path="catalog", permission_classes=[IsAuthenticated])
    def catalog(self, request):
        """向 Agent/MCP 提供已审核、已启用的低敏能力目录，不执行任何 API。"""
        queryset = self.get_queryset()
        queryset = visible_sso_capabilities(queryset, request.user)
        return DetailResponse(data={
            "generated_at": timezone.now().isoformat(),
            "summary": build_capability_catalog_summary(queryset=queryset),
            "items": build_capability_catalog(queryset=queryset),
            "execution_enabled": False,
            "note": "当前接口只提供能力目录，不直接执行目标 API；已审核启用的 GET 只读能力会由助手统一执行器按用户范围、主机白名单、超时和审计策略调用。写入型能力仍需绑定受控流程动作。",
        })

    @action(detail=False, methods=["get"], url_path="invocations", permission_classes=[IsAuthenticated, AgentRegistryAdminPermission])
    def invocations(self, request):
        """Read redacted subsystem API invocation history for governance."""
        try:
            limit = min(max(int(request.query_params.get("limit", 100)), 1), 200)
        except (TypeError, ValueError):
            limit = 100
        queryset = SsoAppCapabilityInvocation.objects.select_related(
            "capability", "capability__app", "actor"
        ).order_by("-id")
        status = str(request.query_params.get("status") or "").strip()
        capability_code = str(request.query_params.get("capability_code") or "").strip()
        trace_id = str(request.query_params.get("trace_id") or "").strip()
        run_id = str(request.query_params.get("run_id") or "").strip()
        if status:
            queryset = queryset.filter(status=status)
        if capability_code:
            queryset = queryset.filter(capability__code=capability_code)
        if trace_id:
            queryset = queryset.filter(trace_id=trace_id[:96])
        if run_id:
            queryset = queryset.filter(run_id=run_id[:64])
        items = list(queryset[:limit])
        return DetailResponse(data={
            "items": SsoAppCapabilityInvocationSerializer(items, many=True).data,
            "count": len(items),
            "limit": limit,
            "filters": {"status": status, "capability_code": capability_code, "trace_id": trace_id, "run_id": run_id},
        }, msg="子系统 API 调用审计已读取")

