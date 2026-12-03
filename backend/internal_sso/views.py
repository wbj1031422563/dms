"""
内部多系统 SSO 视图：DMS 作为内部身份中心。

出站：POST /api/internal-sso/issue-ticket/   （需 DMS 登录态，签发一次性 ticket）
换身份：POST /api/internal-sso/introspect/   （AllowAny，HMAC 签名认证，ticket 一次性）

设计：docs/统一认证框架设计/05-内部多系统SSO.md
"""
import logging
from collections.abc import Mapping

from django.contrib.auth import get_user_model
from redis.exceptions import RedisError
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from dvadmin.system.models import LoginLog
from dvadmin.utils.request_util import (
    get_browser,
    get_ip_analysis,
    get_os,
    get_request_ip,
)
from oa_integration.views import _create_oa_user, _match_local_user_for_oa
from dvadmin.system.auth_audit import AUTH_ERROR_CODES, record_auth_audit
from sso_apps.visibility import visible_sso_apps

from .launch_context import normalize_launch_context
from .protocol import normalize_state
from .services import (
    StandaloneEntryDisabled,
    build_ticket_redirect,
    exchange_with_target,
    introspect,
    issue_ticket,
    resolve_target_url,
)

logger = logging.getLogger(__name__)

# 登录日志类型：1=普通 2=微信 3=IAM 4=OA 5=内部多系统 SSO（扩展值）
LOGIN_TYPE_INTERNAL_SSO = 5


def _request_text(request, key):
    """读取协议文本字段；非字符串输入按缺失处理，避免 malformed JSON 触发 500。"""
    value = request.data.get(key) if isinstance(request.data, Mapping) else None
    return value.strip() if isinstance(value, str) else ""


def _internal_error_code(message):
    message = str(message or "")
    if "目标系统不匹配" in message:
        return AUTH_ERROR_CODES["target_mismatch"]
    if "签名" in message:
        return AUTH_ERROR_CODES["signature_invalid"]
    if "票据" in message:
        return AUTH_ERROR_CODES["ticket_invalid"]
    if "时间" in message or "过期" in message:
        return AUTH_ERROR_CODES["timestamp_invalid"]
    return AUTH_ERROR_CODES["ticket_invalid"]


def _registered_internal_apps(user, target):
    return visible_sso_apps(user).filter(
        access_mode="internal",
        iam_target_system_id=f"internal:{target}",
    )


def _ready_for_internal_sso(apps):
    return apps.filter(release_state="sso", verification_status="verified").exists()


def _cache_unavailable(request, action, target):
    error_code = AUTH_ERROR_CODES["upstream_unavailable"]
    record_auth_audit(request, provider="internal", action=action, result="failure",
                      error_code=error_code, target_system=target)
    return Response({"code": 4000, "error_code": error_code,
                     "msg": "内部单点登录暂不可用，请稍后重试", "data": None}, status=503)


def _save_internal_sso_login_log(request, user, source):
    """保存内部 SSO 入站登录日志（login_type=5），与其他登录同表。"""
    try:
        from user_agents import parse

        ip = get_request_ip(request=request)
        analysis_data = get_ip_analysis(ip)
        analysis_data['username'] = user.username
        analysis_data['ip'] = ip
        analysis_data['agent'] = str(parse(request.META.get('HTTP_USER_AGENT', '')))
        analysis_data['browser'] = get_browser(request)
        analysis_data['os'] = get_os(request)
        analysis_data['creator_id'] = user.id
        analysis_data['dept_belong_id'] = str(getattr(user, 'dept_id', '') or '')
        analysis_data['login_type'] = LOGIN_TYPE_INTERNAL_SSO
        LoginLog.objects.create(**analysis_data)
    except Exception as e:
        logger.warning(f"内部SSO登录日志保存失败: {e}")


