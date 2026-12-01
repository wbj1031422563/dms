"""外部待办适配器契约。

适配器只负责把外部系统的只读待办转换成统一分页结构，不负责登录、写入或凭据管理。
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol


@dataclass(frozen=True)
class AdapterTaskPage:
    """一次只读待办拉取结果。"""

    items: tuple[dict[str, Any], ...]
    next_cursor: str | None = None
    synced_at: datetime | None = None


class ReadOnlyTaskAdapter(Protocol):
    """外部系统只读待办适配器的最小协议。"""

    source_code: str

    def fetch_tasks(
        self, *, user: Any, cursor: str | None = None, limit: int = 50
    ) -> AdapterTaskPage: ...


_TASK_ADAPTERS: dict[str, ReadOnlyTaskAdapter] = {}


def register_task_adapter(adapter: ReadOnlyTaskAdapter) -> None:
    source_code = str(adapter.source_code or "").strip()
    if not source_code:
        raise ValueError("task adapter source_code 不能为空")
    _TASK_ADAPTERS[source_code] = adapter


def unregister_task_adapter(source_code: str) -> None:
    _TASK_ADAPTERS.pop(str(source_code or "").strip(), None)


def get_task_adapter(source_code: str) -> ReadOnlyTaskAdapter | None:
    return _TASK_ADAPTERS.get(str(source_code or "").strip())


def registered_task_adapter_codes() -> set[str]:
    return set(_TASK_ADAPTERS)
