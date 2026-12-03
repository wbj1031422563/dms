"""
OA 泛微 免密入站（方向二）：OA 门户单点链接 → DMS。

链路（设计文档 docs/OA单点登录方案与开发指南.md §1.3）：
  OA 用户在 OA 门户点「DMS」单点链接
    → OA ssoapp.jsp 依据用户 OA 会话签发 ticket
    → 302 到 DMS /api/oa/getticket/?ticket=xxx
    → DMS 用 appId/appSecret 调 getAccessToken 拿 accessToken
    → 调 getTicketInfo 换出 userName / realName / workNo
    → 按工号/账号匹配本地用户；匹配不到按 B 方案自动建号（对齐 IAM 登录的自动初始化行为）
    → 签发 JWT，一次性 code 入缓存（120 秒、仅一次），302 回前端 /#/login?oaCode=xxx
    → 前端调 /api/oa/sso-exchange/ 换出会话，完成登录
"""
import logging
import re
import uuid
from collections.abc import Mapping
from urllib.parse import quote

from django.core.cache import cache
from django.db.models import Q
from django.http import HttpResponseRedirect
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from redis.exceptions import RedisError
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from dvadmin.system.auth_audit import AUTH_ERROR_CODES, record_auth_audit
from dvadmin.system.models import LoginLog, Role, Users
from dvadmin.utils.one_time_cache import consume_cached_credential
from dvadmin.utils.request_util import (
    get_browser,
    get_ip_analysis,
    get_os,
    get_request_ip,
)

from .oa_client import exchange_oa_ticket

logger = logging.getLogger(__name__)

# 登录日志类型：1=普通 2=微信 3=IAM（扩展值） 4=OA 免密入站（扩展值）
LOGIN_TYPE_OA = 4

# 一次性凭证有效期：OA 302 落地到前端换会话的窗口，仅一次有效
OA_CODE_TTL_SECONDS = 120


def _redirect_login_error(msg: str, request=None, error_code="AUTH_OA_LOGIN_FAILED") -> HttpResponseRedirect:
    """入站失败时回登录页并在页面提示，不让用户停留在 JSON 上。"""
    record_auth_audit(
        request,
        provider="oa",
        action="login",
        result="failure",
        error_code=error_code,
        source_system="oa",
        target_system="dms",
    )
    return HttpResponseRedirect(f"/#/login?oaError={quote(str(msg))}")


def _save_oa_login_log(request, user):
    """保存 OA 免密入站登录日志（login_type=4），与 IAM/本地登录同表。"""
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
        analysis_data['login_type'] = LOGIN_TYPE_OA
        LoginLog.objects.create(**analysis_data)
    except Exception as e:
        logger.warning(f"OA登录日志保存失败: {e}")


def _match_local_user_for_oa(work_no: str, user_name: str):
    """按工号/账号匹配本地用户（与 IAM 登录同一套本地账号体系）。"""
    work_no = (work_no or "").strip()
    user_name = (user_name or "").strip()
    if work_no:
        user = Users.objects.filter(
            Q(username=work_no) | Q(first_name=work_no)
        ).first()
        if user:
            return user
    if user_name:
        user = Users.objects.filter(
            Q(username=user_name)
            | Q(email=user_name)
            | Q(mobile=user_name)
            | Q(first_name=user_name)
            | Q(last_name=user_name)
        ).first()
        if user:
            return user
    return None


def _create_oa_user(user_name: str, real_name: str, work_no: str):
    """
    B 方案：本地无账号时按 OA 身份自动初始化。
    与 IAM 登录的 sync_or_create_iam_user 行为对齐：建号 + 默认角色。
    """
    username = (user_name or work_no or "").strip()
    if not username:
        raise ValueError("OA 返回的用户名与工号均为空，无法初始化账号")
    # 用户名撞车时拼后缀，避免覆盖既有账号
    base = username
    n = 0
    while Users.objects.filter(username=username).exists():
        n += 1
        username = f"{base}_{n}"
    user = Users.objects.create(
        username=username,
        name=(real_name or "").strip() or username,
        first_name=(work_no or "").strip(),
        is_active=True,
        user_type=0,
    )
    # 与 IAM 登录一致：优先 key="public"，找不到再按名称兜底
    default_role = Role.objects.filter(key="public").first()
    if not default_role:
        default_role = Role.objects.filter(name="普通用户").first()
    if default_role:
        user.role.add(default_role)
        logger.info(f"OA新用户 {username} 已分配默认角色: {default_role.name}")
    return user


