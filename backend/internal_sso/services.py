"""
内部 SSO 票据服务：DMS 作为内部身份中心签发/验证一次性 ticket。

设计：docs/统一认证框架设计/05-内部多系统SSO.md
"""
import hashlib
import hmac
import secrets
import time

import requests
from django.conf import settings
from django.core.cache import cache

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


def _check_url(url: str, target: str) -> str:
    url = str(url or "").strip()
    if not url.startswith(("http://", "https://")):
        raise ValueError(f"目标系统地址配置异常: {target}")
    return url


def resolve_target_url(target: str) -> str:
    """目标系统标识 → 其 sso-ticket 落地地址（只允许登记过的目标，防开放重定向）。"""
    return _check_url(_target_entry(target).get("landing", ""), target)


def resolve_introspect_url(target: str) -> str:
    """目标系统标识 → 其 introspect 接口地址（入站时 DMS 向它换身份）。"""
    url = _target_entry(target).get("introspect", "")
    if not url:
        raise ValueError(f"目标系统未登记 introspect 地址: {target}")
    return _check_url(url, target)


def issue_ticket(user) -> str:
    """为已登录用户签发一次性 ticket，身份来自 IAM 同步的本地用户数据。"""
    ticket = secrets.token_hex(32)
    dept = getattr(user, "dept", None)
    cache.set(
        TICKET_PREFIX + ticket,
        {
            "user_id": user.id,
            "username": user.username,
            "name": user.name or "",
            "work_no": getattr(user, "first_name", "") or "",
            "email": getattr(user, "email", "") or "",
            "mobile": getattr(user, "mobile", "") or "",
            "dept_id": dept.id if dept else "",
            "dept_name": dept.name if dept else "",
        },
        TICKET_TTL_SECONDS,
    )
    return ticket


def sign(ticket: str, ts: int) -> str:
    """HMAC-SHA256 签名（目标系统调 introspect 时携带）。"""
    secret = _shared_secret()
    if not secret:
        raise RuntimeError("服务器未配置 INTERNAL_SSO_SHARED_SECRET")
    return hmac.new(
        secret.encode(), f"{ticket}|{ts}".encode(), hashlib.sha256
    ).hexdigest()


def verify_signature(ticket: str, ts: int, sig: str) -> bool:
    """验签：HMAC 一致 + 时间戳偏差 ≤ 5 分钟。"""
    try:
        expected = sign(ticket, ts)
    except RuntimeError:
        return False
    if not sig or not hmac.compare_digest(expected, sig.lower()):
        return False
    return abs(int(time.time()) - int(ts)) <= SIG_SKEW_SECONDS


def introspect(ticket: str, ts: int, sig: str):
    """验签 → 取票并删除 → 返回身份。失败返回 (False, 原因)。"""
    if not ticket or not verify_signature(ticket, ts, sig):
        return False, "签名无效或已过期"
    payload = cache.get(TICKET_PREFIX + ticket)
    cache.delete(TICKET_PREFIX + ticket)
    if not payload:
        return False, "票据无效或已过期"
    return True, payload


def exchange_with_target(target: str, ticket: str):
    """入站：DMS 拿着兄弟系统签发的 ticket 向其 introspect 换身份（同一 HMAC 协议）。"""
    try:
        url = resolve_introspect_url(target)
        ts = int(time.time())
        sig = sign(ticket, ts)
    except (ValueError, RuntimeError) as e:
        return False, str(e)
    try:
        resp = requests.post(
            url, json={"ticket": ticket, "ts": ts, "sig": sig}, timeout=10
        )
        resp.raise_for_status()
        body = resp.json()
    except Exception as e:
        return False, f"目标系统不可达: {e}"
    if body.get("code") != 2000 or not isinstance(body.get("data"), dict):
        return False, body.get("msg") or "目标系统返回异常"
    return True, body["data"]
