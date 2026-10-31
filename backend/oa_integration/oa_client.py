"""
OA 泛微 异构接口客户端（方向二：ticket → 用户身份）。

接口约定见 docs/OA跳转异构功能.md：
  POST {OA}/getAccessToken  {"appId": "...", "appSecret": "..."}   → accessToken
  POST {OA}/getTicketInfo   {"accessToken": "...", "ticket": "..."} → userName/realName/workNo/avatar

配置（仅服务器 conf/env.py，不进 git、不进部署包）：
  OA_BASE_URL / OA_APP_ID / OA_APP_SECRET
"""
import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

TIMEOUT = 15


def _oa_base_url() -> str:
    return str(getattr(settings, "OA_BASE_URL", "") or "").rstrip("/")


def get_oa_access_token() -> str:
    """POST /getAccessToken 换取 accessToken（appSecret 必填且校验，见实测发现一）。"""
    base = _oa_base_url()
    if not base:
        raise RuntimeError("服务器未配置 OA_BASE_URL")
    app_id = str(getattr(settings, "OA_APP_ID", "") or "")
    app_secret = str(getattr(settings, "OA_APP_SECRET", "") or "")
    try:
        resp = requests.post(
            f"{base}/getAccessToken",
            json={"appId": app_id, "appSecret": app_secret},
            timeout=TIMEOUT,
        )
        resp.raise_for_status()
        result = resp.json()
    except Exception as e:
        raise RuntimeError(f"getAccessToken 请求失败：{e}") from e
    code = str(result.get("code", ""))
    if code != "200":
        raise RuntimeError(
            result.get("message") or result.get("massage") or f"getAccessToken 返回 {code}"
        )
    return str(result.get("accessToken", "") or "")


def get_oa_ticket_info(access_token: str, ticket: str) -> dict:
    """POST /getTicketInfo 用 ticket 换用户身份（userName/realName/workNo）。"""
    base = _oa_base_url()
    try:
        resp = requests.post(
            f"{base}/getTicketInfo",
            json={"accessToken": access_token, "ticket": ticket},
            timeout=TIMEOUT,
        )
        resp.raise_for_status()
        result = resp.json()
    except Exception as e:
        raise RuntimeError(f"getTicketInfo 请求失败：{e}") from e
    code = str(result.get("code", ""))
    if code != "200":
        raise RuntimeError(result.get("message") or f"getTicketInfo 返回 {code}")
    return {
        "userName": str(result.get("userName", "") or ""),
        "realName": str(result.get("realName", "") or ""),
        "workNo": str(result.get("workNo", "") or ""),
        "avatar": str(result.get("avatar", "") or ""),
    }


def exchange_oa_ticket(ticket: str) -> dict:
    """一步到位：ticket → accessToken → 用户身份。"""
    access_token = get_oa_access_token()
    if not access_token:
        raise RuntimeError("OA 未返回 accessToken")
    return get_oa_ticket_info(access_token, ticket)