@method_decorator(csrf_exempt, name="dispatch")
class OaGetTicketView(APIView):
    """
    OA 单点入站落地页：验证 ticket → 匹配/建号 → 302 回前端（带一次性 code）。
    OA 管理员需把本地址登记进 OA 单点配置的跳转 url。
    """

    authentication_classes = []
    permission_classes = []
    renderer_classes = [JSONRenderer]

    def get(self, request):
        """OA 302 落地：ticket 在 query 参数（OA 表单请求方式选 GET）。"""
        return self._handle(request, (request.query_params.get("ticket") or "").strip())

    def post(self, request):
        """兼容 OA 侧以表单 POST 携带 ticket 的版本（OA 表单请求方式选 POST 时用）。"""
        return self._handle(request, (request.data.get("ticket") or "").strip())

    def _handle(self, request, ticket):
        if not ticket:
            return _redirect_login_error("缺少 OA 单点票据", request, AUTH_ERROR_CODES["ticket_missing"])
        # 票据是短凭证：限长 + 拒绝控制字符，防超长/异常字符进入日志与上游请求
        if len(ticket) > 200 or any(ord(ch) < 32 for ch in ticket):
            return _redirect_login_error("OA 单点票据格式异常", request, AUTH_ERROR_CODES["ticket_invalid"])

        try:
            identity = exchange_oa_ticket(ticket)
        except RuntimeError as e:
            logger.warning(f"OA ticket 换身份失败: {e}")
            return _redirect_login_error(f"OA 单点验证失败：{e}", request, AUTH_ERROR_CODES["upstream_rejected"])

        user_name = (identity.get("userName") or "").strip()
        real_name = (identity.get("realName") or "").strip()
        work_no = (identity.get("workNo") or "").strip()
        if not user_name and not work_no:
            return _redirect_login_error("OA 未返回用户身份", request, AUTH_ERROR_CODES["identity_missing"])

        user = _match_local_user_for_oa(work_no, user_name)
        created = False
        if user is None:
            try:
                user = _create_oa_user(user_name, real_name, work_no)
                created = True
            except ValueError as e:
                return _redirect_login_error(str(e), request, AUTH_ERROR_CODES["user_not_found"])
        elif real_name and not user.name:
            user.name = real_name
            user.save(update_fields=["name"])

        _save_oa_login_log(request, user)
        record_auth_audit(
            request,
            provider="oa",
            action="login",
            result="success",
            username=user.username,
            source_system="oa",
            target_system="dms",
            subject_user=user,
            detail={"created": created, "login_type": LOGIN_TYPE_OA},
        )

        refresh = RefreshToken.for_user(user)
        code = uuid.uuid4().hex
        cache.set(
            f"oa_sso_code:{code}",
            {"access": str(refresh.access_token), "refresh": str(refresh)},
            OA_CODE_TTL_SECONDS,
        )
        logger.info(f"OA免密入站成功: username={user.username}, created={created}")
        return HttpResponseRedirect(f"/#/login?oaCode={code}")


@method_decorator(csrf_exempt, name="dispatch")
class OaSsoExchangeView(APIView):
    """前端用一次性 code 换取 DMS 会话（120 秒内、仅一次）。"""

    authentication_classes = []
    permission_classes = []
    renderer_classes = [JSONRenderer]

    def post(self, request):
        value = request.data.get("code") if isinstance(request.data, Mapping) else None
        code = value.strip() if isinstance(value, str) else ""
        if not code:
            record_auth_audit(request, provider="oa", action="exchange", result="failure",
                              error_code=AUTH_ERROR_CODES["ticket_missing"], source_system="oa",
                              target_system="dms")
            return Response(
                {"code": 4000, "error_code": AUTH_ERROR_CODES["ticket_missing"],
                 "msg": "缺少一次性凭证", "data": None},
                status=400,
            )
        try:
            payload = (
                consume_cached_credential(f"oa_sso_code:{code}", OA_CODE_TTL_SECONDS)
                if re.fullmatch(r"[0-9a-f]{32}", code)
                else None
            )
        except RedisError:
            record_auth_audit(request, provider="oa", action="exchange", result="failure",
                              error_code=AUTH_ERROR_CODES["upstream_unavailable"], source_system="oa",
                              target_system="dms")
            return Response(
                {"code": 4000, "error_code": AUTH_ERROR_CODES["upstream_unavailable"],
                 "msg": "登录服务暂不可用，请稍后重新从 OA 进入", "data": None},
                status=503,
            )
        if not payload:
            record_auth_audit(request, provider="oa", action="exchange", result="failure",
                              error_code=AUTH_ERROR_CODES["ticket_invalid"], source_system="oa",
                              target_system="dms")
            return Response(
                {"code": 4001, "error_code": AUTH_ERROR_CODES["ticket_invalid"],
                 "msg": "凭证无效或已过期，请重新从 OA 进入", "data": None},
                status=401,
            )
        user = Users.objects.filter(id=AccessToken(payload["access"])["user_id"], is_active=True).first()
        if not user:
            record_auth_audit(request, provider="oa", action="exchange", result="failure",
                              error_code=AUTH_ERROR_CODES["user_not_found"], source_system="oa",
                              target_system="dms")
            return Response(
                {"code": 4002, "error_code": AUTH_ERROR_CODES["user_not_found"],
                 "msg": "用户不存在或已停用", "data": None},
                status=401,
            )
        record_auth_audit(request, provider="oa", action="exchange", result="success",
                          username=user.username, source_system="oa", target_system="dms",
                          subject_user=user, detail={"login_type": LOGIN_TYPE_OA})
        return Response({
            "code": 2000,
            "msg": "登录成功",
            "data": {
                "access": payload["access"],
                "refresh": payload["refresh"],
                "user": {
                    "id": user.id,
                    "username": user.username,
                    "name": user.name,
                },
            },
        })
