# -*- coding: utf-8 -*-
"""
与 IAM 后端接口对接：校验 token + 获取用户属性。
所有请求由后端发起，不暴露 appId/appKey 给前端。
"""
import base64
import hashlib
import json
import logging
import os
import re
import requests
from typing import Any
from urllib.parse import urlencode, quote

from django.conf import settings

_uv_application_log = logging.getLogger("uvicorn.error")

try:
    from Cryptodome.Cipher import DES
except ImportError:  # pragma: no cover
    DES = None  # type: ignore[misc, assignment]


def _iam_base_url():
    return getattr(settings, "IAM_BASE_URL", "https://iam.weichai.com").rstrip("/")


def _iam_app_id():
    return getattr(settings, "IAM_APP_ID", "YOUR_APP_ID")


def _iam_app_key():
    return getattr(settings, "IAM_APP_KEY", "")


def _iam_entity_id():
    return getattr(settings, "IAM_ENTITY_ID", _iam_app_id())


def _iam_zombie_token():
    return getattr(settings, "IAM_ZOMBIE_TOKEN", "zacc_test:qwer1234")


def _evp_bytes_to_key_openssl_md5(password: bytes, salt: bytes, key_len: int, iv_len: int) -> tuple[bytes, bytes]:
    """OpenSSL enc 兼容的 EVP_BytesToKey（MD5，迭代 1）。"""
    derived = b""
    prev = b""
    while len(derived) < key_len + iv_len:
        prev = hashlib.md5(prev + password + salt).digest()
        derived += prev
    return derived[:key_len], derived[key_len : key_len + iv_len]


def openssl_salted_des_encrypt_password(plaintext: str, passphrase: str) -> str:
    """
    竹云 Restful 文档：密码需 DES 加密，示例为 OpenSSL Salted__ 格式（DES-CBC + EVP_BytesToKey）。
    依赖 pycryptodome 的 Cryptodome.Cipher.DES。
    """
    if DES is None:
        raise RuntimeError("未安装 pycryptodome，无法加密 IAM Restful 密码（请安装 pycryptodome）")
    salt = os.urandom(8)
    key, iv = _evp_bytes_to_key_openssl_md5(passphrase.encode("utf-8"), salt, 8, 8)
    cipher = DES.new(key, DES.MODE_CBC, iv)
    plain_bytes = plaintext.encode("utf-8")
    pad_len = 8 - (len(plain_bytes) % 8)
    plain_bytes += bytes([pad_len]) * pad_len
    ciphertext = cipher.encrypt(plain_bytes)
    return base64.b64encode(b"Salted__" + salt + ciphertext).decode("ascii")


def _sync_sm4_enabled() -> bool:
    """与 IAM 组织/用户同步（sync_protocol）是否启用 SM4 一致。"""
    raw = getattr(settings, "IAM_SYNC_SM4_ENABLE", False)
    return str(raw).strip().lower() in {"1", "true", "yes", "on"}


def iam_restful_diag_enabled() -> bool:
    """联调：在日志或 API data 中附带 IAM Restful 诊断信息（勿在生产长期开启）。"""
    if getattr(settings, "IAM_RESTFUL_DIAG_LOG", False):
        return True
    if getattr(settings, "DEBUG", False):
        return True
    if getattr(settings, "ENABLE_LOGIN_ANALYSIS_LOG", False):
        return True
    return False


def effective_idp_password_mode_label() -> str:
    """当前 IDPAuthenticate 实际采用的密码形态（用于日志/诊断，不含密钥）。"""
    mode = str(getattr(settings, "IAM_IDP_PASSWORD_MODE", "plain") or "plain").strip().lower()
    if mode in {"plain", "none", ""}:
        return "plain"
    if mode == "auto":
        return "sm4" if _sync_sm4_enabled() else "plain"
    if mode in {"sm4", "sm4_sync", "sm4_same_as_sync"}:
        return "sm4"
    return mode if mode else "plain"


