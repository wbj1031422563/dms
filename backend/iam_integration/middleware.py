"""
IAM 联调：记录 /api/iam/ 的请求体（尽早读取 request.body 以免 DRF 消耗流后拿不到原文）
与发往客户端前的响应体（与连接器看到的 HTTP 正文一致）。

- IAM_SYNC_LOG_REQUESTS：请求（默认未配置时与 IAM_SYNC_LOG_RESPONSES 相同）
- IAM_SYNC_LOG_RESPONSES：响应

使用 uvicorn.error，与 access 日志落在同一套 handlers 上，便于 tail server.log。
"""
import logging

from django.conf import settings
from django.utils.deprecation import MiddlewareMixin

from .sync_protocol import format_iam_request_body_for_log

_uv_err = logging.getLogger("uvicorn.error")


class IAMSyncWireLogMiddleware(MiddlewareMixin):
    def process_request(self, request):
        if not getattr(settings, "IAM_SYNC_LOG_REQUESTS", False):
            return None
        path = request.path or ""
        if not path.startswith("/api/iam/"):
            return None
        if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
            return None
        try:
            raw_bytes = request.body
            raw = raw_bytes.decode("utf-8", errors="replace") if raw_bytes else ""
            ct = request.META.get("CONTENT_TYPE", "") or request.META.get("content_type", "")
            safe = format_iam_request_body_for_log(raw, ct)
            cl = request.META.get("CONTENT_LENGTH", "")
            _uv_err.info(
                "[IAM sync HTTP request] %s %s content_type=%s content_length=%s client=%s safe_body=%s",
                request.method,
                path,
                ct,
                cl,
                request.META.get("REMOTE_ADDR", ""),
                safe,
            )
        except Exception as exc:
            _uv_err.warning("[IAM sync HTTP request] log failed: %s", exc)
        return None

    def process_response(self, request, response):
        if not getattr(settings, "IAM_SYNC_LOG_RESPONSES", False):
            return response
        path = request.path or ""
        if not path.startswith("/api/iam/"):
            return response
        try:
            if getattr(response, "streaming", False):
                _uv_err.info(
                    "[IAM sync HTTP response] %s %s status=%s body=<streaming, skipped>",
                    request.method,
                    path,
                    getattr(response, "status_code", "?"),
                )
                return response
            raw = getattr(response, "content", None)
            if raw is None:
                return response
            body = raw.decode("utf-8", errors="replace")
            limit = 8000
            if len(body) > limit:
                body = body[:limit] + f"...(truncated,chars={len(body)})"
            _uv_err.info(
                "[IAM sync HTTP response] %s %s status=%s body=%s",
                request.method,
                path,
                getattr(response, "status_code", "?"),
                body,
            )
        except Exception as exc:
            _uv_err.warning("[IAM sync HTTP response] log failed: %s", exc)
        return response
