"""跨系统集成的稳定、低敏、无 Django 依赖契约。"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping, Protocol, runtime_checkable


SUMMARY_ITEM_KEYS = frozenset(("key", "label", "value", "status", "updated_at"))


@dataclass(frozen=True)
class ApplicationRef:
    """一个跨系统应用的稳定引用，不把 URL 当作主键。"""

    system_code: str
    display_name: str = ""
    access_mode: str = "link"
    target: str = ""
    release_state: str = "link"


@dataclass(frozen=True)
class ApplicationContext:
    """适配器和子系统之间传递的最小请求上下文。"""

    application: ApplicationRef
    subject: str = ""
    username: str = ""
    scopes: tuple[str, ...] = ()
    roles: tuple[str, ...] = ()
    channel: str = "portal"
    correlation_id: str = ""
    metadata: Mapping[str, Any] = field(default_factory=dict, repr=False, compare=False)

    def public_dict(self) -> dict[str, Any]:
        """只返回可以进入日志或前端诊断的上下文，不透传 metadata。"""

        return {
            "system_code": self.application.system_code,
            "subject": self.subject,
            "username": self.username,
            "scopes": list(self.scopes),
            "roles": list(self.roles),
            "channel": self.channel,
            "correlation_id": self.correlation_id,
        }


@dataclass(frozen=True)
class AdapterResult:
    """只读摘要适配器的统一结果，避免把上游响应原样透传。"""

    ok: bool
    items: tuple[Mapping[str, Any], ...] = ()
    total: int = 0
    generated_at: str = ""
    error_code: str = ""
    message: str = ""
    retryable: bool = False

    @classmethod
    def success(
        cls,
        items: tuple[Mapping[str, Any], ...] | list[Mapping[str, Any]] = (),
        *,
        generated_at: str = "",
    ) -> "AdapterResult":
        normalized = tuple(items)
        return cls(
            ok=True,
            items=normalized,
            total=len(normalized),
            generated_at=generated_at or datetime.now(timezone.utc).isoformat(),
        )

    @classmethod
    def failure(
        cls,
        error_code: str,
        message: str,
        *,
        retryable: bool = False,
    ) -> "AdapterResult":
        return cls(
            ok=False,
            error_code=str(error_code or "ADAPTER_UNAVAILABLE"),
            message=str(message or "数据暂不可用"),
            retryable=bool(retryable),
        )

    def public_dict(self) -> dict[str, Any]:
        """输出稳定摘要；失败时不包含上游正文或异常堆栈。"""

        if not self.ok:
            return {
                "ok": False,
                "error_code": self.error_code or "ADAPTER_UNAVAILABLE",
                "message": self.message or "数据暂不可用",
                "retryable": self.retryable,
            }
        safe_items = []
        for item in self.items:
            if not isinstance(item, Mapping):
                continue
            safe_item = {
                key: value
                for key, value in item.items()
                if key in SUMMARY_ITEM_KEYS and isinstance(value, (str, int, float, bool))
            }
            safe_items.append(safe_item)
        return {
            "ok": True,
            "items": safe_items,
            "total": len(safe_items),
            "generated_at": self.generated_at,
        }


@runtime_checkable
class ReadOnlySummaryAdapter(Protocol):
    """未来数据摘要适配器必须实现的最小接口。"""

    name: str
    version: str
    enabled: bool

    def supports(self, context: ApplicationContext) -> bool: ...

    def fetch(self, context: ApplicationContext) -> AdapterResult: ...