def prepare_idp_authenticate_password(raw_password: str) -> str:
    """
    将登录框明文密码转为 IAM IDPAuthenticate 所需形式。
    - plain（默认）：原样提交 password；与潍柴 iam.weichai.com 上 Postman 明文 x-www-form-urlencoded 一致。
    - openssl_des_salted：竹云文档 OpenSSL Salted__ + DES-CBC（IAM_RESTFUL_DES_PASSPHRASE）；若入参已是 U2FsdGVkX1... 则原样透传。
    - sm4 / sm4_sync / sm4_same_as_sync：与 IAM 组织用户同步相同，调用 sync_protocol.sm4_encrypt_text。
    - auto：IAM_SYNC_SM4_ENABLE 为真时用 sm4，否则 plain（需 DES 请显式设 openssl_des_salted）。
    """
    mode = str(getattr(settings, "IAM_IDP_PASSWORD_MODE", "plain") or "plain").strip().lower()
    if mode in {"plain", "none", ""}:
        return raw_password
    s = raw_password if isinstance(raw_password, str) else str(raw_password)
    stripped = s.strip()
    if mode == "auto":
        mode = "sm4" if _sync_sm4_enabled() else "plain"
    if mode in {"sm4", "sm4_sync", "sm4_same_as_sync"}:
        from .sync_protocol import IAMProtocolError, sm4_encrypt_text

        try:
            return sm4_encrypt_text(s)
        except IAMProtocolError as exc:
            raise RuntimeError(f"IAM Restful 密码 SM4 加密失败（与同步 IAM_SYNC_SM4_* 一致）: {exc}") from exc
    if stripped.startswith("U2FsdGVkX1") and len(stripped) > 24:
        return s
    passphrase = str(getattr(settings, "IAM_RESTFUL_DES_PASSPHRASE", "PassB01II71") or "PassB01II71")
    return openssl_salted_des_encrypt_password(s, passphrase)


def validate_cas_p3_service_ticket(service: str, ticket: str) -> dict[str, Any]:
    """
    CAS 3.0 p3/serviceValidate：校验一次性票据 ST，从 XML 中解析属性。
    返回与 IAM getIDPUserAttributes 对齐的扁平字段（employeeNumber、mail），供本地用户匹配。
    潍柴 IAM 若校验路径不同，可通过 settings.IAM_CAS_SERVICE_VALIDATE_PATH 覆盖（默认 /cas/p3/serviceValidate）。
    """
    base = _iam_base_url().rstrip("/")
    path = str(getattr(settings, "IAM_CAS_SERVICE_VALIDATE_PATH", "/cas/p3/serviceValidate") or "/cas/p3/serviceValidate")
    if not path.startswith("/"):
        path = "/" + path
    url = f"{base}{path}"
    try:
        resp = requests.get(url, params={"service": service, "ticket": ticket}, timeout=25)
        resp.raise_for_status()
    except Exception as e:
        raise RuntimeError(f"CAS 校验请求失败: {e}") from e
    text = resp.text or ""
    low = text.lower()
    if "authenticationfailure" in low:
        m = re.search(r"<[^:>]*:?authenticationFailure[^>]*>\s*([^<]*)", text, re.I | re.S)
        detail = (m.group(1) or "").strip() if m else ""
        raise ValueError(detail or "CAS 票据校验失败")
    if "authenticationsuccess" not in low:
        raise ValueError("CAS 返回格式异常（未见 authenticationSuccess），请核对 IAM_CAS_SERVICE_VALIDATE_PATH 与 IAM 环境")

    m_user = re.search(r"<(?:cas:)?user[^>]*>\s*([^<]+?)\s*</(?:cas:)?user>", text, re.I)
    principal = (m_user.group(1) or "").strip() if m_user else ""

    attrs_flat: dict[str, str] = {}
    for m in re.finditer(
        r'<(?:cas:)?attribute\s+name="([^"]+)"[^>]*>\s*([^<]*?)\s*</(?:cas:)?attribute>',
        text,
        re.I,
    ):
        attrs_flat[m.group(1)] = (m.group(2) or "").strip()

    emp = str(attrs_flat.get("employeeNumber") or attrs_flat.get("employee_number") or "").strip()
    mail = str(attrs_flat.get("mail") or attrs_flat.get("email") or "").strip()
    if not mail and principal:
        mail = principal
    return {"employeeNumber": emp, "mail": mail}


