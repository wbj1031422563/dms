"""首页引擎灰度与旧首页回退策略。"""

import os
import re

from django.conf import settings
from django.db import transaction
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.views import APIView

from dvadmin.utils.json_response import DetailResponse, ErrorResponse
from portal.models import PortalAuditLog, PortalPage
from sso_apps.visibility import user_org_ids

ROLLOUT_FIELDS = frozenset(
    {"enabled", "environments", "department_ids", "fallback_enabled", "failure_threshold"}
)
SAFE_ENVIRONMENT_RE = re.compile(r"^[A-Za-z0-9_.-]{1,32}$")
DEFAULT_ROLLOUT_CONFIG = {
    "enabled": True,
    "environments": [],
    "department_ids": [],
    "fallback_enabled": True,
    "failure_threshold": 1,
}


class PortalRolloutSerializer(serializers.Serializer):
    enabled = serializers.BooleanField(required=False, default=True)
    environments = serializers.ListField(
        child=serializers.RegexField(regex=SAFE_ENVIRONMENT_RE, max_length=32),
        required=False,
        default=list,
        allow_empty=True,
        max_length=20,
    )
    department_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        required=False,
        default=list,
        allow_empty=True,
        max_length=100,
    )
    fallback_enabled = serializers.BooleanField(required=False, default=True)
    failure_threshold = serializers.IntegerField(min_value=1, max_value=10, required=False, default=1)

    def validate(self, attrs):
        if len(set(attrs.get("environments", []))) != len(attrs.get("environments", [])):
            raise serializers.ValidationError({"environments": "环境标识不能重复。"})
        if len(set(attrs.get("department_ids", []))) != len(attrs.get("department_ids", [])):
            raise serializers.ValidationError({"department_ids": "部门 ID 不能重复。"})
        return attrs


def _current_environment():
    return str(
        getattr(settings, "PORTAL_ENVIRONMENT", None)
        or os.getenv("DMS_ENVIRONMENT", "local")
    ).strip() or "local"


def get_rollout_config(page):
    raw = page.rollout_config if isinstance(page.rollout_config, dict) else {}
    serializer = PortalRolloutSerializer(data={**DEFAULT_ROLLOUT_CONFIG, **raw})
    if not serializer.is_valid():
        # 配置损坏时关闭新引擎并保留旧首页，优先保证可用性。
        return {**DEFAULT_ROLLOUT_CONFIG, "enabled": False, "failure_threshold": 1}
    return serializer.validated_data


def evaluate_home_rollout(page, user=None, preview=False):
    config = get_rollout_config(page)
    current_environment = _current_environment()
    reason = "enabled"
    use_engine = bool(config["enabled"])

    if preview and user is not None and getattr(user, "is_staff", False):
        use_engine = True
        reason = "staff_preview"
    elif not use_engine:
        reason = "disabled"
    elif config["environments"] and current_environment not in config["environments"]:
        use_engine = False
        reason = "environment_not_in_rollout"
    elif config["department_ids"]:
        if user is None or not getattr(user, "is_authenticated", False):
            use_engine = False
            reason = "department_not_in_rollout"
        elif not getattr(user, "is_superuser", False) and not (
            user_org_ids(user) & set(config["department_ids"])
        ):
            use_engine = False
            reason = "department_not_in_rollout"

    return {
        "use_engine": use_engine,
        "fallback_enabled": bool(config["fallback_enabled"]),
        "failure_threshold": config["failure_threshold"],
        "environment": current_environment,
        "reason": reason,
    }


def rollout_response(page, request):
    config = get_rollout_config(page)
    return {
        **config,
        "environment": _current_environment(),
        "decision": evaluate_home_rollout(page, request.user),
    }


class PortalHomeRolloutView(APIView):
    """管理员维护首页引擎灰度、失败回退和阈值策略。"""

    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    def _page(self):
        return PortalPage.objects.filter(code="home").first()

    def _ensure_staff(self, request):
        return bool(getattr(request.user, "is_staff", False) or getattr(request.user, "is_superuser", False))

    def get(self, request):
        if not self._ensure_staff(request):
            return ErrorResponse(msg="只有门户管理员可以查看灰度策略", code=403, status=403)
        page = self._page()
        if page is None:
            return ErrorResponse(msg="正式门户页面不存在", code=404, status=404)
        return DetailResponse(data=rollout_response(page, request))

    def put(self, request):
        return self._save(request)

    def post(self, request):
        return self._save(request)

    def _save(self, request):
        if not self._ensure_staff(request):
            return ErrorResponse(msg="只有门户管理员可以修改灰度策略", code=403, status=403)
        unknown = set(request.data) - ROLLOUT_FIELDS
        if unknown:
            return ErrorResponse(msg="灰度策略包含不支持的字段", code=400, status=400)

        page = self._page()
        if page is None:
            return ErrorResponse(msg="正式门户页面不存在", code=404, status=404)
        serializer = PortalRolloutSerializer(data={**DEFAULT_ROLLOUT_CONFIG, **request.data})
        if not serializer.is_valid():
            return ErrorResponse(msg=serializer.errors, code=400, status=400)

        before = get_rollout_config(page)
        after = serializer.validated_data
        with transaction.atomic():
            page.rollout_config = after
            page.save(update_fields=["rollout_config", "update_datetime"])
            PortalAuditLog.objects.create(
                page=page,
                action="home_rollout_update",
                target_type="page",
                target_id=page.code,
                summary="修改首页灰度与回退策略",
                before_data=before,
                after_data=after,
                creator=request.user,
            )
        return DetailResponse(data=rollout_response(page, request), msg="首页灰度与回退策略已保存")
