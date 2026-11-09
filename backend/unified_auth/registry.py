"""Provider 注册表；只管理实例和能力，不管理 secret。"""

import re
from collections.abc import Iterable

from .providers.base import IdentityProvider


_PROVIDER_NAME = re.compile(r"^[a-z][a-z0-9_-]{1,31}$")


class ProviderRegistry:
    def __init__(self, providers: Iterable[IdentityProvider] | None = None):
        self._providers: dict[str, IdentityProvider] = {}
        for provider in providers or ():
            self.register(provider)

    def register(self, provider: IdentityProvider, *, replace: bool = False) -> IdentityProvider:
        name = str(getattr(provider, "name", "") or "").strip().lower()
        if not _PROVIDER_NAME.fullmatch(name):
            raise ValueError("Provider name must match ^[a-z][a-z0-9_-]{1,31}$")
        if name in self._providers and not replace:
            raise ValueError(f"Provider already registered: {name}")
        self._providers[name] = provider
        return provider

    def unregister(self, name: str) -> None:
        self._providers.pop(str(name or "").strip().lower(), None)

    def get(self, name: str) -> IdentityProvider | None:
        return self._providers.get(str(name or "").strip().lower())

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._providers))

    def describe(self) -> list[dict[str, object]]:
        return [
            {
                "name": name,
                "enabled": bool(getattr(provider, "enabled", True)),
                "capabilities": list(getattr(provider, "capabilities", ()) or ()),
            }
            for name, provider in sorted(self._providers.items())
        ]


provider_registry = ProviderRegistry()
