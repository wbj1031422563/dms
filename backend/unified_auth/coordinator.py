"""统一认证编排器。

它只负责选择 Provider、统一结果、调用可选的身份同步/审计钩子；不参与具体
IAM/OA 协议，也不把认证结果直接变成跨系统长期 token。
"""

import logging
from collections.abc import Callable, Mapping

from .errors import AUTH_INTERNAL_ERROR, AUTH_PROVIDER_DISABLED, AUTH_PROVIDER_NOT_FOUND
from .providers.base import AuthContext, AuthResult, Identity
from .registry import ProviderRegistry, provider_registry

logger = logging.getLogger(__name__)

IdentitySync = Callable[[Identity, AuthContext], object]
AuditSink = Callable[[AuthResult, AuthContext], None]


class AuthCoordinator:
    def __init__(
        self,
        registry: ProviderRegistry | None = None,
        *,
        identity_sync: IdentitySync | None = None,
        audit_sink: AuditSink | None = None,
    ):
        self.registry = registry or provider_registry
        self.identity_sync = identity_sync
        self.audit_sink = audit_sink

    def authenticate(
        self,
        provider_name: str,
        credentials: Mapping[str, object],
        context: AuthContext | None = None,
    ) -> AuthResult:
        context = context or AuthContext()
        provider = self.registry.get(provider_name)
        if provider is None:
            return self._finish(
                AuthResult.failure(
                    AUTH_PROVIDER_NOT_FOUND,
                    provider=str(provider_name or ""),
                    correlation_id=context.correlation_id,
                ),
                context,
            )
        if not bool(getattr(provider, "enabled", True)):
            return self._finish(
                AuthResult.failure(
                    AUTH_PROVIDER_DISABLED,
                    provider=provider.name,
                    correlation_id=context.correlation_id,
                ),
                context,
            )
        try:
            result = provider.authenticate(credentials, context)
        except Exception as exc:  # pragma: no cover - defensive boundary
            logger.exception("认证 Provider 执行失败: provider=%s", provider.name)
            result = AuthResult.failure(
                AUTH_INTERNAL_ERROR,
                provider=provider.name,
                raw_error=str(exc),
                correlation_id=context.correlation_id,
            )
        result.provider = result.provider or provider.name
        result.correlation_id = result.correlation_id or context.correlation_id
        if result.ok and result.identity is None:
            result = AuthResult.failure(
                AUTH_INTERNAL_ERROR,
                provider=provider.name,
                error_message="认证 Provider 未返回身份",
                correlation_id=context.correlation_id,
            )
        if result.ok and result.identity is not None and self.identity_sync is not None:
            try:
                local_user = self.identity_sync(result.identity, context)
                if local_user is not None:
                    result.metadata["local_user_id"] = getattr(local_user, "id", local_user)
            except Exception as exc:  # pragma: no cover - defensive boundary
                logger.exception("统一身份同步失败: provider=%s", provider.name)
                result = AuthResult.failure(
                    AUTH_INTERNAL_ERROR,
                    provider=provider.name,
                    error_message="身份同步失败",
                    raw_error=str(exc),
                    correlation_id=context.correlation_id,
                )
        return self._finish(result, context)

    def logout(self, provider_name: str, context: AuthContext | None = None) -> Mapping[str, object]:
        context = context or AuthContext()
        provider = self.registry.get(provider_name)
        if provider is None:
            return {"ok": False, "error_code": AUTH_PROVIDER_NOT_FOUND}
        if not bool(getattr(provider, "enabled", True)):
            return {"ok": False, "error_code": AUTH_PROVIDER_DISABLED}
        try:
            result = dict(provider.logout(context))
        except Exception as exc:  # pragma: no cover - defensive boundary
            logger.exception("认证 Provider 注销失败: provider=%s", provider.name)
            return {"ok": False, "error_code": AUTH_INTERNAL_ERROR}
        result.pop("raw_error", None)
        result.setdefault("ok", True)
        result["provider"] = provider.name
        result["correlation_id"] = context.correlation_id
        return result

    def _finish(self, result: AuthResult, context: AuthContext) -> AuthResult:
        if self.audit_sink is not None:
            try:
                self.audit_sink(result, context)
            except Exception:  # pragma: no cover - audit must not block login
                logger.exception("统一认证审计钩子失败")
        return result
