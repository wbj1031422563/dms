"""
内部 SSO 票据服务：DMS 作为内部身份中心签发/验证一次性 ticket。

设计：docs/统一认证框架设计/05-内部多系统SSO.md
"""
import hashlib
import hmac
import secrets
import time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from django.conf import settings
from django.core.cache import cache

from dvadmin.utils.one_time_cache import consume_cached_credential

from .client import InternalSsoClient
from .protocol import normalize_state, sign_target_bound

TICKET_TTL_SECONDS = 60        # 一次性、60 秒、用后即删
SIG_SKEW_SECONDS = 300         # 签名时间戳允许偏差
TICKET_PREFIX = "internal_sso_ticket:"


def _shared_secret() -> str:
    return str(getattr(settings, "INTERNAL_SSO_SHARED_SECRET", "") or "")


def _targets() -> dict:
    return dict(getattr(settings, "INTERNAL_SSO_TARGETS", {}) or {})


def _target_entry(target: str) -> dict:
    """目标系统登记项：{"landing": 落地地址, "introspect": 换身份接口}；兼容旧字符串（仅 landing）。"""
    targets = _targets()
    if target not in targets:
        raise ValueError(f"未登记的内部目标系统: {target}")
    entry = targets[target]
    if isinstance(entry, str):
        return {"landing": entry, "introspect": ""}
    return dict(entry or {})


def _target_secret(target: str = "") -> str:
    """优先使用目标系统独立密钥，兼容旧的全局共享密钥。"""
    if target:
        try:
            entry = _target_entry(target)
        except ValueError:
            entry = {}
        secret = str(entry.get("secret") or entry.get("shared_secret") or "").strip()
        if secret:
            return secret
        if getattr(settings, "INTERNAL_SSO_REQUIRE_TARGET_SECRET", False):
            return ""
    return _shared_secret()


def _check_url(url: str, target: str) -> str:
    url = str(url or "").strip()
    parsed = urlsplit(url)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or "\\" in url
        or any(ord(char) < 33 for char in url)
    ):
        raise ValueError(f"目标系统地址配置异常: {target}")
    _ = parsed.port
    return url


def resolve_target_url(target: str) -> str:
    """目标系统标识 → 其 sso-ticket 落地地址（只允许登记过的目标，防开放重定向）。"""
    return _check_url(_target_entry(target).get("landing", ""), target)


def build_ticket_redirect(url: str, ticket: str, state: str = "") -> str:
    def append_credentials(query):
        params = [(key, value) for key, value in parse_qsl(query, keep_blank_values=True) if key not in {"ticket", "state"}]
        params.append(("ticket", ticket))
        if state:
            params.append(("state", state))
        return urlencode(params)

    parts = urlsplit(url)
    if parts.fragment.startswith("/"):
        route, _, query = parts.fragment.partition("?")
        return urlunsplit(parts._replace(fragment=f"{route}?{append_credentials(query)}"))
    return urlunsplit(parts._replace(query=append_credentials(parts.query)))


def standalone_entry_enabled(entry) -> bool:
    """独立入口只对已启用且具有自己密钥的目标开放。"""
    return (
        isinstance(entry, dict)
        and entry.get("standalone_enabled") is True
        and bool(str(entry.get("secret") or entry.get("shared_secret") or "").strip())
    )


class StandaloneEntryDisabled(ValueError):
    pass


def resolve_introspect_url(target: str) -> str:
    """目标系统标识 → 其 introspect 接口地址（入站时 DMS 向它换身份）。"""
    url = _target_entry(target).get("introspect", "")
    if not url:
        raise ValueError(f"目标系统未登记 introspect 地址: {target}")
    return _check_url(url, target)


