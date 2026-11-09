"""认证 Provider 的最小跨系统契约。

Provider 负责消化 IAM/OA/本地/CAS/OIDC 的差异，业务层只接收 Identity 和
AuthResult。这里不引入任何外部网络客户端，也不保存密钥或长期票据。
"""

from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol, runtime_checkable

from unified_auth.errors import AUTH_INTERNAL_ERROR, public_message


@dataclass(frozen=True)
class AuthContext:
    """一次认证尝试的非敏感上下文。"""

    client_ip: str = ""
    channel: str = "web"
    correlation_id: str = ""
    request: Any = field(default=None, repr=False, compare=False)
    metadata: Mapping[str, Any] = field(default_factory=dict, repr=False, compare=False)


@dataclass(frozen=True)
class Identity:
    """认证成功后交给 DMS 的最小身份对象。"""

    source: str
    subject: str
    username: str
    display_name: str = ""
    email: str = ""
    mobile: str = ""
    org_code: str = ""
    roles: tuple[str, ...] = ()
    attrs: Mapping[str, Any] = field(default_factory=dict, repr=False, compare=False)

    def public_dict(self) -> dict[str, Any]:
        """返回可交给编排层/前端的最小身份，不透传 attrs。"""

        return {
            "source": self.source,
            "subject": self.subject,
            "username": self.username,
            "display_name": self.display_name,
            "email": self.email,
            "mobile": self.mobile,
            "org_code": self.org_code,
            "roles": list(self.roles),
        }


@dataclass
class AuthResult:
    """Provider 的统一输出。raw_error 只用于服务端排障，不进入 public_dict。"""

    ok: bool
    provider: str = ""
    identity: Identity | None = None
    error_code: str = ""
    error_message: str = ""
    raw_error: str = field(default="", repr=False)
    correlation_id: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def success(
        cls,
        identity: Identity,
        *,
        provider: str = "",
        correlation_id: str = "",
        metadata: Mapping[str, Any] | None = None,
    ) -> "AuthResult":
        return cls(
            ok=True,
            provider=provider,
            identity=identity,
            correlation_id=correlation_id,
            metadata=dict(metadata or {}),
        )

    @classmethod
    def failure(
        cls,
        error_code: str,
        *,
        provider: str = "",
        error_message: str = "",
        raw_error: str = "",
        correlation_id: str = "",
        metadata: Mapping[str, Any] | None = None,
    ) -> "AuthResult":
        return cls(
            ok=False,
            provider=provider,
            error_code=error_code,
            error_message=error_message or public_message(error_code),
            raw_error=raw_error,
            correlation_id=correlation_id,
            metadata=dict(metadata or {}),
        )

    def public_dict(self) -> dict[str, Any]:
        """返回可作为新认证 API 响应 data 的低敏结构。"""

        result: dict[str, Any] = {
            "ok": self.ok,
            "provider": self.provider,
            "correlation_id": self.correlation_id,
        }
        if self.ok and self.identity is not None:
            result["identity"] = self.identity.public_dict()
        else:
            result["error_code"] = self.error_code or AUTH_INTERNAL_ERROR
            result["message"] = self.error_message or public_message(self.error_code)
        return result


@runtime_checkable
class IdentityProvider(Protocol):
    """所有身份来源必须实现的最小接口。"""

    name: str
    enabled: bool
    capabilities: tuple[str, ...]

    def authenticate(
        self, credentials: Mapping[str, Any], context: AuthContext
    ) -> AuthResult: ...

    def logout(self, context: AuthContext) -> Mapping[str, Any]: ...
