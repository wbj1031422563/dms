"""只读数据摘要适配器注册表。"""

import re
from collections.abc import Iterable

from .contracts import ApplicationContext, ReadOnlySummaryAdapter


ADAPTER_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{1,31}$")


class AdapterRegistry:
    """管理适配器实例，不管理应用主数据、凭据或外部网络连接。"""

    def __init__(self, adapters: Iterable[ReadOnlySummaryAdapter] | None = None):
        self._adapters: dict[str, ReadOnlySummaryAdapter] = {}
        for adapter in adapters or ():
            self.register(adapter)

    def register(self, adapter: ReadOnlySummaryAdapter, *, replace: bool = False):
        name = str(getattr(adapter, "name", "") or "").strip().lower()
        version = str(getattr(adapter, "version", "") or "").strip()
        if not ADAPTER_NAME_PATTERN.fullmatch(name):
            raise ValueError("Adapter name must match ^[a-z][a-z0-9_-]{1,31}$")
        if not version:
            raise ValueError("Adapter version is required")
        if name in self._adapters and not replace:
            raise ValueError(f"Adapter already registered: {name}")
        self._adapters[name] = adapter
        return adapter

    def unregister(self, name: str) -> None:
        self._adapters.pop(str(name or "").strip().lower(), None)

    def get(self, name: str) -> ReadOnlySummaryAdapter | None:
        return self._adapters.get(str(name or "").strip().lower())

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._adapters))

    def for_context(self, context: ApplicationContext) -> tuple[ReadOnlySummaryAdapter, ...]:
        """返回启用且声明支持当前应用的适配器。"""

        matches = []
        for adapter in self._adapters.values():
            if not bool(getattr(adapter, "enabled", True)):
                continue
            try:
                if adapter.supports(context):
                    matches.append(adapter)
            except Exception:
                # 单个适配器的能力判断不能阻塞其它适配器或门户页面。
                continue
        return tuple(sorted(matches, key=lambda item: str(item.name)))

    def describe(self) -> list[dict[str, object]]:
        """返回低敏运行描述，不暴露适配器配置或连接信息。"""

        return [
            {
                "name": name,
                "version": str(getattr(adapter, "version", "")),
                "enabled": bool(getattr(adapter, "enabled", True)),
                "kind": "read-only-summary",
            }
            for name, adapter in sorted(self._adapters.items())
        ]


adapter_registry = AdapterRegistry()
