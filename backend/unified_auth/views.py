"""统一认证能力清单接口。"""

import re
import uuid
from collections.abc import Mapping

from application import dispatch
from rest_framework.permissions import AllowAny
from rest_framework.renderers import JSONRenderer
from rest_framework.views import APIView

from dvadmin.system.auth_audit import record_auth_audit
from dvadmin.utils.json_response import DetailResponse
from dvadmin.utils.json_response import ErrorResponse
from dvadmin.utils.request_util import get_request_ip

from .configuration import build_auth_config
from .errors import (
    AUTH_FEATURE_DISABLED,
    AUTH_IDENTITY_MISSING,
    AUTH_INTERNAL_ERROR,
    AUTH_LOGOUT_FAILED,
    AUTH_PARAM_MISSING,
    AUTH_PROVIDER_NOT_ALLOWED,
    AUTH_SESSION_LEGACY_REQUIRED,
    public_message,
)
from .providers.base import AuthContext, AuthResult
from .runtime import get_default_coordinator
from .session import (
    SESSION_PROVIDER_ALLOWLIST,
    build_session_payload,
    resolve_local_user,
    session_enabled,
    validate_session_user,
)


_CORRELATION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")
_PUBLIC_AUTHENTICATE_PROVIDERS = frozenset(("local", "iam"))
_PUBLIC_LOGOUT_PROVIDERS = frozenset(("local", "iam", "oa"))


def _correlation_id(request) -> str:
    candidate = str(request.headers.get("X-Correlation-ID", "") or "").strip()
    if _CORRELATION_ID_RE.fullmatch(candidate):
        return candidate
    return f"auth-{uuid.uuid4().hex}"


class AuthConfigView(APIView):
    """匿名读取低敏认证能力，不调用 IAM/OA，不返回敏感配置。"""

    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]

    def get(self, request):
        return DetailResponse(data=build_auth_config())