class IssueTicketView(APIView):
    """已登录用户点卡片：签发一次性 ticket，返回目标系统跳转 URL。"""

    renderer_classes = [JSONRenderer]
    standalone_entry = False

    def post(self, request):
        target = _request_text(request, "target")
        if not target:
            record_auth_audit(request, provider="internal", action="issue_ticket", result="failure",
                              error_code=AUTH_ERROR_CODES["missing_target"])
            return Response({"code": 4000, "error_code": AUTH_ERROR_CODES["missing_target"],
                             "msg": "缺少 target", "data": None}, status=400)
        state = ""
        context = request.data.get("launch_context")
        if self.standalone_entry:
            try:
                state = normalize_state(request.data.get("state"))
            except ValueError as exc:
                error_code = AUTH_ERROR_CODES["standalone_state_invalid"]
                record_auth_audit(request, provider="internal", action="issue_ticket", result="failure",
                                  error_code=error_code, target_system=target)
                return Response({"code": 4000, "error_code": error_code, "msg": str(exc), "data": None}, status=400)
            context = {"source": "dms-authorize", "scene": "standalone-entry"}
        try:
            launch_context = normalize_launch_context(target, context)
        except (TypeError, ValueError) as exc:
            record_auth_audit(
                request,
                provider="internal",
                action="issue_ticket",
                result="failure",
                error_code=AUTH_ERROR_CODES["launch_context_invalid"],
                target_system=target,
                detail={"reason": str(exc)},
            )
            return Response({
                "code": 4000,
                "error_code": AUTH_ERROR_CODES["launch_context_invalid"],
                "msg": str(exc),
                "data": None,
            }, status=400)
        apps = _registered_internal_apps(request.user, target)
        ready = _ready_for_internal_sso(apps)
        if not ready and not apps.exists():
            error_code = AUTH_ERROR_CODES["target_not_registered"]
            record_auth_audit(
                request,
                provider="internal",
                action="issue_ticket",
                result="failure",
                error_code=error_code,
                target_system=target,
                detail={"reason": "应用未登记或当前用户不可见"},
            )
            return Response({
                "code": 4001,
                "error_code": error_code,
                "msg": "目标系统未在当前应用目录登记或当前用户不可见",
                "data": None,
            }, status=400)
        if not ready:
            error_code = AUTH_ERROR_CODES["target_not_ready"]
            record_auth_audit(
                request,
                provider="internal",
                action="issue_ticket",
                result="failure",
                error_code=error_code,
                target_system=target,
                detail={"reason": "应用尚未达到当前发布状态要求"},
            )
            return Response({
                "code": 4001,
                "error_code": error_code,
                "msg": "目标系统当前未达到内部 SSO 发布条件",
                "data": None,
            }, status=400)
        try:
            base_url = resolve_target_url(target)
        except ValueError as e:
            record_auth_audit(request, provider="internal", action="issue_ticket", result="failure",
                              error_code=AUTH_ERROR_CODES["target_not_registered"], target_system=target)
            return Response({"code": 4001, "error_code": AUTH_ERROR_CODES["target_not_registered"],
                             "msg": str(e), "data": None}, status=400)
        try:
            ticket = issue_ticket(request.user, target, state=state)
        except RedisError:
            return _cache_unavailable(request, "issue_ticket", target)
        except StandaloneEntryDisabled as exc:
            error_code = AUTH_ERROR_CODES["standalone_entry_disabled"]
            record_auth_audit(request, provider="internal", action="issue_ticket", result="failure",
                              error_code=error_code, target_system=target)
            return Response({"code": 4001, "error_code": error_code, "msg": str(exc), "data": None}, status=400)
        except ValueError as e:
            error_code = (AUTH_ERROR_CODES["target_secret_missing"]
                          if "密钥" in str(e) else AUTH_ERROR_CODES["target_not_registered"])
            record_auth_audit(request, provider="internal", action="issue_ticket", result="failure",
                              error_code=error_code, target_system=target)
            return Response({"code": 4001, "error_code": error_code,
                             "msg": str(e), "data": None}, status=400)
        record_auth_audit(request, provider="internal", action="issue_ticket", result="success",
                          target_system=target, detail={
                              "login_type": LOGIN_TYPE_INTERNAL_SSO,
                              **{key: launch_context[key] for key in ("source", "scene", "return_url", "correlation_id")},
                          })
        logger.info(f"内部SSO签发票据: username={request.user.username}, target={target}")
        return Response({
            "code": 2000,
            "msg": "ok",
            "data": {"url": build_ticket_redirect(base_url, ticket, state)},
        }, headers={"Cache-Control": "no-store"})


class AuthorizeView(IssueTicketView):
    """子系统自有入口发起的内部 SSO 授权。"""

    standalone_entry = True


