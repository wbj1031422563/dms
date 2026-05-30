# -*- coding: utf-8 -*-
import logging

from django.utils import timezone

from application import dispatch
from dvadmin.utils.content_attachment import (
    build_attachment_preview_url,
    normalize_mime_type,
)
from dvadmin.utils.minio_storage import minio_delete
from party_committee.models import PartyCommitteeAttachment, PartyCommitteeItem

logger = logging.getLogger(__name__)

PARTY_ATTACHMENT_PREVIEW_SALT = "party-committee-attachment-preview"
PARTY_ATTACHMENT_STREAM_PATH = (
    "/api/party_committee/public/attachments/stream/{attachment_id}/"
)


def purge_party_committee_attachments(
    item_ids: list,
    modifier: str,
    dept_belong_id: str,
) -> list[str]:
    """软删附件行；MinIO 引擎下返回待删除对象键列表。"""
    if not item_ids:
        return []
    engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
    urls: list[str] = []
    if engine == "minio":
        att_qs = PartyCommitteeAttachment.objects.filter(
            item_id__in=item_ids, is_deleted=False
        )
        urls.extend(u for u in att_qs.values_list("file_url", flat=True) if u)
        for c in PartyCommitteeItem.all_objects.filter(id__in=item_ids).values_list(
            "cover", flat=True
        ):
            s = (c or "").strip()
            if s:
                urls.append(s)
        urls = list(dict.fromkeys(urls))
    PartyCommitteeAttachment.objects.filter(
        item_id__in=item_ids, is_deleted=False
    ).update(
        is_deleted=True,
        modifier=modifier,
        dept_belong_id=dept_belong_id,
    )
    return urls


def delete_party_committee_minio_objects(urls: list[str]) -> None:
    for url in urls:
        try:
            minio_delete(url, ignore_errors=True)
        except Exception:
            logger.exception("清理党委宣传附件 MinIO 失败 url=%s", url)


def download_party_attachments_qs(item):
    return item.attachments.filter(is_deleted=False, kind="download")


def party_item_published_visible(item: PartyCommitteeItem) -> bool:
    if item.is_deleted or item.status != "published":
        return False
    now = timezone.now()
    if item.expire_at and item.expire_at <= now:
        return False
    return True


def build_party_attachment_preview_url(
    attachment: PartyCommitteeAttachment, expires_secs: int = 300
) -> str:
    return build_attachment_preview_url(
        attachment_id=attachment.id,
        file_url=attachment.file_url,
        stream_path=PARTY_ATTACHMENT_STREAM_PATH.format(attachment_id=attachment.id),
        salt=PARTY_ATTACHMENT_PREVIEW_SALT,
        expires_secs=expires_secs,
    )


def user_can_access_party_attachment(user, attachment: PartyCommitteeAttachment) -> bool:
    item = attachment.item
    if not item or item.is_deleted:
        return False
    if item.creator_id == user.id or getattr(user, "is_superuser", False):
        return True
    return party_item_published_visible(item)


def sync_party_download_attachments(item, attachments_data, user):
    if attachments_data is None:
        return
    modifier = str(user.id)
    dept = str(getattr(user, "dept_id", "") or "")
    existing_ids = set(
        download_party_attachments_qs(item).values_list("id", flat=True)
    )
    keep_ids = set()
    for idx, item_data in enumerate(attachments_data or []):
        att_id = item_data.get("id")
        file_url = (item_data.get("file_url") or "").strip()
        if not file_url:
            continue
        file_name = (item_data.get("file_name") or "file").strip()[:255]
        sort_val = item_data.get("sort", idx)
        mime_type = normalize_mime_type(item_data.get("mime_type") or "")
        if att_id and att_id in existing_ids:
            PartyCommitteeAttachment.objects.filter(id=att_id, item=item).update(
                file_name=file_name,
                file_url=file_url,
                sort=sort_val,
                mime_type=mime_type,
                modifier=modifier,
                dept_belong_id=dept,
            )
            keep_ids.add(att_id)
        else:
            att = PartyCommitteeAttachment.objects.create(
                item=item,
                kind="download",
                file_name=file_name,
                file_url=file_url,
                file_size=item_data.get("file_size"),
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
        PartyCommitteeAttachment.objects.filter(id__in=remove_ids, item=item).values_list(
            "file_url", flat=True
        )
    )
    PartyCommitteeAttachment.objects.filter(id__in=remove_ids, item=item).update(
        is_deleted=True, modifier=modifier, dept_belong_id=dept
    )
    delete_party_committee_minio_objects([u for u in urls if u])