def issue_ticket(user, target: str = "", *, state: str = "") -> str:
    """为已登录用户签发一次性 ticket，身份来自 IAM 同步的本地用户数据。"""
    target = str(target or "").strip()
    if not target:
        raise ValueError("内部 SSO 票据必须绑定目标系统")
    entry = _target_entry(target)  # 先做白名单校验，避免签发无法消费的票据
    if state:
        state = normalize_state(state)
        if not standalone_entry_enabled(entry):
            raise StandaloneEntryDisabled("目标系统未启用独立入口或未配置独立密钥")
    if not _target_secret(target):
        raise ValueError(f"目标系统未配置内部 SSO 密钥: {target}")
    ticket = secrets.token_hex(32)
    dept = getattr(user, "dept", None)
    cache.set(
        TICKET_PREFIX + ticket,
        {
            "target": target,
            "issuer": "dms",
            "user_id": user.id,
            "username": user.username,
            "name": user.name or "",
            "work_no": getattr(user, "first_name", "") or "",
            "email": getattr(user, "email", "") or "",
            "mobile": getattr(user, "mobile", "") or "",
            "dept_id": dept.id if dept else "",
            "dept_name": dept.name if dept else "",
            **({"state": state} if state else {}),
        },
        TICKET_TTL_SECONDS,
    )
    return ticket


def sign(ticket: str, ts: int, target: str = "") -> str:
    """HMAC-SHA256 签名；新协议把 target 纳入签名，旧调用仍可兼容。"""
    target = str(target or "").strip()
    secret = _target_secret(target)
    if not secret:
        raise RuntimeError("服务器未配置内部 SSO 密钥")
    if target:
        try:
            return sign_target_bound(ticket, target, ts, secret)
        except ValueError as exc:
            raise RuntimeError(str(exc)) from exc
    message = f"{target}|{ticket}|{ts}" if target else f"{ticket}|{ts}"
    return hmac.new(
        secret.encode(), message.encode(), hashlib.sha256
    ).hexdigest()


def verify_signature(ticket: str, ts: int, sig: str, target: str = "") -> bool:
    """验签：目标系统绑定的 HMAC + 时间戳偏差 ≤ 5 分钟。"""
    try:
        timestamp = int(ts)
    except (TypeError, ValueError, OverflowError):
        return False
    try:
        expected = sign(ticket, timestamp, target)
    except RuntimeError:
        return False
    if not sig or not hmac.compare_digest(expected, sig.lower()):
        return False
    return abs(int(time.time()) - timestamp) <= SIG_SKEW_SECONDS


def introspect(ticket: str, ts: int, sig: str, target: str = "", *, state: str = ""):
    """验证目标绑定、验签、原子化消费票据，再返回身份。"""
    if not ticket:
        return False, "票据无效或已过期"
    payload = cache.get(TICKET_PREFIX + ticket)
    if not payload:
        return False, "票据无效或已过期"

    ticket_target = str(payload.get("target") or "").strip()
    target = str(target or "").strip()
    if ticket_target and target != ticket_target:
        return False, "票据目标系统不匹配"
    # 新票据必须使用绑定 target 的签名；仅对历史无 target 票据兼容旧签名。
    if not verify_signature(ticket, ts, sig, ticket_target or target):
        return False, "签名无效或已过期"

    expected_state = payload.get("state", "")
    if state or expected_state:
        try:
            state = normalize_state(state)
        except ValueError:
            return False, "票据关联的登录请求不匹配"
        if not hmac.compare_digest(expected_state, state):
            return False, "票据关联的登录请求不匹配"
        if not standalone_entry_enabled(_targets().get(target)):
            return False, "目标系统的独立入口已关闭"

    consumed = consume_cached_credential(TICKET_PREFIX + ticket, TICKET_TTL_SECONDS)
    if not consumed:
        return False, "票据无效或已过期"
    consumed.pop("state", None)
    return True, consumed


def exchange_with_target(target: str, ticket: str):
    """入站：DMS 拿着兄弟系统签发的 ticket 向其 introspect 换身份（同一 HMAC 协议）。"""
    try:
        url = resolve_introspect_url(target)
        secret = _target_secret(target)
        if not secret:
            raise RuntimeError("服务器未配置内部 SSO 密钥")
    except (ValueError, RuntimeError) as e:
        return False, str(e)
    client = InternalSsoClient(url, target, secret, timeout=10)
    return client.exchange_ticket(ticket)
