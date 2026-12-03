"""内部 SSO v1 协议的无 Django 依赖部分，供 DMS 和后续子系统复用。"""

import hashlib
import hmac
import re
from dataclasses import dataclass
from urllib.parse import urlencode, urlsplit


PROTOCOL_VERSION = "v1"
MAX_TICKET_LENGTH = 256
TARGET_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")
STATE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{32,128}$")
AUTHORIZE_PATH = "/internal-authorize"


class InternalSsoProtocolError(ValueError):
    """请求不符合内部 SSO 协议。"""


def normalize_target(target: str) -> str:
    value = str(target or "").strip()
    if not TARGET_PATTERN.fullmatch(value):
        raise InternalSsoProtocolError("target 格式无效")
    return value


def normalize_ticket(ticket: str) -> str:
    value = str(ticket or "").strip()
    if not value:
        raise InternalSsoProtocolError("票据为空")
    if len(value) > MAX_TICKET_LENGTH or any(ord(char) < 32 for char in value):
        raise InternalSsoProtocolError("票据格式无效")
    return value


def normalize_state(state: str) -> str:
    if not isinstance(state, str) or not STATE_PATTERN.fullmatch(state):
        raise InternalSsoProtocolError("独立入口 state 格式无效")
    return state


def build_authorize_url(dms_base_url: str, target: str, state: str) -> str:
    """子系统生成浏览器授权入口，原业务路径留在子系统自己的会话中。"""
    base = dms_base_url.rstrip("/")
    parsed = urlsplit(base)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.query
        or parsed.fragment
        or "\\" in base
        or any(ord(char) < 33 for char in base)
    ):
        raise InternalSsoProtocolError("DMS 门户地址必须为不带账号、参数或锚点的 HTTP(S) 地址")
    query = urlencode({"target": normalize_target(target), "state": normalize_state(state)})
    return f"{base}/#{AUTHORIZE_PATH}?{query}"


def sign_target_bound(ticket: str, target: str, timestamp: int, secret: str) -> str:
    """生成 target|ticket|ts 的 HMAC-SHA256 hex 签名。"""
    ticket = normalize_ticket(ticket)
    target = normalize_target(target)
    secret = str(secret or "").strip()
    if not secret:
        raise InternalSsoProtocolError("目标系统密钥为空")
    timestamp = int(timestamp)
    message = f"{target}|{ticket}|{timestamp}"
    return hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()


def build_introspect_payload(ticket: str, target: str, timestamp: int, secret: str) -> dict:
    """生成目标系统 introspect 请求体，不包含任何额外业务字段。"""
    return {
        "ticket": normalize_ticket(ticket),
        "target": normalize_target(target),
        "ts": int(timestamp),
        "sig": sign_target_bound(ticket, target, timestamp, secret),
    }


@dataclass(frozen=True)
class InternalSsoIdentity:
    """跨系统只传递的最小身份字段。"""

    user_id: str = ""
    username: str = ""
    name: str = ""
    work_no: str = ""
    email: str = ""
    mobile: str = ""
    dept_id: str = ""
    dept_name: str = ""

    @classmethod
    def from_payload(cls, payload: dict):
        if not isinstance(payload, dict):
            raise InternalSsoProtocolError("身份响应不是对象")
        identity = cls(
            user_id=str(payload.get("user_id") or "").strip(),
            username=str(payload.get("username") or "").strip(),
            name=str(payload.get("name") or "").strip(),
            work_no=str(payload.get("work_no") or "").strip(),
            email=str(payload.get("email") or "").strip(),
            mobile=str(payload.get("mobile") or "").strip(),
            dept_id=str(payload.get("dept_id") or "").strip(),
            dept_name=str(payload.get("dept_name") or "").strip(),
        )
        if not identity.work_no and not identity.username:
            raise InternalSsoProtocolError("身份响应缺少工号或账号")
        return identity

    def to_payload(self) -> dict:
        return {
            "user_id": self.user_id,
            "username": self.username,
            "name": self.name,
            "work_no": self.work_no,
            "email": self.email,
            "mobile": self.mobile,
            "dept_id": self.dept_id,
            "dept_name": self.dept_name,
        }