def _parse_iam_response(resp: requests.Response) -> dict[str, Any]:
    try:
        return resp.json()
    except ValueError:
        # 兼容 JSONP 形态：callback({...})
        text = (resp.text or "").strip()
        match = re.match(r"^[A-Za-z0-9_$.]+\((.*)\)\s*;?$", text)
        if match:
            content = match.group(1).strip()
            try:
                parsed = json.loads(content)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                pass
        if text == "{}":
            return {}
        raise RuntimeError(f"IAM 返回非 JSON 内容: {text[:200]}")


def get_idp_token(remote_ip: str, jsonp_callback: str | None = None) -> dict[str, Any]:
    """
    调 IAM getIDPToken 获取票据，返回原始 data 对象。
    """
    url = f"{_iam_base_url()}/idp/restful/getIDPToken"
    params = {
        "appId": _iam_app_id(),
        "remoteIp": remote_ip,
    }
    if jsonp_callback:
        params["jsonpCallback"] = jsonp_callback
    try:
        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        result = _parse_iam_response(resp)
        data = result.get("data")
        if data is None:
            # 无 cookie 时 IAM 可能返回 {}
            return {}
        if isinstance(data, str):
            raise ValueError(data)
        if not isinstance(data, dict):
            raise ValueError("IAM 返回 data 格式异常")
        return data
    except ValueError:
        raise
    except Exception as e:
        raise RuntimeError(f"获取 IAM 票据失败: {e}") from e


def is_idp_token_valid(token_id: str, remote_ip: str) -> bool:
    """
    校验 IAM 票据是否有效（未过期、属于本系统 appId）。
    """
    url = f"{_iam_base_url()}/idp/restful/isIDPTokenValid"
    data = {
        "tokenId": token_id,
        "appId": _iam_app_id(),
        "remoteIp": remote_ip,
    }
    try:
        resp = requests.post(url, data=data, timeout=10)
        resp.raise_for_status()
        result = _parse_iam_response(resp)
        return result.get("data", {}).get("isValid", False)
    except Exception as e:
        raise RuntimeError(f"校验 IAM 票据失败: {e}") from e


def is_idp_token_valid_detail(token_id: str, remote_ip: str) -> dict[str, Any]:
    """
    返回原始校验结构，便于 03 接口透传。
    """
    url = f"{_iam_base_url()}/idp/restful/isIDPTokenValid"
    data = {
        "tokenId": token_id,
        "appId": _iam_app_id(),
        "remoteIp": remote_ip,
    }
    try:
        resp = requests.post(url, data=data, timeout=10)
        resp.raise_for_status()
        result = _parse_iam_response(resp)
        data_obj = result.get("data", {})
        if not isinstance(data_obj, dict):
            data_obj = {}
        return data_obj
    except Exception as e:
        raise RuntimeError(f"校验 IAM 票据失败: {e}") from e


