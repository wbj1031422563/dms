"""竹云 IAM REST Provider。

适配器只负责把现有 ``iam_auth_service`` 的返回转换为统一认证契约，
不改变旧 IAM URL、不在前端暴露 appId/密钥，也不把 IAM 原始属性透传给业务层。
真实 IAM 链路由调用方注入服务实例，单元测试可以使用 fixture/mock。
"""

import logging
from collections.abc import Mapping
from typing import Any

from iam_integration.auth_service import iam_auth_service

from unified_auth.errors import (
    AUTH_BAD_CREDENTIALS,
    AUTH_PARAM_MISSING,
    AUTH_PROVIDER_UNAVAILABLE,
    AUTH_TICKET_INVALID,
    AUTH_USER_DISABLED,
    AUTH_USER_LOCKED,
)

from .base import AuthContext, AuthResult, Identity

logger = logging.getLogger(__name__)


_IAM_ERROR_CODES = {
    "001": AUTH_BAD_CREDENTIALS,
    "002": AUTH_USER_LOCKED,
    "003": AUTH_USER_DISABLED,
    "004": AUTH_USER_LOCKED,
    "005": AUTH_USER_LOCKED,
    "Parameters_missing": AUTH_PARAM_MISSING,
    "invalid_auth_method": AUTH_PARAM_MISSING,
}


def _as_text(value: Any) -> str:
    return str(value or "").strip()


