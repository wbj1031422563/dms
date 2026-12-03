"""可复制到自研子系统的内部 SSO 服务端客户端。"""

import time

import requests

from .protocol import (
    InternalSsoIdentity,
    InternalSsoProtocolError,
    build_introspect_payload,
    normalize_state,
)


class InternalSsoClient:
    """目标系统服务端调用 DMS introspect 的最小客户端。

    secret 只应从服务端环境变量或密码管理系统读取，不能传给前端。
    """

    def __init__(self, introspect_url, target, secret, timeout=10, http=None):
        self.introspect_url = str(introspect_url or "").strip()
        self.target = str(target or "").strip()
        self.secret = str(secret or "").strip()
        self.timeout = timeout
        self.http = http or requests

    def build_payload(self, ticket, timestamp=None):
        timestamp = int(time.time()) if timestamp is None else int(timestamp)
        return build_introspect_payload(ticket, self.target, timestamp, self.secret)

    def exchange_ticket(self, ticket, *, state=""):
        """调用 introspect 并返回 (success, identity_dict_or_error)。"""
        try:
            payload = self.build_payload(ticket)
            if state:
                payload["state"] = normalize_state(state)
        except (TypeError, ValueError, InternalSsoProtocolError) as exc:
            return False, str(exc)
        if not self.introspect_url.startswith(("http://", "https://")):
            return False, "introspect 地址必须是 http/https URL"
        try:
            response = self.http.post(
                self.introspect_url,
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            body = response.json()
        except requests.RequestException as exc:
            return False, f"认证中心不可达: {exc}"
        except (TypeError, ValueError):
            return False, "认证中心响应格式异常"

        if not isinstance(body, dict):
            return False, "认证中心响应格式异常"
        if body.get("code") != 2000:
            return False, body.get("msg") or "认证中心拒绝票据"
        try:
            identity = InternalSsoIdentity.from_payload(body.get("data"))
        except InternalSsoProtocolError as exc:
            return False, str(exc)
        return True, identity.to_payload()
