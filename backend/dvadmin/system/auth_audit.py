"""统一认证审计与错误码：记录可排障元数据，禁止保存票据和密钥。"""

import logging

from dvadmin.utils.request_util import get_request_ip

from .models import AuthAuditLog

logger = logging.getLogger(__name__)

AUTH_ERROR_CODES = {
    "missing_target": "AUTH_INTERNAL_TARGET_REQUIRED",
    "target_not_registered": "AUTH_INTERNAL_TARGET_NOT_REGISTERED",
    "target_not_ready": "AUTH_INTERNAL_TARGET_NOT_READY",
    "target_secret_missing": "AUTH_INTERNAL_TARGET_SECRET_MISSING",
    "standalone_entry_disabled": "AUTH_INTERNAL_STANDALONE_DISABLED",
    "standalone_state_invalid": "AUTH_INTERNAL_STATE_INVALID",
    "ticket_missing": "AUTH_TICKET_REQUIRED",
    "ticket_invalid": "AUTH_TICKET_INVALID",
    "signature_invalid": "AUTH_SIGNATURE_INVALID",
    "target_mismatch": "AUTH_TARGET_MISMATCH",
    "timestamp_invalid": "AUTH_TIMESTAMP_INVALID",
    "identity_missing": "AUTH_IDENTITY_MISSING",
    "upstream_unavailable": "AUTH_UPSTREAM_UNAVAILABLE",
    "upstream_rejected": "AUTH_UPSTREAM_REJECTED",
    "user_not_found": "AUTH_USER_NOT_FOUND",
    "credentials_missing": "AUTH_CREDENTIALS_REQUIRED",
    "iam_rejected": "AUTH_IAM_REJECTED",
    "user_sync_failed": "AUTH_USER_SYNC_FAILED",
    "launch_context_invalid": "AUTH_LAUNCH_CONTEXT_INVALID",
}

# 只允许这些字段进入 detail，避免以后调用方把 ticket/token/sig 误写进数据库。
SAFE_DETAIL_KEYS = {
    "created",
    "remote_status",
    "reason",
    "upstream_code",
    "login_type",
    "source",
    "scene",
    "return_url",
    "correlation_id",
    "session_mode",
}


def record_auth_audit(
    request,
    *,
    provider,
    action,
    result,
    error_code="",
    username="",
    source_system="",
    target_system="",
    subject_user=None,
    detail=None,
):
    """写入认证审计；审计失败不反向影响登录主链路。"""
    safe_detail = {
        str(key): value
        for key, value in (detail or {}).items()
        if key in SAFE_DETAIL_KEYS
    }
    try:
        user = getattr(request, "user", None) if request is not None else None
        creator = user if getattr(user, "is_authenticated", False) else None
        ip = get_request_ip(request=request) if request is not None else ""
        AuthAuditLog.objects.create(
            provider=provider,
            action=action,
            result=result,
            error_code=error_code or "",
            username=str(username or "")[:150],
            source_system=str(source_system or "")[:128],
            target_system=str(target_system or "")[:128],
            ip=str(ip or "")[:64],
            creator=creator,
            subject_user=subject_user,
            detail=safe_detail,
        )
    except Exception as exc:  # pragma: no cover - 审计不能阻断认证主流程
        logger.warning("统一认证审计写入失败: %s", exc)
