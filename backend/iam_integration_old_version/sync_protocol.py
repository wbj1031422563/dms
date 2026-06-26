import base64
import hashlib
import json
import logging
from typing import Any
from urllib.parse import parse_qs

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.http.request import QueryDict

logger = logging.getLogger("uvicorn.error")


class IAMProtocolError(Exception):
    """IAM 协议处理错误。"""


def _get_setting(name: str, default: Any) -> Any:
    return getattr(settings, name, default)


def _get_bool_setting(name: str, default: bool = False) -> bool:
    raw = _get_setting(name, default)
    return str(raw).strip().lower() in {"1", "true", "yes", "on"}


def _normalize_value(value: Any) -> Any:
    if isinstance(value, list):
        if len(value) == 1:
            return _normalize_value(value[0])
        return [_normalize_value(v) for v in value]
    return value


def _normalize_mapping(data: Any) -> dict[str, Any]:
    if not data:
        return {}
    if isinstance(data, QueryDict):
        result: dict[str, Any] = {}
        for key in data.keys():
            values = data.getlist(key)
            result[key] = _normalize_value(values)
        return result
    if isinstance(data, dict):
        return {k: _normalize_value(v) for k, v in data.items()}
    return {}


def parse_iam_payload(request: HttpRequest) -> dict[str, Any]:
    """
    兼容 JSON/form/text 的入参读取。
    02 目录文档提到 text 传输，因此这里对 text/plain 也做兼容解析。
    """
    parsed = _normalize_mapping(getattr(request, "data", None))
    if parsed:
        result = _decrypt_payload_if_needed(parsed)
        _log_payload_debug(request, parsed, result)
        return result
    body = (request.body or b"").decode("utf-8", errors="ignore").strip()
    if not body:
        return {}
    # 兼容 IAM Java 侧常见写法：text/plain 直接传 SM4 base64 密文（无 data= 前缀）
    # 若开启 SM4 且 body 看起来像 base64，则按默认密文字段包装后走统一解密流程。
    if _get_bool_setting("IAM_SYNC_SM4_ENABLE", False) and _looks_like_base64(body):
        try:
            field = _default_sm4_request_field()
            wrapped = {field: body}
            result = _decrypt_payload_if_needed(wrapped)
            _log_payload_debug(request, wrapped, result)
            return result
        except IAMProtocolError as exc:
            logger.warning("[IAM sync request parsed] bare-cipher decrypt failed: %s", exc)
            # 若并非合法密文，继续走后续 JSON/qs 分支兜底
            pass
    if body.startswith("{") and body.endswith("}"):
        try:
            data = json.loads(body)
            if isinstance(data, dict):
                parsed_json = _normalize_mapping(data)
                result = _decrypt_payload_if_needed(parsed_json)
                _log_payload_debug(request, parsed_json, result)
                return result
        except json.JSONDecodeError:
            pass
    # 仅当形如 k=v（且键名为常规字段）时才按查询串解析，避免 base64 尾部 '=' 被误判
    if "=" in body and _looks_like_query_string(body):
        qs = parse_qs(body, keep_blank_values=True)
        parsed_qs = {k: _normalize_value(v) for k, v in qs.items()}
        result = _decrypt_payload_if_needed(parsed_qs)
        _log_payload_debug(request, parsed_qs, result)
        return result
    return {}


def _mask_sensitive(payload: dict[str, Any]) -> dict[str, Any]:
    masked = {}
    sensitive_keys = {"bimRemotePwd", "signature", "password", "pwd"}
    for key, value in payload.items():
        if key in sensitive_keys:
            text = str(value or "")
            if not text:
                masked[key] = ""
            elif len(text) <= 6:
                masked[key] = "***"
            else:
                masked[key] = f"{text[:3]}***{text[-3:]}"
        else:
            masked[key] = value
    return masked


