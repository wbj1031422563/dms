"""
IAM 同步接口专用 DRF 解析器。

连接器常用 Content-Type: text/plain（或带 charset），默认的 JSONParser / MultiPartParser 不接受该类型，
会在进入视图前返回「不支持的媒体类型」。解析结果与 sync_protocol.parse_iam_payload 中 body 分支一致。
"""
import json
from urllib.parse import parse_qs

from rest_framework.parsers import BaseParser

from .sync_protocol import (
    _default_sm4_request_field,
    _get_bool_setting,
    _looks_like_base64,
    _looks_like_query_string,
    _normalize_value,
)


class TextPlainIAMParser(BaseParser):
    media_type = "text/plain"

    def parse(self, stream, media_type=None, parser_context=None):
        body = stream.read().decode("utf-8", errors="ignore").strip()
        if not body:
            return {}
        if body.startswith("{") and body.endswith("}"):
            try:
                data = json.loads(body)
                if isinstance(data, dict):
                    return {k: _normalize_value(v) for k, v in data.items()}
            except json.JSONDecodeError:
                pass
        # 裸 Base64 密文里含 '=' 填充，勿走 parse_qs（会把 + 当空格，损坏密文）
        if _get_bool_setting("IAM_SYNC_SM4_ENABLE", False) and _looks_like_base64(body):
            field = _default_sm4_request_field()
            return {field: body}
        if "=" in body and _looks_like_query_string(body):
            qs = parse_qs(body, keep_blank_values=True)
            return {k: _normalize_value(v) for k, v in qs.items()}
        return {}
