# -*- coding: utf-8 -*-
import logging
import time

from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from application import dispatch
from application.websocketConfig import websocket_push
from dvadmin.system.models import Users
from dvadmin.utils.minio_storage import minio_delete
from inform_notic.models import Notice, NoticeAttachment, NoticeAuditLog, NoticeRecipient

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
        for uid in user_ids:
            unread = NoticeRecipient.objects.filter(
                recipient_id=uid,
                read_status="unread",
                notice__status="published",
            ).count()
            websocket_push(
                uid,
                {
                    "sender": "system",
                    "contentType": "NOTICE_URGENT",
                    "content": "您有一条紧急通知",
                    "unread": unread,
                    "notice": {
                        "notice_id": notice.id,
                        "title": notice.title,
                        "brief": brief,
                        "notice_type": "urgent",
                        "publish_at": str(notice.publish_at),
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
    notice.status = "revoked"
    notice.save(update_fields=["status"])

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
