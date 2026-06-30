# -*- coding: utf-8 -*-
import logging
import time

from django.core.cache import cache
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from application import dispatch
from application.websocketConfig import websocket_push
from dvadmin.system.models import Users
from dvadmin.utils.content_attachment import (
    build_attachment_display_url,
    build_attachment_preview_url,
    guess_mime_type,
    normalize_mime_type,
)
from dvadmin.utils.minio_storage import minio_delete
from inform_notic.models import Notice, NoticeAttachment, NoticeAuditLog, NoticeRecipient

NOTICE_ATTACHMENT_PREVIEW_SALT = "notice-attachment-preview"
NOTICE_ATTACHMENT_STREAM_PATH = "/api/notice/notices/attachments/stream/{attachment_id}/"

logger = logging.getLogger(__name__)


def _expand_recipients(notice: Notice) -> list[int]:
    """按 scope_type 展开接收用户主键列表。"""
    if notice.scope_type == 0:
        return list(notice.target_user.values_list("id", flat=True))
    if notice.scope_type == 1:
        return list(
            Users.objects.filter(role__in=notice.target_role.all())
            .values_list("id", flat=True)
            .distinct()
        )
    if notice.scope_type == 2:
        return list(
            Users.objects.filter(dept__in=notice.target_dept.all())
            .values_list("id", flat=True)
            .distinct()
        )
    if notice.scope_type == 3:
        return list(Users.objects.values_list("id", flat=True))
    return []


@transaction.atomic
def publish_notice(notice: Notice, request):
    """
    发布：更新状态与时间、批量创建接收人、紧急通知 WebSocket 推送、审计日志。
    """
    user_ids = _expand_recipients(notice)
    if not user_ids:
        raise ValueError("接收范围内没有可选用户，请检查目标用户/角色/部门或改为全员")

    now = timezone.now()
    notice.status = "published"
    notice.publish_at = now
    notice.save(update_fields=["status", "publish_at"])

    dept_belong = str(getattr(request.user, "dept_id", "") or "")
    modifier = str(request.user.id)
    recipients = [
        NoticeRecipient(
            notice=notice,
            recipient_id=uid,
            push_status="pending",
            creator=request.user,
            modifier=modifier,
            dept_belong_id=dept_belong,
        )
        for uid in user_ids
    ]
    NoticeRecipient.objects.bulk_create(recipients, ignore_conflicts=True)

    if notice.notice_type == "urgent":
        brief = (notice.content or "")[:100]
        # 批量查询所有目标用户的未读数，一条 SQL 替代 N+1
        unread_counts: dict[int, int] = dict(
            NoticeRecipient.objects.filter(
                recipient_id__in=user_ids,
                read_status="unread",
                notice__status="published",
            )
            .values("recipient_id")
            .annotate(cnt=Count("id"))
            .values_list("recipient_id", "cnt")
        )
        publish_at_str = str(notice.publish_at)
        for uid in user_ids:
            websocket_push(
                uid,
                {
                    "sender": "system",
                    "contentType": "NOTICE_URGENT",
                    "content": "您有一条紧急通知",
                    "unread": unread_counts.get(uid, 0),
                    "notice": {
                        "notice_id": notice.id,
                        "title": notice.title,
                        "brief": brief,
                        "notice_type": "urgent",
                        "publish_at": publish_at_str,
                    },
                },
            )
        NoticeRecipient.objects.filter(notice=notice, push_status="pending").update(
            push_status="pushed"
        )

    NoticeAuditLog.objects.create(
        notice=notice,
        action="publish",
        operator=request.user,
        detail=f"发布通知，接收人数：{len(user_ids)}",
        creator=request.user,
        modifier=modifier,
        dept_belong_id=dept_belong,
    )
    cache.set("last_db_change_time", time.time(), timeout=None)


@transaction.atomic
def revoke_notice(notice: Notice, request):
    """撤回：更新状态、紧急通知推送撤回、审计日志。"""
    now = timezone.now()
    notice.status = "revoked"
    notice.update_datetime = now
    notice.save(update_fields=["status", "update_datetime"])

    if notice.notice_type == "urgent":
        user_ids = NoticeRecipient.objects.filter(notice=notice).values_list(
            "recipient_id", flat=True
        )
        for uid in user_ids:
            websocket_push(
                uid,
                {
                    "sender": "system",
                    "contentType": "NOTICE_REVOKE",
                    "content": "一条紧急通知已被撤回",
                    "notice": {"notice_id": notice.id},
                },
            )

    NoticeAuditLog.objects.create(
        notice=notice,
        action="revoke",
        operator=request.user,
        detail="撤回通知",
        creator=request.user,
        modifier=str(request.user.id),
        dept_belong_id=str(getattr(request.user, "dept_id", "") or ""),
    )
    cache.set("last_db_change_time", time.time(), timeout=None)


