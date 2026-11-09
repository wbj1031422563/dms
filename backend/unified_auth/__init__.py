"""统一认证适配层的稳定公共接口。"""

from .coordinator import AuthCoordinator
from .providers.base import AuthContext, AuthResult, Identity, IdentityProvider
from .registry import ProviderRegistry, provider_registry

__all__ = [
    "AuthContext",
    "AuthCoordinator",
    "AuthResult",
    "Identity",
    "IdentityProvider",
    "ProviderRegistry",
    "provider_registry",
]
