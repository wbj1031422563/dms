# -*- coding: utf-8 -*-
"""内容模块独立附件（非富文本插图）通用工具。"""

import mimetypes
from datetime import timedelta

from django.conf import settings

from application import dispatch
from dvadmin.utils.minio_storage import _get_minio_client, minio_build_url, minio_object_name_from_url

MIME_TYPE_MAX_LENGTH = 128


def normalize_mime_type(value: str) -> str:
    return (value or "").strip()[:MIME_TYPE_MAX_LENGTH]


def guess_mime_type(file_name: str, fallback: str = "") -> str:
    ct, _ = mimetypes.guess_type(file_name or "")
    raw = ct or fallback or "application/octet-stream"
    return normalize_mime_type(raw)


def build_attachment_display_url(file_url: str) -> str:
    if not file_url:
        return ""
    engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
    if engine == "minio":
        return minio_build_url(file_url)
    if file_url.startswith(("http://", "https://")):
        return file_url
    media = settings.MEDIA_URL.rstrip("/")
    rel = file_url if file_url.startswith("/") else f"/{file_url.lstrip('/')}"
    if rel.startswith(media):
        return rel
    return f"{media}/{file_url.lstrip('/')}"


def build_attachment_preview_url(
    *,
    attachment_id,
    file_url: str,
    stream_path: str,
    salt: str,
    expires_secs: int = 300,
) -> str:
    """MinIO 预签名；本地存储返回带 token 的 stream API。"""
    engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
    raw = (file_url or "").strip()
    if not raw:
        return ""

    if engine == "minio":
        bucket = settings.MINIO_BUCKET
        client = _get_minio_client()
        object_name = minio_object_name_from_url(raw)
        return client.presigned_get_object(
            bucket,
            object_name,
            expires=timedelta(seconds=expires_secs),
        )

    from itsdangerous import TimestampSigner

    signer = TimestampSigner(salt=salt)
    token = signer.sign(str(attachment_id))
    base = (getattr(settings, "API_BASE_PATH", "") or "").rstrip("/")
    path = stream_path if stream_path.startswith("/") else f"/{stream_path}"
    return f"{base}{path}?token={token}" if base else f"{path}?token={token}"


