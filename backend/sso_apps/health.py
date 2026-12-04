"""受控的应用目录健康检查。

健康检查只接受数据库中已经登记的 URL，由管理员显式触发；调用方不能把临时
URL 传进来。请求不跟随重定向、不读取响应正文，结果只保留状态摘要，避免把
健康检查变成开放代理或敏感信息采集入口。
"""

from urllib.parse import urlparse

import requests


HEALTH_TIMEOUT = (3, 5)


def normalize_health_url(value: str) -> str:
    """校验健康检查 URL，并拒绝不应出现在服务端请求中的 URL 形态。"""

    url = str(value or "").strip()
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("健康检查地址必须是 http:// 或 https:// URL")
    if parsed.username or parsed.password:
        raise ValueError("健康检查地址不允许携带账号或密码")
    if parsed.fragment:
        raise ValueError("健康检查地址不允许携带 fragment")
    try:
        if parsed.port is not None and not 1 <= parsed.port <= 65535:
            raise ValueError("健康检查地址端口无效")
    except ValueError as exc:
        raise ValueError("健康检查地址端口无效") from exc
    return url


def _close_response(response) -> None:
    close = getattr(response, "close", None)
    if callable(close):
        close()


def probe_health_url(url: str, *, http=None) -> dict[str, str]:
    """探测登记地址并返回可直接保存的低敏结果。

    2xx 视为正常；HEAD 不支持时使用不读取正文的流式 GET。所有网络异常统一
    为低敏摘要，不把异常对象或目标系统响应内容写进数据库。
    """

    normalized_url = normalize_health_url(url)
    client = http or requests
    response = None
    try:
        response = client.head(
            normalized_url,
            allow_redirects=False,
            timeout=HEALTH_TIMEOUT,
        )
        if getattr(response, "status_code", None) == 405:
            _close_response(response)
            response = client.get(
                normalized_url,
                headers={"Range": "bytes=0-0"},
                allow_redirects=False,
                stream=True,
                timeout=HEALTH_TIMEOUT,
            )
        status_code = int(getattr(response, "status_code", 0) or 0)
        healthy = 200 <= status_code < 300
        return {
            "status": "healthy" if healthy else "unhealthy",
            "message": f"HTTP {status_code}" if status_code else "未获得 HTTP 状态",
        }
    except requests.RequestException:
        return {"status": "unhealthy", "message": "请求失败或目标系统不可达"}
    finally:
        _close_response(response)


def probe_api_url(url: str, *, http=None) -> dict[str, str]:
    """检查已登记 API 根地址的可达性，不携带业务凭证、不读取响应正文。

    401/403 说明网络和路由通常可达，但仍需要目标系统授权，因此单独返回
    ``unauthorized``，避免把“需要授权”误报成“服务不可用”。
    """

    result = probe_health_url(url, http=http)
    message = str(result.get("message") or "")
    if message in {"HTTP 401", "HTTP 403"}:
        return {"status": "unauthorized", "message": message}
    if result.get("status") == "healthy":
        return {"status": "available", "message": message}
    return {"status": "unavailable", "message": message}
