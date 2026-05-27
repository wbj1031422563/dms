# -*- coding: utf-8 -*-
import logging

from application import dispatch
from dvadmin.utils.minio_storage import minio_delete
from party_committee.models import PartyCommitteeAttachment, PartyCommitteeItem

logger = logging.getLogger(__name__)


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