def idp_authenticate(
    username: str,
    password: str,
    remote_ip: str,
    authn_method: str | None = None,
    checkcode: str | None = None,
    otp_code: str | None = None,
) -> dict[str, Any]:
    """
    03 认证接口：IDPAuthenticate。
    password 由调用方按 IAM 要求完成加密后传入（不同环境可能是 DES 或 SM4）。
    """
    url = f"{_iam_base_url()}/idp/restful/IDPAuthenticate"
    enc_password = prepare_idp_authenticate_password(password)
    data: dict[str, Any] = {
        "appId": _iam_app_id(),
        "userName": username,
        "password": enc_password,
        "remoteIp": remote_ip,
    }
    # 竹云 Restful 1.1 §3.2.5：用户名+密码时 authnMethod 为 UsernamePassword「或不传」；部分 IAM 实例校验较严，显式传更稳妥。
    if checkcode:
        data["checkcode"] = checkcode
        data["authnMethod"] = (authn_method or "UsernameSM").strip()
    else:
        data["authnMethod"] = (authn_method or "UsernamePassword").strip()
    if otp_code:
        data["j_otpcode"] = otp_code
    key = _iam_app_key()
    if key:
        data["app_key"] = key
    eff_mode = effective_idp_password_mode_label()
    if iam_restful_diag_enabled():
        _uv_application_log.info(
            "[IAM IDPAuthenticate →] url=%s userName=%s remoteIp=%s authnMethod=%s "
            "effective_password_mode=%s raw_IAM_IDP_PASSWORD_MODE=%s enc_password_len=%s enc_starts_with=%s app_key_sent=%s",
            url,
            username,
            remote_ip,
            data.get("authnMethod"),
            eff_mode,
            str(getattr(settings, "IAM_IDP_PASSWORD_MODE", "") or "").strip(),
            len(enc_password),
            (enc_password[:20] + "…") if len(enc_password) > 20 else enc_password,
            bool(key),
        )
    try:
        resp = requests.post(url, data=data, timeout=10)
        resp.raise_for_status()
        result = _parse_iam_response(resp)
        if iam_restful_diag_enabled():
            try:
                snap = json.dumps(result, ensure_ascii=False)
                if len(snap) > 4000:
                    snap = snap[:4000] + f"...(truncated,len={len(snap)})"
                _uv_application_log.info("[IAM IDPAuthenticate ←] http=%s body=%s", resp.status_code, snap)
            except Exception as log_exc:
                _uv_application_log.warning("[IAM IDPAuthenticate ←] log body failed: %s", log_exc)
        if "message" in result:
            msg = result["message"]
            if isinstance(msg, dict):
                raise ValueError(msg.get("content") or msg.get("name") or "认证失败")
            raise ValueError(str(msg))
        data_obj = result.get("data", {})
        
        if not isinstance(data_obj, dict):
            raise ValueError("IAM 返回 data 格式异常")
        return data_obj
    except ValueError:
        raise
    except requests.HTTPError as e:
        if iam_restful_diag_enabled() and e.response is not None:
            txt = (e.response.text or "")[:800]
            _uv_application_log.warning(
                "[IAM IDPAuthenticate HTTP error] status=%s body_prefix=%s",
                e.response.status_code,
                txt,
            )
        raise RuntimeError(f"IAM 认证失败: {e}") from e
    except Exception as e:
        raise RuntimeError(f"IAM 认证失败: {e}") from e


def get_idp_user_attributes(
    token_id: str,
    remote_ip: str,
    attribute_names: str | None = None,
) -> dict[str, Any]:
    """
    用 tokenId 向 IAM 拉取用户属性（姓名、工号、部门等）。
    """
    url = f"{_iam_base_url()}/idp/restful/getIDPUserAttributes"
    data = {
        "tokenId": token_id,
        "appId": _iam_app_id(),
        "remoteIp": remote_ip,
    }
    if attribute_names:
        data["attributeNames"] = attribute_names
    key = _iam_app_key()
    if key:
        data["app_key"] = key
    try:
        resp = requests.post(url, data=data, timeout=10)
        resp.raise_for_status()
        body = _parse_iam_response(resp)
        if body.get("message"):
            msg = body.get("message")
            if isinstance(msg, dict):
                raise ValueError(msg.get("content") or "获取用户属性失败")
            raise ValueError(str(msg))
        data_obj = body.get("data", {})
        if not isinstance(data_obj, dict):
            raise ValueError("IAM 返回 data 格式异常")
        return data_obj
    except ValueError:
        raise
    except Exception as e:
        raise RuntimeError(f"获取 IAM 用户属性失败: {e}") from e


