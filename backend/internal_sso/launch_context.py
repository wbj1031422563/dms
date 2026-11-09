"""跨系统跳转的非敏感上下文契约。"""

import re
import uuid

from .protocol import InternalSsoProtocolError, normalize_target


IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,95}$")
CORRELATION_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$")
MAX_RETURN_URL_LENGTH = 512


def _normalize_identifier(value, field, default, pattern=IDENTIFIER_PATTERN):
    normalized = str(value or default).strip()
    if not pattern.fullmatch(normalized):
        raise InternalSsoProtocolError(f"{field} 格式无效")
    return normalized


def _normalize_return_url(value):
    normalized = str(value or "/home").strip()
    if (
        len(normalized) > MAX_RETURN_URL_LENGTH
        or not normalized.startswith("/")
        or normalized.startswith("//")
        or any(ord(char) < 32 for char in normalized)
    ):
        raise InternalSsoProtocolError("return_url 必须是站内路径")
    return normalized


def normalize_launch_context(target, raw=None):
    """校验并返回可写入审计、可传给 Adapter 的最小跳转上下文。

    只允许场景、回跳路径和关联 ID，不承载 ticket、token、secret 或外部完整 URL。
    target 以服务端请求参数为准，客户端上下文中的 target 只用于一致性校验。
    """

    target = normalize_target(target)
    payload = raw if isinstance(raw, dict) else {}
    context_target = str(payload.get("target") or "").strip()
    if context_target and normalize_target(context_target) != target:
        raise InternalSsoProtocolError("launch_context 的 target 与请求目标不一致")
    return {
        "source": _normalize_identifier(payload.get("source"), "source", "dms-portal"),
        "target": target,
        "scene": _normalize_identifier(payload.get("scene"), "scene", "portal-app"),
        "return_url": _normalize_return_url(payload.get("return_url")),
        "correlation_id": _normalize_identifier(
            payload.get("correlation_id"),
            "correlation_id",
            f"c-{uuid.uuid4().hex}",
            pattern=CORRELATION_ID_PATTERN,
        ),
    }
