# -*- coding: utf-8 -*-
import logging

from django.utils import timezone

from application import dispatch
from dvadmin.utils.content_attachment import (
    build_attachment_preview_url,
    normalize_mime_type,
)
from dvadmin.utils.minio_storage import minio_delete
from inform_bulletin.models import BulletinAttachment, BulletinItem

logger = logging.getLogger(__name__)

BULLETIN_ATTACHMENT_PREVIEW_SALT = "bulletin-attachment-preview"
BULLETIN_ATTACHMENT_STREAM_PATH = (
    "/api/bulletin/public/attachments/stream/{attachment_id}/"
)


def purge_bulletin_attachments(
    bulletin_ids: list,
    modifier: str,
    dept_belong_id: str,
) -> list[str]:
    """
    软删指定宣传栏下的附件行；若当前文件引擎为 minio，返回待删除的 file_url / 封面地址列表，
    供调用方在数据库事务提交后再 minio_delete（避免事务回滚后对象已删）。
    封面字段可能存完整 URL 或对象键，均原样交给 minio_delete 解析。
    """
    if not bulletin_ids:
        return []
    engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
    urls: list[str] = []
    if engine == "minio":
        att_qs = BulletinAttachment.objects.filter(
            bulletin_id__in=bulletin_ids, is_deleted=False
        )
        urls.extend(u for u in att_qs.values_list("file_url", flat=True) if u)
        for c in BulletinItem.all_objects.filter(id__in=bulletin_ids).values_list(
            "cover", flat=True
        ):
            s = (c or "").strip()
            if s:
                urls.append(s)
        urls = list(dict.fromkeys(urls))
    BulletinAttachment.objects.filter(
        bulletin_id__in=bulletin_ids, is_deleted=False
    ).update(
        is_deleted=True,
        modifier=modifier,
        dept_belong_id=dept_belong_id,
    )
    return urls


def delete_bulletin_minio_objects(urls: list[str]) -> None:
    """在 DB 事务提交后调用，删除 MinIO 上的宣传栏附件对象。"""
    for url in urls:
        try:
            minio_delete(url, ignore_errors=True)
        except Exception:
            logger.exception("清理宣传栏附件 MinIO 失败 url=%s", url)


def download_bulletin_attachments_qs(bulletin):
    return bulletin.attachments.filter(is_deleted=False, kind="download")


def bulletin_published_visible(bulletin: BulletinItem) -> bool:
    if bulletin.is_deleted or bulletin.status != "published":
        return False
    now = timezone.now()
    if bulletin.expire_at and bulletin.expire_at <= now:
        return False
    return True


def build_bulletin_attachment_preview_url(
    attachment: BulletinAttachment, expires_secs: int = 300
) -> str:
    return build_attachment_preview_url(
        attachment_id=attachment.id,
        file_url=attachment.file_url,
        stream_path=BULLETIN_ATTACHMENT_STREAM_PATH.format(attachment_id=attachment.id),
        salt=BULLETIN_ATTACHMENT_PREVIEW_SALT,
        expires_secs=expires_secs,
    )


def user_can_access_bulletin_attachment(user, attachment: BulletinAttachment) -> bool:
    bulletin = attachment.bulletin
    if not bulletin or bulletin.is_deleted:
        return False
    if bulletin.creator_id == user.id or getattr(user, "is_superuser", False):
        return True
    return bulletin_published_visible(bulletin)


def sync_bulletin_download_attachments(bulletin, attachments_data, user):
    if attachments_data is None:
        return
    modifier = str(user.id)
    dept = str(getattr(user, "dept_id", "") or "")
    existing_ids = set(
        download_bulletin_attachments_qs(bulletin).values_list("id", flat=True)
    )
    keep_ids = set()
    for idx, item in enumerate(attachments_data or []):
        att_id = item.get("id")
        file_url = (item.get("file_url") or "").strip()
        if not file_url:
            continue
        file_name = (item.get("file_name") or "file").strip()[:255]
        sort_val = item.get("sort", idx)
        mime_type = normalize_mime_type(item.get("mime_type") or "")
        if att_id and att_id in existing_ids:
            BulletinAttachment.objects.filter(id=att_id, bulletin=bulletin).update(
                file_name=file_name,
                file_url=file_url,
                sort=sort_val,
                mime_type=mime_type,
                modifier=modifier,
                dept_belong_id=dept,
            )
            keep_ids.add(att_id)
        else:
            att = BulletinAttachment.objects.create(
                bulletin=bulletin,
                kind="download",
                file_name=file_name,
                file_url=file_url,
                file_size=item.get("file_size"),
                mime_type=mime_type,
                sort=sort_val,
                creator=user,
                modifier=modifier,
                dept_belong_id=dept,
            )
            keep_ids.add(att.id)
    remove_ids = existing_ids - keep_ids
    if not remove_ids:
        return
    urls = list(
        BulletinAttachment.objects.filter(id__in=remove_ids, bulletin=bulletin).values_list(
            "file_url", flat=True
        )
    )
    BulletinAttachment.objects.filter(id__in=remove_ids, bulletin=bulletin).update(
        is_deleted=True, modifier=modifier, dept_belong_id=dept
    )
    delete_bulletin_minio_objects([u for u in urls if u])