def purge_notice_attachments(
    notice_ids: list,
    modifier: str,
    dept_belong_id: str,
) -> list[str]:
    """
    软删指定通知下的附件行；若当前文件引擎为 minio，返回库中 file_url 列表，
    供调用方在数据库事务提交后再 minio_delete（避免事务回滚后对象已删）。
    """
    if not notice_ids:
        return []
    qs = NoticeAttachment.objects.filter(notice_id__in=notice_ids, is_deleted=False)
    engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
    urls: list[str] = []
    if engine == "minio":
        urls = [u for u in qs.values_list("file_url", flat=True) if u]
    qs.update(
        is_deleted=True,
        modifier=modifier,
        dept_belong_id=dept_belong_id,
    )
    return urls


def delete_notice_minio_objects(urls: list[str]) -> None:
    """在 DB 事务提交后调用，删除 MinIO 上的通知附件对象。"""
    for url in urls:
        try:
            minio_delete(url, ignore_errors=True)
        except Exception:
            logger.exception("清理通知附件 MinIO 失败 url=%s", url)


def standalone_notice_attachments_qs(notice):
    return notice.attachments.filter(is_deleted=False, kind="download")


def build_notice_attachment_preview_url(attachment: NoticeAttachment, expires_secs: int = 300) -> str:
    return build_attachment_preview_url(
        attachment_id=attachment.id,
        file_url=attachment.file_url,
        stream_path=NOTICE_ATTACHMENT_STREAM_PATH.format(attachment_id=attachment.id),
        salt=NOTICE_ATTACHMENT_PREVIEW_SALT,
        expires_secs=expires_secs,
    )


def user_can_access_notice_attachment(user, attachment: NoticeAttachment) -> bool:
    notice = attachment.notice
    if not notice or notice.is_deleted:
        return False
    if notice.creator_id == user.id:
        return True
    if notice.status != "published":
        return False
    return NoticeRecipient.objects.filter(
        notice=notice, recipient=user, is_deleted=False
    ).exists()


def sync_notice_standalone_attachments(notice, attachments_data, user):
    """仅同步独立下载附件，不影响富文本插图附件行。"""
    if attachments_data is None:
        return
    modifier = str(user.id)
    dept = str(getattr(user, "dept_id", "") or "")
    existing_map: dict[int, NoticeAttachment] = {
        att.id: att for att in standalone_notice_attachments_qs(notice)
    }
    existing_ids = set(existing_map.keys())
    keep_ids: set[int] = set()
    to_update: list[NoticeAttachment] = []
    to_create: list[NoticeAttachment] = []

    for idx, item in enumerate(attachments_data or []):
        att_id = item.get("id")
        file_url = (item.get("file_url") or "").strip()
        if not file_url:
            continue
        file_name = (item.get("file_name") or "file").strip()[:255]
        sort_val = item.get("sort", idx)
        mime_type = normalize_mime_type(item.get("mime_type") or "")
        if att_id and att_id in existing_ids:
            att = existing_map[att_id]
            att.file_name = file_name
            att.file_url = file_url
            att.sort = sort_val
            att.mime_type = mime_type
            att.modifier = modifier
            att.dept_belong_id = dept
            to_update.append(att)
            keep_ids.add(att_id)
        else:
            to_create.append(
                NoticeAttachment(
                    notice=notice,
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
            )

    if to_update:
        NoticeAttachment.objects.bulk_update(
            to_update,
            fields=["file_name", "file_url", "sort", "mime_type", "modifier", "dept_belong_id"],
        )
    if to_create:
        created = NoticeAttachment.objects.bulk_create(to_create)
        for att in created:
            keep_ids.add(att.id)

    remove_ids = existing_ids - keep_ids
    if not remove_ids:
        return
    urls = list(
        NoticeAttachment.objects.filter(id__in=remove_ids, notice=notice).values_list(
            "file_url", flat=True
        )
    )
    NoticeAttachment.objects.filter(id__in=remove_ids, notice=notice).update(
        is_deleted=True, modifier=modifier, dept_belong_id=dept
    )
    delete_notice_minio_objects([u for u in urls if u])