class IntrospectView(APIView):
    """目标系统用 ticket + HMAC 签名换用户身份（ticket 一次性）。"""

    authentication_classes = []
    permission_classes = []
    renderer_classes = [JSONRenderer]

    def post(self, request):
        ticket = _request_text(request, "ticket")
        target = _request_text(request, "target")
        sig = _request_text(request, "sig")
        try:
            value = request.data.get("ts") if isinstance(request.data, Mapping) else None
            ts = int(str(value or ""))
        except (TypeError, ValueError):
            error_code = AUTH_ERROR_CODES["timestamp_invalid"]
            record_auth_audit(request, provider="internal", action="introspect", result="failure",
                              error_code=error_code, target_system=target)
            return Response({"code": 4000, "error_code": error_code,
                             "msg": "缺少时间戳", "data": None}, status=400)
        try:
            ok, result = introspect(ticket, ts, sig, target, state=_request_text(request, "state"))
        except RedisError:
            return _cache_unavailable(request, "introspect", target)
        if not ok:
            error_code = _internal_error_code(result)
            record_auth_audit(request, provider="internal", action="introspect", result="failure",
                              error_code=error_code, target_system=target)
            return Response({"code": 4001, "error_code": error_code,
                             "msg": result, "data": None}, status=401)
        subject = get_user_model().objects.filter(pk=result.get("user_id"), is_active=True).first()
        if subject is None or not _ready_for_internal_sso(_registered_internal_apps(subject, target)):
            error_code = AUTH_ERROR_CODES["target_not_ready"]
            record_auth_audit(request, provider="internal", action="introspect", result="failure",
                              error_code=error_code, target_system=target)
            return Response({"code": 4001, "error_code": error_code,
                             "msg": "目标应用已停用、降级或当前用户不再有权访问", "data": None}, status=401)
        record_auth_audit(request, provider="internal", action="introspect", result="success",
                          username=result.get("username"), target_system=target)
        logger.info(f"内部SSO换身份成功: username={result.get('username')}")
        return Response({"code": 2000, "msg": "ok", "data": result})


class SsoTicketExchangeView(APIView):
    """
    入站：兄弟系统 302 到 DMS /sso-ticket?ticket=…&target=sys_x 后，前端调本接口：
    DMS 向兄弟系统的 introspect 换身份 → 匹配/自动建号 → 发 DMS 会话。
    """

    authentication_classes = []
    permission_classes = []
    renderer_classes = [JSONRenderer]

    def post(self, request):
        ticket = _request_text(request, "ticket")
        target = _request_text(request, "target")
        if not ticket:
            error_code = AUTH_ERROR_CODES["ticket_missing"]
            record_auth_audit(request, provider="internal", action="exchange", result="failure",
                              error_code=error_code, source_system=target)
            return Response({"code": 4000, "error_code": error_code,
                             "msg": "缺少票据", "data": None}, status=400)
        if not target:
            error_code = AUTH_ERROR_CODES["missing_target"]
            record_auth_audit(request, provider="internal", action="exchange", result="failure",
                              error_code=error_code)
            return Response({"code": 4000, "error_code": error_code,
                             "msg": "缺少来源系统标识", "data": None}, status=400)
        ok, result = exchange_with_target(target, ticket)
        if not ok:
            error_code = (AUTH_ERROR_CODES["upstream_unavailable"]
                          if "不可达" in str(result) else AUTH_ERROR_CODES["upstream_rejected"])
            record_auth_audit(request, provider="internal", action="exchange", result="failure",
                              error_code=error_code, source_system=target, target_system="dms")
            return Response({"code": 4001, "error_code": error_code,
                             "msg": result, "data": None}, status=401)

        work_no = str(result.get("work_no") or "").strip()
        user_name = str(result.get("username") or "").strip()
        real_name = str(result.get("name") or "").strip()
        if not work_no and not user_name:
            error_code = AUTH_ERROR_CODES["identity_missing"]
            record_auth_audit(request, provider="internal", action="exchange", result="failure",
                              error_code=error_code, source_system=target, target_system="dms")
            return Response({"code": 4002, "error_code": error_code,
                             "msg": "目标系统未返回用户身份", "data": None}, status=401)

        user = _match_local_user_for_oa(work_no, user_name)
        if user is None:
            try:
                user = _create_oa_user(user_name, real_name, work_no)
            except ValueError as e:
                error_code = AUTH_ERROR_CODES["user_not_found"]
                record_auth_audit(request, provider="internal", action="exchange", result="failure",
                                  error_code=error_code, username=user_name,
                                  source_system=target, target_system="dms")
                return Response({"code": 4003, "error_code": error_code,
                                 "msg": str(e), "data": None}, status=400)
        elif real_name and not user.name:
            user.name = real_name
            user.save(update_fields=["name"])

        _save_internal_sso_login_log(request, user, target)
        record_auth_audit(request, provider="internal", action="exchange", result="success",
                          username=user.username, source_system=target, target_system="dms",
                          subject_user=user, detail={"login_type": LOGIN_TYPE_INTERNAL_SSO})

        refresh = RefreshToken.for_user(user)
        logger.info(f"内部SSO入站成功: username={user.username}, source={target}")
        return Response({
            "code": 2000,
            "msg": "登录成功",
            "data": {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": {"id": user.id, "username": user.username, "name": user.name},
            },
        })
