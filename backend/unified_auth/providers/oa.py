"""泛微 OA Broker Provider。

当前 OA E9 私有链路是：ticket -> getAccessToken -> getTicketInfo -> 用户身份。
Provider 只抽取并归一化身份，不负责创建 DMS 用户、签发 JWT 或修改旧的 OA 入站视图。
真实客户端可注入，便于在没有真实 OA ticket 时使用 fixture 做契约测试。
"""

import logging
from collections.abc import Mapping
from typing import Any, Callable

from oa_integration.oa_client import exchange_oa_ticket

from unified_auth.errors import (
    AUTH_IDENTITY_MISSING,
    AUTH_PARAM_MISSING,
    AUTH_PROVIDER_UNAVAILABLE,
    AUTH_TICKET_INVALID,
)

from .base import AuthContext, AuthResult, Identity

logger = logging.getLogger(__name__)


def _text(value: Any) -> str:
    return str(value or "").strip()


def _valid_ticket(ticket: str) -> bool:
    return bool(ticket) and len(ticket) <= 200 and not any(ord(char) < 32 for char in ticket)


def _oa_failure_code(error: Exception) -> str:
    message = _text(error).lower()
    if "getticketinfo 返回" in message or "ticket" in message or "票据" in message:
        return AUTH_TICKET_INVALID
    return AUTH_PROVIDER_UNAVAILABLE


class OaBrokerProvider:
    name = "oa"
    enabled = True
    capabilities = ("ticket_exchange", "browser_entry", "logout_local_only")

    def __init__(self, exchange: Callable[[str], Mapping[str, Any]] | None = None):
        self.exchange = exchange or exchange_oa_ticket

    def authenticate(self, credentials, context: AuthContext) -> AuthResult:
        ticket = _text(credentials.get("ticket") or credentials.get("oa_ticket"))
        if not ticket:
            return AuthResult.failure(
                AUTH_PARAM_MISSING,
                provider=self.name,
                correlation_id=context.correlation_id,
            )
        return self.exchange_ticket(ticket, context)

    def exchange_ticket(self, ticket: str, context: AuthContext) -> AuthResult:
        ticket = _text(ticket)
        if not _valid_ticket(ticket):
            return AuthResult.failure(
                AUTH_TICKET_INVALID,
                provider=self.name,
                correlation_id=context.correlation_id,
            )
        try:
            identity_data = self.exchange(ticket)
        except Exception as exc:  # pragma: no cover - boundary is covered with injected fake
            code = _oa_failure_code(exc)
            logger.warning("OA ticket 换身份失败: code=%s", code)
            return AuthResult.failure(
                code,
                provider=self.name,
                raw_error=str(exc),
                correlation_id=context.correlation_id,
            )
        if not isinstance(identity_data, Mapping):
            return AuthResult.failure(
                AUTH_PROVIDER_UNAVAILABLE,
                provider=self.name,
                error_message="OA 返回身份格式异常",
                correlation_id=context.correlation_id,
            )
        return self._identity_result(identity_data, context)

    def logout(self, context: AuthContext):
        """OA 当前入站链路只清理 DMS 本地会话，不伪造 OA 全局注销。"""

        return {
            "ok": True,
            "local_only": True,
            "global_logout_supported": False,
        }

    def _identity_result(
        self, identity_data: Mapping[str, Any], context: AuthContext
    ) -> AuthResult:
        username = _text(identity_data.get("userName") or identity_data.get("loginName"))
        work_no = _text(identity_data.get("workNo") or identity_data.get("workCode"))
        if not username and not work_no:
            return AuthResult.failure(
                AUTH_IDENTITY_MISSING,
                provider=self.name,
                correlation_id=context.correlation_id,
            )
        return AuthResult.success(
            Identity(
                source=self.name,
                subject=work_no or username,
                username=username or work_no,
                display_name=_text(identity_data.get("realName") or identity_data.get("name")),
                attrs={},
            ),
            provider=self.name,
            correlation_id=context.correlation_id,
            metadata={"oa_work_no": work_no},
        )