def format_iam_request_body_for_log(raw: str, content_type: str = "", max_chars: int = 8000) -> str:
    """
    联调日志：JSON / 类查询串 解析后脱敏；无法解析的（如裸 SM4 密文）则截断原文。
    content_type 预留，便于后续按类型细分。
    """
    _ = content_type
    if not raw:
        return ""
    s = raw.strip()
    if s.startswith("{") and s.endswith("}"):
        try:
            data = json.loads(s)
            if isinstance(data, dict):
                masked = json.dumps(_mask_sensitive(_normalize_mapping(data)), ensure_ascii=False)
                if len(masked) > max_chars:
                    return masked[:max_chars] + f"...(truncated,chars={len(masked)})"
                return masked
        except json.JSONDecodeError:
            pass
    if "=" in s and _looks_like_query_string(s):
        try:
            qs = parse_qs(s, keep_blank_values=True)
            parsed_qs = {k: _normalize_value(v) for k, v in qs.items()}
            masked = json.dumps(_mask_sensitive(parsed_qs), ensure_ascii=False)
            if len(masked) > max_chars:
                return masked[:max_chars] + f"...(truncated,chars={len(masked)})"
            return masked
        except Exception:
            pass
    if len(s) > max_chars:
        return s[:max_chars] + f"...(truncated,chars={len(s)})"
    return s


def _iam_wire_request_log_enabled() -> bool:
    return _get_bool_setting("IAM_SYNC_LOG_REQUESTS", False)


def _wired_iam_debug_enabled() -> bool:
    """联调：记录解析后 outer/merged 或 IAM 错误体日志。"""
    return _iam_wire_request_log_enabled() or _get_bool_setting("IAM_SYNC_LOG_RESPONSES", False)


def _looks_like_base64(text: str) -> bool:
    s = str(text or "").strip()
    if len(s) < 24 or any(ch.isspace() for ch in s):
        return False
    b64_chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/="
    return all(ch in b64_chars for ch in s)


def _default_sm4_request_field() -> str:
    raw = str(_get_setting("IAM_SYNC_SM4_REQUEST_FIELDS", "data,encryptData,ciphertext,content"))
    for field in [f.strip() for f in raw.split(",") if f.strip()]:
        return field
    return "data"


def _looks_like_query_string(text: str) -> bool:
    s = str(text or "").strip()
    if "&" in s:
        return True
    key, sep, _ = s.partition("=")
    if not sep:
        return False
    if not key:
        return False
    # 仅允许常见参数键名字符，降低把裸 base64 误识别为 k=v 的概率
    return all(ch.isalnum() or ch in {"_", "-", "."} for ch in key)


def _log_payload_debug(request: HttpRequest, outer_payload: dict[str, Any], merged_payload: dict[str, Any]) -> None:
    if not _wired_iam_debug_enabled():
        return
    try:
        raw_body = (request.body or b"").decode("utf-8", errors="ignore").strip()
        if not raw_body:
            raw_body = "<empty:body可能已被消费,见outer/merged>"
        else:
            raw_body = format_iam_request_body_for_log(raw_body, request.META.get("CONTENT_TYPE", ""), max_chars=2000)
        logger.info(
            "[IAM sync request parsed] path=%s content_type=%s raw_body=%s outer=%s merged=%s",
            request.path,
            request.META.get("content_type", "") or request.META.get("CONTENT_TYPE", ""),
            raw_body,
            json.dumps(_mask_sensitive(outer_payload), ensure_ascii=False),
            json.dumps(_mask_sensitive(merged_payload), ensure_ascii=False),
        )
    except Exception as exc:
        logger.warning("[IAM sync request parsed] log failed: %s", exc)


def _pkcs7_unpad(data: bytes) -> bytes:
    if not data:
        raise IAMProtocolError("SM4 解密失败：空数据")
    pad_len = data[-1]
    if pad_len <= 0 or pad_len > 16:
        raise IAMProtocolError("SM4 解密失败：填充不合法")
    if data[-pad_len:] != bytes([pad_len]) * pad_len:
        raise IAMProtocolError("SM4 解密失败：填充校验失败")
    return data[:-pad_len]