class AuthAuthenticateView(APIView):
    """统一认证编排入口的首版。

    只返回统一身份和错误结果，不创建 DMS 用户、不签发 JWT；OA ticket
    继续使用专用入站链路，避免把票据换身份能力暴露为通用入口。
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]

    @staticmethod
    def _failure(result: AuthResult):
        return ErrorResponse(
            data=result.public_dict(),
            msg=result.error_message or public_message(result.error_code),
            code=4000,
        )

    def post(self, request):
        payload = request.data if isinstance(request.data, Mapping) else {}
        provider_name = str(payload.get("provider", "") or "").strip().lower()
        correlation_id = _correlation_id(request)
        credentials = payload.get("credentials")
        if not provider_name or not isinstance(credentials, Mapping):
            result = AuthResult.failure(
                AUTH_PARAM_MISSING,
                provider=provider_name,
                correlation_id=correlation_id,
            )
            return self._failure(result)
        if provider_name not in _PUBLIC_AUTHENTICATE_PROVIDERS:
            result = AuthResult.failure(
                AUTH_PROVIDER_NOT_ALLOWED,
                provider=provider_name,
                correlation_id=correlation_id,
            )
            return self._failure(result)

        context = AuthContext(
            client_ip=get_request_ip(request),
            channel="web",
            correlation_id=correlation_id,
            request=request,
        )
        result = get_default_coordinator().authenticate(
            provider_name,
            dict(credentials),
            context,
        )
        if not result.ok:
            return self._failure(result)
        return DetailResponse(data=result.public_dict(), msg="认证编排成功")


class AuthLogoutView(APIView):
    """统一注销编排入口，不把 Provider 能力冒充为所有系统的全局注销。"""

    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]

    def post(self, request):
        payload = request.data if isinstance(request.data, Mapping) else {}
        provider_name = str(payload.get("provider", "") or "").strip().lower()
        correlation_id = _correlation_id(request)
        if not provider_name:
            result = {
                "ok": False,
                "provider": "",
                "error_code": AUTH_PARAM_MISSING,
                "correlation_id": correlation_id,
            }
            return ErrorResponse(
                data=result,
                msg=public_message(AUTH_PARAM_MISSING),
                code=4000,
            )
        if provider_name not in _PUBLIC_LOGOUT_PROVIDERS:
            result = {
                "ok": False,
                "provider": provider_name,
                "error_code": AUTH_PROVIDER_NOT_ALLOWED,
                "correlation_id": correlation_id,
            }
            return ErrorResponse(
                data=result,
                msg=public_message(AUTH_PROVIDER_NOT_ALLOWED),
                code=4000,
            )

        context = AuthContext(
            client_ip=get_request_ip(request),
            channel="web",
            correlation_id=correlation_id,
            request=request,
        )
        result = dict(get_default_coordinator().logout(provider_name, context))
        result.setdefault("provider", provider_name)
        result.setdefault("correlation_id", correlation_id)
        if not result.get("ok"):
            result["error_code"] = result.get("error_code") or AUTH_LOGOUT_FAILED
            return ErrorResponse(
                data=result,
                msg=public_message(str(result["error_code"])),
                code=4000,
            )
        return DetailResponse(data=result, msg="注销编排完成")


class AuthSessionView(APIView):
    """统一认证到 DMS JWT 的门面，默认关闭且不替换旧登录接口。"""

    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]

    @staticmethod
    def _failure(error_code: str, provider: str, correlation_id: str):
        result = AuthResult.failure(
            error_code,
            provider=provider,
            correlation_id=correlation_id,
        )
        return ErrorResponse(
            data=result.public_dict(),
            msg=public_message(error_code),
            code=4000,
        )

    @staticmethod
    def _audit(request, provider: str, result: str, *, error_code: str = "", username: str = "", user=None):
        record_auth_audit(
            request,
            provider=provider or "unified",
            action="session_login",
            result=result,
            error_code=error_code,
            username=username,
            target_system="dms",
            subject_user=user,
            detail={"session_mode": "dms-jwt"},
        )

    def post(self, request):
        correlation_id = _correlation_id(request)
        provider_name = ""
        if not session_enabled():
            return self._failure(AUTH_FEATURE_DISABLED, provider_name, correlation_id)

        payload = request.data if isinstance(request.data, Mapping) else {}
        provider_name = str(payload.get("provider", "") or "").strip().lower()
        credentials = payload.get("credentials")
        if not provider_name or not isinstance(credentials, Mapping):
            return self._failure(AUTH_PARAM_MISSING, provider_name, correlation_id)
        if provider_name not in SESSION_PROVIDER_ALLOWLIST:
            return self._failure(AUTH_PROVIDER_NOT_ALLOWED, provider_name, correlation_id)
        if provider_name == "local" and dispatch.get_system_config_values("base.captcha_state"):
            # 统一会话暂不复制验证码校验；安全优先回到现有登录入口。
            return self._failure(AUTH_SESSION_LEGACY_REQUIRED, provider_name, correlation_id)

        context = AuthContext(
            client_ip=get_request_ip(request),
            channel="web",
            correlation_id=correlation_id,
            request=request,
        )
        result = get_default_coordinator().authenticate(
            provider_name,
            dict(credentials),
            context,
        )
        if not result.ok:
            self._audit(
                request,
                provider_name,
                "failure",
                error_code=result.error_code,
            )
            return ErrorResponse(
                data=result.public_dict(),
                msg=result.error_message or public_message(result.error_code),
                code=4000,
            )
        if result.identity is None:
            self._audit(
                request,
                provider_name,
                "failure",
                error_code=AUTH_IDENTITY_MISSING,
            )
            return self._failure(AUTH_IDENTITY_MISSING, provider_name, correlation_id)

        user, match_error = resolve_local_user(result.identity, provider_name)
        if match_error:
            self._audit(
                request,
                provider_name,
                "failure",
                error_code=match_error,
                username=result.identity.username,
            )
            return self._failure(match_error, provider_name, correlation_id)
        user_error = validate_session_user(user)
        if user_error:
            self._audit(
                request,
                provider_name,
                "failure",
                error_code=user_error,
                username=result.identity.username,
            )
            return self._failure(user_error, provider_name, correlation_id)
        try:
            session = build_session_payload(user)
        except Exception:  # pragma: no cover - defensive token boundary
            self._audit(
                request,
                provider_name,
                "failure",
                error_code=AUTH_INTERNAL_ERROR,
                username=result.identity.username,
            )
            return self._failure(AUTH_INTERNAL_ERROR, provider_name, correlation_id)
        request.user = user
        self._audit(
            request,
            provider_name,
            "success",
            username=user.username,
            user=user,
        )
        return DetailResponse(
            data={
                "ok": True,
                "provider": provider_name,
                "correlation_id": correlation_id,
                "identity": result.identity.public_dict(),
                "session": session,
            },
            msg="统一会话创建成功",
        )
