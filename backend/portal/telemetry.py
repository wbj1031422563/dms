"""门户运行时观测事件。

第一版只把经过白名单校验的低敏指标写入结构化日志，不写业务数据库。
这样可以支持首页/组件的耗时与失败趋势统计，同时避免把业务正文、令牌或异常详情
带入观测链路。后续接入日志平台时，直接按 ``portal_telemetry`` 解析即可。
"""

import json
import logging
import re

from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.renderers import JSONRenderer
from rest_framework.views import APIView

from dvadmin.utils.json_response import DetailResponse, ErrorResponse

logger = logging.getLogger(__name__)

TELEMETRY_EVENTS = (
    "home_request",
    "widget_first_load",
    "widget_error",
    "widget_retry",
)
TELEMETRY_FAILURE_TYPES = ("network", "timeout", "runtime", "http", "unknown")
TELEMETRY_STATUSES = ("success", "failure")
ALLOWED_FIELDS = frozenset(
    {
        "event",
        "page_code",
        "widget_id",
        "widget_type",
        "duration_ms",
        "failure_type",
        "retry_count",
        "preview",
        "status",
    }
)
SAFE_CODE_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
SAFE_WIDGET_TYPE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
SAFE_WIDGET_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")


class PortalTelemetrySerializer(serializers.Serializer):
    """低敏观测字段白名单。"""

    event = serializers.ChoiceField(choices=TELEMETRY_EVENTS)
    page_code = serializers.RegexField(regex=SAFE_CODE_RE, max_length=64)
    widget_id = serializers.CharField(max_length=80, required=False, allow_blank=True)
    widget_type = serializers.CharField(max_length=80, required=False, allow_blank=True)
    duration_ms = serializers.IntegerField(min_value=0, max_value=120000)
    failure_type = serializers.ChoiceField(choices=TELEMETRY_FAILURE_TYPES, required=False)
    retry_count = serializers.IntegerField(min_value=0, max_value=10, required=False, default=0)
    preview = serializers.BooleanField(required=False, default=False)
    status = serializers.ChoiceField(choices=TELEMETRY_STATUSES, required=False, default="success")

    def validate(self, attrs):
        event = attrs["event"]
        if attrs["page_code"] not in {"home", "home__draft"}:
            raise serializers.ValidationError({"page_code": "当前仅支持门户首页观测。"})

        if event != "home_request":
            if not attrs.get("widget_id") or not attrs.get("widget_type"):
                raise serializers.ValidationError("组件事件必须包含 widget_id 和 widget_type。")
            if not SAFE_WIDGET_ID_RE.fullmatch(attrs["widget_id"]):
                raise serializers.ValidationError({"widget_id": "组件标识格式不合法。"})
            if not SAFE_WIDGET_TYPE_RE.fullmatch(attrs["widget_type"]):
                raise serializers.ValidationError({"widget_type": "组件类型格式不合法。"})

        if event == "widget_error":
            if attrs.get("status") != "failure" or not attrs.get("failure_type"):
                raise serializers.ValidationError("组件错误事件必须标记失败类型和 failure 状态。")
        if event == "widget_first_load" and attrs.get("status") != "success":
            raise serializers.ValidationError("组件首次加载事件必须标记 success 状态。")
        if event == "widget_retry" and attrs.get("retry_count", 0) < 1:
            raise serializers.ValidationError("组件重试次数必须大于 0。")
        if attrs.get("status") == "failure" and not attrs.get("failure_type"):
            raise serializers.ValidationError("失败事件必须包含 failure_type。")
        return attrs


def validate_telemetry_payload(data):
    """校验并返回只包含白名单字段的标准化事件。"""

    if not isinstance(data, dict):
        raise serializers.ValidationError("观测事件必须是 JSON 对象。")
    unknown_fields = set(data) - ALLOWED_FIELDS
    if unknown_fields:
        raise serializers.ValidationError("观测事件包含不支持的字段。")

    serializer = PortalTelemetrySerializer(data=data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


class PortalTelemetryView(APIView):
    """接收首页和 Widget 的低敏运行时指标。"""

    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]

    def post(self, request):
        try:
            payload = validate_telemetry_payload(request.data)
        except serializers.ValidationError as exc:
            return ErrorResponse(msg=exc.detail, code=400, status=400)
        logger.info(
            "portal_telemetry %s",
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        )
        return DetailResponse({"accepted": True})