def _pkcs7_pad(data: bytes) -> bytes:
    pad_len = 16 - (len(data) % 16)
    return data + bytes([pad_len]) * pad_len


def _get_padding_mode() -> str:
    return str(_get_setting("IAM_SYNC_PADDING_MODE", "pkcs7")).strip().lower() or "pkcs7"


def _get_request_padding_mode() -> str:
    return str(_get_setting("IAM_SYNC_REQUEST_PADDING_MODE", _get_padding_mode())).strip().lower() or "pkcs7"


def _get_response_padding_mode() -> str:
    return str(_get_setting("IAM_SYNC_RESPONSE_PADDING_MODE", _get_padding_mode())).strip().lower() or "pkcs7"


def _apply_padding(data: bytes, mode: str) -> bytes:
    if mode == "nopadding":
        rem = len(data) % 16
        if rem == 0:
            return data
        # NoPadding 场景下，用 \x00 补齐到 16 字节块边界，便于对接常见 Java 实现。
        return data + (b"\x00" * (16 - rem))
    return _pkcs7_pad(data)


def _remove_padding(data: bytes, mode: str) -> bytes:
    if mode == "nopadding":
        return data.rstrip(b"\x00")
    return _pkcs7_unpad(data)


def _sm4_crypt(data: bytes, encrypt: bool) -> bytes:
    key = str(_get_setting("IAM_SYNC_SM4_KEY", "JLB6L6MJVIT5Z7IL") or "").encode("utf-8")
    if len(key) != 16:
        raise IAMProtocolError("IAM_SYNC_SM4_KEY 必须是 16 位")
    try:
        from gmssl.sm4 import CryptSM4, SM4_DECRYPT, SM4_ENCRYPT
    except Exception as exc:
        raise IAMProtocolError("未安装 gmssl，无法进行 SM4 加解密") from exc
    crypt = CryptSM4()
    crypt.set_key(key, SM4_ENCRYPT if encrypt else SM4_DECRYPT)
    return crypt.crypt_ecb(data)


def sm4_decrypt_text(cipher_text: str) -> str:
    if not cipher_text:
        raise IAMProtocolError("SM4 解密失败：密文为空")
    try:
        encrypted_bytes = base64.b64decode(cipher_text)
    except Exception as exc:
        raise IAMProtocolError("SM4 解密失败：密文 base64 非法") from exc
    decrypted = _sm4_crypt(encrypted_bytes, encrypt=False)
    unpadded = _remove_padding(decrypted, _get_request_padding_mode())
    return unpadded.decode("utf-8")


def sm4_encrypt_text(plain_text: str) -> str:
    data = _apply_padding(plain_text.encode("utf-8"), _get_response_padding_mode())
    encrypted = _sm4_crypt(data, encrypt=True)
    return base64.b64encode(encrypted).decode("utf-8")


def _decrypt_payload_if_needed(payload: dict[str, Any]) -> dict[str, Any]:
    sm4_enable = _get_bool_setting("IAM_SYNC_SM4_ENABLE", False)
    if not sm4_enable:
        return payload
    enc_fields_raw = str(_get_setting("IAM_SYNC_SM4_REQUEST_FIELDS", "data,encryptData,ciphertext,content"))
    enc_fields = [field.strip() for field in enc_fields_raw.split(",") if field.strip()]
    encrypted_field = None
    encrypted_value = None
    for field in enc_fields:
        value = payload.get(field)
        if isinstance(value, str) and value.strip():
            encrypted_field = field
            encrypted_value = value.strip()
            break
    if not encrypted_field:
        strict_mode = _get_bool_setting("IAM_SYNC_SM4_STRICT", False)
        if strict_mode:
            raise IAMProtocolError("请求中未找到 SM4 密文字段")
        return payload
    plain_text = sm4_decrypt_text(str(encrypted_value))
    try:
        inner = json.loads(plain_text)
    except json.JSONDecodeError as exc:
        raise IAMProtocolError("SM4 解密后不是合法 JSON") from exc
    if not isinstance(inner, dict):
        raise IAMProtocolError("SM4 解密后 JSON 结构必须是对象")
    # 外层字段（如 signature/bimRequestId）作为兜底合并
    merged = dict(inner)
    for key, value in payload.items():
        if key == encrypted_field:
            continue
        if key not in merged:
            merged[key] = value
    return _normalize_mapping(merged)


