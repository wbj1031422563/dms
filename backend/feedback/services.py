# -*- coding: utf-8 -*-
import logging

from django.conf import settings
from django.core.files.storage import default_storage

from application import dispatch
from dvadmin.utils.minio_storage import minio_delete

logger = logging.getLogger(__name__)


def collect_feedback_attachment_urls(attachments) -> list[str]:
    """从反馈 attachments JSON 中提取存储地址（去重）。"""
    if not attachments:
        return []
    urls: list[str] = []
    for att in attachments:
        if not isinstance(att, dict):
            continue
        url = (att.get("url") or "").strip()
        if url:
            urls.append(url)
    return list(dict.fromkeys(urls))


def _local_storage_path_from_url(file_url: str) -> str:
    """从 /media/feedback/xxx 解析 default_storage 相对路径。"""
    s = (file_url or "").strip()
    if not s:
        return ""
    media_url = (settings.MEDIA_URL or "/media/").rstrip("/")
    if s.startswith(media_url + "/"):
        return s[len(media_url) + 1 :]
    if s.startswith("/media/"):
        return s[len("/media/") :]
    if s.startswith("media/"):
        return s
    return ""


def delete_feedback_storage_objects(urls: list[str]) -> None:
    """在 DB 事务提交后调用，删除反馈截图（MinIO / OSS / COS / 本地 media）。"""
    if not urls:
        return
    engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
    for url in urls:
        try:
            if engine == "minio":
                minio_delete(url, ignore_errors=True)
            elif engine == "oss":
                from dvadmin.utils.aliyunoss import ali_oss_delete

                ali_oss_delete(url)
            elif engine == "cos":
                from dvadmin.utils.tencentcos import tencent_cos_delete

                tencent_cos_delete(url)
            else:
                path = _local_storage_path_from_url(url)
                if path and default_storage.exists(path):
                    default_storage.delete(path)
        except Exception:
            logger.exception("清理反馈附件失败 engine=%s url=%s", engine, url)