def _normalise_roles(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    values = value if isinstance(value, (list, tuple, set)) else [value]
    roles: list[str] = []
    for item in values:
        if isinstance(item, Mapping):
            item = (
                item.get("key")
                or item.get("roleKey")
                or item.get("name")
                or item.get("roleName")
            )
        role = _as_text(item)
        if role and role not in roles:
            roles.append(role)
    return tuple(roles)


def _failure_info(result: Any) -> tuple[str, str, bool]:
    """返回统一错误码、低敏消息和是否疑似上游不可达。"""

    if not isinstance(result, Mapping):
        return AUTH_PROVIDER_UNAVAILABLE, "IAM 返回格式异常", True
    message = result.get("message")
    raw_code = ""
    detail = ""
    if isinstance(message, Mapping):
        raw_code = _as_text(message.get("content") or message.get("code"))
        detail = _as_text(message.get("name") or message.get("message"))
    else:
        detail = _as_text(message)
    code = _IAM_ERROR_CODES.get(raw_code, "")
    lower = f"{raw_code} {detail}".lower()
    unavailable = any(
        marker in lower
        for marker in ("请求失败", "request failed", "connection", "timeout", "unreachable")
    )
    if unavailable:
        return AUTH_PROVIDER_UNAVAILABLE, "IAM 认证服务暂时不可用", True
    return code or AUTH_BAD_CREDENTIALS, detail or "IAM 认证失败", False


class IamRestProvider:
    name = "iam"
    enabled = True
    capabilities = ("password", "silent_login", "logout", "user_attributes")

    def __init__(self, service=None):
        self.service = service or iam_auth_service

    def authenticate(self, credentials, context: AuthContext) -> AuthResult:
        username = _as_text(credentials.get("username") or credentials.get("identifier"))
        password = credentials.get("password")
        if not username or not isinstance(password, str) or not password or not context.client_ip:
            return AuthResult.failure(
                AUTH_PARAM_MISSING,
                provider=self.name,
                correlation_id=context.correlation_id,
            )
        try:
            success, result = self.service.full_authenticate(username, password, context.client_ip)
        except Exception as exc:  # pragma: no cover - defensive boundary
            return AuthResult.failure(
                AUTH_PROVIDER_UNAVAILABLE,
                provider=self.name,
                raw_error=str(exc),
                correlation_id=context.correlation_id,
            )
        if not success:
            code, message, unavailable = _failure_info(result)
            return AuthResult.failure(
                code if not unavailable else AUTH_PROVIDER_UNAVAILABLE,
                provider=self.name,
                error_message=message,
                raw_error=message,
                correlation_id=context.correlation_id,
            )
        return self._identity_result(result, context)

    def silent_login(self, context: AuthContext) -> AuthResult:
        if not context.client_ip:
            return AuthResult.failure(
                AUTH_PARAM_MISSING,
                provider=self.name,
                correlation_id=context.correlation_id,
            )
        try:
            success, result = self.service.get_idp_token(context.client_ip)
        except Exception as exc:  # pragma: no cover - defensive boundary
            return AuthResult.failure(
                AUTH_PROVIDER_UNAVAILABLE,
                provider=self.name,
                raw_error=str(exc),
                correlation_id=context.correlation_id,
            )
        if not success or not isinstance(result, Mapping):
            return AuthResult.failure(
                AUTH_TICKET_INVALID,
                provider=self.name,
                correlation_id=context.correlation_id,
            )
        token_data = result.get("data") or {}
        if not isinstance(token_data, Mapping) or token_data.get("isValid") is False:
            return AuthResult.failure(
                AUTH_TICKET_INVALID,
                provider=self.name,
                correlation_id=context.correlation_id,
            )
        token_id = _as_text(token_data.get("tokenId"))
        if not token_id:
            return AuthResult.failure(
                AUTH_TICKET_INVALID,
                provider=self.name,
                correlation_id=context.correlation_id,
            )
        return self.exchange_token(token_id, context)

    def exchange_token(self, token_id: str, context: AuthContext) -> AuthResult:
        token_id = _as_text(token_id)
        if not token_id or not context.client_ip:
            return AuthResult.failure(
                AUTH_PARAM_MISSING,
                provider=self.name,
                correlation_id=context.correlation_id,
            )
        try:
            valid, _ = self.service.is_token_valid(token_id, context.client_ip)
            if not valid:
                return AuthResult.failure(
                    AUTH_TICKET_INVALID,
                    provider=self.name,
                    correlation_id=context.correlation_id,
                )
            success, result = self.service.get_user_attributes(token_id, context.client_ip)
        except Exception as exc:  # pragma: no cover - defensive boundary
            return AuthResult.failure(
                AUTH_PROVIDER_UNAVAILABLE,
                provider=self.name,
                raw_error=str(exc),
                correlation_id=context.correlation_id,
            )
        if not success:
            code, message, unavailable = _failure_info(result)
            return AuthResult.failure(
                code if not unavailable else AUTH_PROVIDER_UNAVAILABLE,
                provider=self.name,
                error_message=message,
                raw_error=message,
                correlation_id=context.correlation_id,
            )
        user_data = result.get("data") if isinstance(result, Mapping) else {}
        user_data = user_data if isinstance(user_data, Mapping) else {}
        return self._identity_result(
            {"tokenId": token_id, "attributes": user_data.get("attributes", {})}, context
        )

    def sso_entry(self, token_id: str, context: AuthContext) -> dict[str, object]:
        token_id = _as_text(token_id)
        if not token_id or not context.client_ip:
            return {"ok": False, "error_code": AUTH_PARAM_MISSING}
        try:
            return {
                "ok": True,
                "provider": self.name,
                "url": self.service.get_set_cookie_url(token_id, context.client_ip),
                "correlation_id": context.correlation_id,
            }
        except Exception as exc:  # pragma: no cover - defensive boundary
            logger.exception("IAM setIDPCookie URL 生成失败")
            return {
                "ok": False,
                "provider": self.name,
                "error_code": AUTH_PROVIDER_UNAVAILABLE,
                "correlation_id": context.correlation_id,
            }

    def logout(self, context: AuthContext):
        redirect_url = _as_text(context.metadata.get("redirect_url"))
        if not redirect_url and context.request is not None:
            try:
                redirect_url = context.request.build_absolute_uri("/api/iam/login/")
            except Exception:
                redirect_url = ""
        try:
            return {
                "ok": True,
                "logout_url": self.service.get_logout_url(redirect_url, redirect_to_login=True),
            }
        except Exception as exc:  # pragma: no cover - defensive boundary
            logger.exception("IAM 全局注销 URL 生成失败")
            return {"ok": False, "error_code": AUTH_PROVIDER_UNAVAILABLE}

    def _identity_result(self, result: Any, context: AuthContext) -> AuthResult:
        result = result if isinstance(result, Mapping) else {}
        attributes = result.get("attributes") or {}
        if not isinstance(attributes, Mapping):
            attributes = {}
        username = _as_text(attributes.get("loginName") or attributes.get("username"))
        subject = _as_text(
            attributes.get("employeeNumber")
            or attributes.get("employee_number")
            or username
        )
        if not username or not subject:
            return AuthResult.failure(
                AUTH_BAD_CREDENTIALS,
                provider=self.name,
                error_message="IAM 未返回有效用户标识",
                correlation_id=context.correlation_id,
            )
        identity = Identity(
            source=self.name,
            subject=subject,
            username=username,
            display_name=_as_text(attributes.get("displayName") or attributes.get("name")),
            email=_as_text(attributes.get("mail") or attributes.get("email")),
            mobile=_as_text(attributes.get("mobile") or attributes.get("mobilePhone")),
            org_code=_as_text(
                attributes.get("bm")
                or attributes.get("sectionBm")
                or attributes.get("orgCode")
            ),
            roles=_normalise_roles(attributes.get("spRoleList") or attributes.get("roles")),
        )
        token_id = _as_text(result.get("tokenId"))
        metadata = {"iam_token_id": token_id} if token_id else {}
        return AuthResult.success(
            identity,
            provider=self.name,
            correlation_id=context.correlation_id,
            metadata=metadata,
        )