def get_payload_value(payload: dict[str, Any], keys: list[str], default: Any = None) -> Any:
    for key in keys:
        if key in payload:
            value = payload.get(key)
            if value is not None:
                return value
    return default


def resolve_iam_enable_field(payload: dict[str, Any], enable_keys: list[str]) -> Any:
    """
    IAM 与 RDP 对齐「是否启用」：
    - 优先使用 enable 语义字段（true=启用，false=禁用），见 _rdp_enabled_from_iam_account_org_enable。
    - 若未传，可使用 IAM 字段 isDisabled（true=禁用，false=启用），转换为 enable 语义再交给上层。
    """
    for key in enable_keys:
        if key not in payload:
            continue
        value = payload.get(key)
        if value is not None:
            return value
    if "isDisabled" in payload and payload.get("isDisabled") is not None:
        disabled = bool(as_bool(payload.get("isDisabled"), False))
        return not disabled
    return None


def as_bool(value: Any, default: bool | None = None) -> bool | None:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "y", "on", "enable", "enabled", "启用"}:
        return True
    if text in {"0", "false", "no", "n", "off", "disable", "disabled", "禁用"}:
        return False
    return default


def as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    text = str(value).strip()
    if not text:
        return []
    if text.startswith("[") and text.endswith("]"):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(v).strip() for v in parsed if str(v).strip()]
        except json.JSONDecodeError:
            pass
    return [part.strip() for part in text.split(",") if part.strip()]


def normalize_gender_in(value: Any) -> int:
    if value is None:
        return 0
    text = str(value).strip()
    if text in {"1", "男", "male", "Male", "MALE"}:
        return 1
    if text in {"2", "女", "female", "Female", "FEMALE"}:
        return 2
    return 0


def normalize_gender_out(value: Any) -> str:
    if value == 1:
        return "男"
    if value == 2:
        return "女"
    return "未知"


def validate_remote_user(payload: dict[str, Any]) -> None:
    configured_user = _get_setting("IAM_SYNC_REMOTE_USER", "")
    configured_pwd = _get_setting("IAM_SYNC_REMOTE_PWD", "")
    request_user = str(payload.get("bimRemoteUser") or "").strip()
    request_pwd = str(payload.get("bimRemotePwd") or "").strip()
    if not request_user or not request_pwd:
        raise IAMProtocolError("缺少 bimRemoteUser 或 bimRemotePwd")
    if configured_user and request_user != configured_user:
        raise IAMProtocolError("bimRemoteUser 校验失败")
    if configured_pwd and request_pwd != configured_pwd:
        raise IAMProtocolError("bimRemotePwd 校验失败")


def _serialize_for_sign(value: Any) -> str:
    # 与 Java/JSON 常见约定一致；不要用 str(False)=="False"，否则与 IAM 侧签名字符串不一致
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    if value is None:
        return ""
    return str(value)


def _sm3_hex(text: str) -> str:
    try:
        from gmssl import func, sm3
    except Exception as exc:
        raise IAMProtocolError("签名算法设置为 sm3，但未安装 gmssl 依赖") from exc
    return sm3.sm3_hash(func.bytes_to_list(text.encode("utf-8")))


def _build_sign_string(payload: dict[str, Any]) -> str:
    pairs = []
    for key in sorted(payload.keys()):
        if key == "signature":
            continue
        value = payload.get(key)
        if value is None:
            continue
        pairs.append(f"{key}={_serialize_for_sign(value)}")
    return "&".join(pairs)


