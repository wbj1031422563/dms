# -*- coding: utf-8 -*-
import logging

from application import dispatch
from dvadmin.utils.minio_storage import minio_delete
from inform_bulletin.models import BulletinAttachment, BulletinItem

logger = logging.getLogger(__name__)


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
