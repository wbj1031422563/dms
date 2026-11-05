"""内部多系统 SSO：DMS 作为内部身份中心。"""

from .client import InternalSsoClient
from .protocol import InternalSsoIdentity, InternalSsoProtocolError

__all__ = ["InternalSsoClient", "InternalSsoIdentity", "InternalSsoProtocolError"]