def validate_signature(payload: dict[str, Any]) -> None:
    verify_enabled = _get_bool_setting("IAM_SYNC_SIGNATURE_VERIFY", False)
    if not verify_enabled:
        return
    received = str(payload.get("signature") or "").strip()
    if not received:
        raise IAMProtocolError("缺少 signature")
    sign_method = str(_get_setting("IAM_SYNC_SIGNATURE_METHOD", "sha256")).strip().lower()
    sign_secret = str(_get_setting("IAM_SYNC_SIGNATURE_SECRET", "")).strip()
    sign_text = _build_sign_string(payload)
    if sign_secret:
        sign_text = f"{sign_text}&secret={sign_secret}" if sign_text else f"secret={sign_secret}"
    if sign_method == "md5":
        expected = hashlib.md5(sign_text.encode("utf-8")).hexdigest()
    elif sign_method == "sm3":
        expected = _sm3_hex(sign_text)
    else:
        expected = hashlib.sha256(sign_text.encode("utf-8")).hexdigest()
    if received.lower() != expected.lower():
        raise IAMProtocolError("signature 校验失败")


def validate_common_security(payload: dict[str, Any]) -> None:
    validate_remote_user(payload)
    validate_signature(payload)


def build_error_response(bim_request_id: Any, message: str, result_code: str = "500") -> dict[str, Any]:
    return {
        "bimRequestId": str(bim_request_id or ""),
        "resultCode": str(result_code),
        "message": message,
    }


def iam_protocol_error_http_response(
    message: str,
    bim_request_id: Any = "",
    result_code: str = "500",
) -> JsonResponse:
    """
    IAM 协议错误响应，形态与视图里 _iam_json 一致（含 SM4 外层包装）。
    供全局 CustomExceptionHandler 使用，避免 IAMProtocolError 落到通用分支后走 Browsable API 模板 500。
    """
    inner = build_error_response(bim_request_id, message, result_code)
    outer = wrap_sync_response_payload(inner)
    if _wired_iam_debug_enabled():
        try:
            otxt = json.dumps(outer, ensure_ascii=False)
            if len(otxt) > 6000:
                otxt = otxt[:6000] + "...(truncated)"
            logger.info(
                "[IAM sync wire response] inner_plain=%s | outer=%s",
                json.dumps(inner, ensure_ascii=False),
                otxt,
            )
        except Exception:
            pass
    return build_sync_http_response_from_outer(outer)


def wrap_sync_response_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """
    02 接口响应包装：
    - IAM_SYNC_SM4_ENABLE=False 时，直接返回明文 JSON。
    - IAM_SYNC_SM4_ENABLE=True 时，返回密文 JSON（默认字段 data）。
    """
    sm4_enable = _get_bool_setting("IAM_SYNC_SM4_ENABLE", False)
    if not sm4_enable:
        return payload
    response_field = str(_get_setting("IAM_SYNC_SM4_RESPONSE_FIELD", "data") or "data").strip() or "data"
    plain_text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    cipher_text = sm4_encrypt_text(plain_text)
    return {response_field: cipher_text}


def build_sync_http_response_from_outer(outer_payload: dict[str, Any]) -> HttpResponse:
    """
    按配置输出 IAM 同步响应：
    - 默认: application/json, body={"data":"..."} 或明文 JSON
    - IAM_SYNC_RESPONSE_AS_PLAIN_CIPHERTEXT=True 且存在密文字段时:
      text/plain, body=<ciphertext>
    """
    as_plain = _get_bool_setting("IAM_SYNC_RESPONSE_AS_PLAIN_CIPHERTEXT", False)
    if not as_plain:
        return JsonResponse(outer_payload, json_dumps_params={"ensure_ascii": False})
    field = str(_get_setting("IAM_SYNC_SM4_RESPONSE_FIELD", "data") or "data").strip() or "data"
    value = outer_payload.get(field)
    if isinstance(value, str) and value:
        return HttpResponse(value, content_type="text/plain; charset=utf-8")
    return JsonResponse(outer_payload, json_dumps_params={"ensure_ascii": False})