def get_iam_user_info_for_frontend(token_id: str, remote_ip: str) -> dict[str, Any]:
    """
    先校验 token，再拉用户信息，过滤敏感字段后返回给前端。
    """
    if not is_idp_token_valid(token_id, remote_ip):
        raise ValueError("身份凭证无效或已过期")
    raw = get_idp_user_attributes(token_id, remote_ip)
    attrs = raw.get("attributes") or {}
    safe_attrs = {
        "loginName": attrs.get("loginName"),
        "displayName": attrs.get("displayName"),
        "mail": attrs.get("mail"),
        "mobile": attrs.get("mobile"),
        "uid": attrs.get("uid"),
        "spRoleList": attrs.get("spRoleList") or [],
        "orgNamePath": attrs.get("orgNamePath"),
        "employeeNumber": attrs.get("employeeNumber"),
    }
    return {
        "tokenId": raw.get("tokenId"),
        "attributes": safe_attrs,
    }


def send_sm_check_code(user_name: str, remote_ip: str) -> dict[str, Any]:
    """
    03 辅助接口：发送短信验证码。
    """
    url = f"{_iam_base_url()}/idp/restful/sendSMCheckCode"
    data: dict[str, Any] = {
        "appId": _iam_app_id(),
        "userName": user_name,
        "remoteIp": remote_ip,
    }
    key = _iam_app_key()
    if key:
        data["app_key"] = key
    try:
        resp = requests.post(url, data=data, timeout=10)
        resp.raise_for_status()
        result = _parse_iam_response(resp)
        if not isinstance(result, dict):
            raise ValueError("IAM 返回格式异常")
        return {
            "code": result.get("code"),
            "message": result.get("message"),
        }
    except Exception as e:
        raise RuntimeError(f"发送短信验证码失败: {e}") from e


def build_set_idp_cookie_url(
    token_id: str,
    remote_ip: str,
    jsonp_callback: str = "Token",
) -> str:
    """
    构建 setIDPCookie URL，供前端 302 跳转调用。
    """
    base_url = f"{_iam_base_url()}/idp/restful/setIDPCookie"
    params = {
        "appId": _iam_app_id(),
        "tokenId": token_id,
        "jsonpCallback": jsonp_callback,
        "remoteIp": remote_ip,
    }
    return f"{base_url}?{urlencode(params, quote_via=quote)}"


def build_glo_url(
    redirct_to_url: str | None,
    redirect_to_login: str | None = "true",
    entity_id: str | None = None,
) -> str:
    """
    构建 GLO URL，供前端 302 跳转调用。
    """
    base_url = f"{_iam_base_url()}/idp/profile/OAUTH2/Redirect/GLO"
    params: dict[str, Any] = {
        "entityId": entity_id or _iam_entity_id(),
        "redirectToLogin": redirect_to_login or "true",
    }
    if redirct_to_url:
        params["redirctToUrl"] = redirct_to_url
    return f"{base_url}?{urlencode(params, quote_via=quote)}"


def sync_zombie_account(accounts: list[str]) -> dict[str, Any]:
    """
    04 僵尸账号同步接口：
    调用 IAM ExtApiCustSyncZombieAccountService/syncZombieAccount。
    """
    url = (
        f"{_iam_base_url()}"
        "/bim-server/api/rest/customization/ExtApiCustSyncZombieAccountService/syncZombieAccount"
    )
    headers = {
        "token": _iam_zombie_token(),
    }
    payload = {"accounts": accounts}
    try:
        resp = requests.post(url, json=payload, headers=headers, timeout=20)
        resp.raise_for_status()
        result = _parse_iam_response(resp)
        if not isinstance(result, dict):
            raise RuntimeError("IAM 返回格式异常")
        return result
    except Exception as e:
        raise RuntimeError(f"同步僵尸账号失败: {e}") from e
