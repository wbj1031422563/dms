# -*- coding: utf-8 -*-
import logging

from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from application import dispatch
from application.websocketConfig import websocket_push
from dvadmin.system.models import MessageCenter, MessageCenterTargetUser, Users
from dvadmin.utils.content_attachment import (
    build_attachment_preview_url,
    normalize_mime_type,
)
from dvadmin.utils.minio_storage import minio_delete
from party_committee.models import (
    PartyCommitteeAttachment,
    PartyCommitteeItem,
    PartyCommitteePushRecord,
)

logger = logging.getLogger(__name__)

PARTY_ATTACHMENT_PREVIEW_SALT = "party-committee-attachment-preview"
PARTY_ATTACHMENT_STREAM_PATH = (
    "/api/party_committee/public/attachments/stream/{attachment_id}/"
)


def _collect_children_dept_ids(parent_ids):
    """递归收集所有子部门ID（含父级自身），用于按部门推送。"""
    from dvadmin.system.models import Dept

    collected = set(parent_ids)
    current = list(parent_ids)
    while current:
        children = Dept.objects.filter(parent_id__in=current, status=True).values_list("id", flat=True)
        children = list(children)
        if not children:
            break
        collected.update(children)
        current = children
    return collected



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


def party_item_published_visible(item: PartyCommitteeItem, user=None) -> bool:
    """判断条目是否已发布且未过期；传入 user 时同时校验定向可见性。"""
    if item.is_deleted or item.status != "published":
        return False
    now = timezone.now()
    if item.expire_at and item.expire_at <= now:
        return False
    if user is not None:
        return _published_visible_for_user(item, user)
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
    return party_item_published_visible(item, user)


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


def _expand_recipients(item: PartyCommitteeItem) -> set[int]:
    """按 scope_type 展开接收用户主键集合。"""
    user_ids = set()
    scope = getattr(item, "scope_type", None)
    if scope in (0, 4):
        user_ids.update(item.target_user.values_list("id", flat=True))
    if scope == 1:
        user_ids.update(
            Users.objects.filter(role__in=item.target_role.all())
            .values_list("id", flat=True)
            .distinct()
        )
    if scope in (2, 4):
        dept_ids = list(item.target_dept.values_list("id", flat=True))
        if dept_ids:
            all_dept_ids = _collect_children_dept_ids(dept_ids)
            user_ids.update(
                Users.objects.filter(dept_id__in=all_dept_ids)
                .values_list("id", flat=True)
                .distinct()
            )
    if scope is None or scope == 3:
        user_ids.update(Users.objects.values_list("id", flat=True))
    return user_ids


def _published_visible_for_user(item: PartyCommitteeItem, user) -> bool:
    """判断某已发布条目对当前用户是否可见（全员公开 + 定向可见）。"""
    if item.is_deleted or item.status != "published":
        return False
    if item.expire_at and item.expire_at <= timezone.now():
        return False
    scope = getattr(item, "scope_type", None)
    if scope is None or scope == 3:
        return True
    if scope == 0:
        return item.target_user.filter(id=user.id).exists()
    if scope == 1:
        return user.role.filter(id__in=item.target_role.values_list("id", flat=True)).exists()
    if scope == 2:
        return item.target_dept.filter(id=getattr(user, "dept_id", None)).exists()
    if scope == 4:
        if item.target_user.filter(id=user.id).exists():
            return True
        if item.target_dept.filter(id=getattr(user, "dept_id", None)).exists():
            return True
        return False
    return True


def _push_to_recipients(item: PartyCommitteeItem, request, user_ids: set[int] | list[int], set_pushed: bool = True):
    """向指定用户发送消息中心消息与 WebSocket 推送。"""
    if not user_ids:
        return
    user_ids = list(user_ids)
    now = timezone.now()
    dept_belong = str(getattr(request.user, "dept_id", "") or "")
    modifier = str(request.user.id)
    brief = (item.summary or item.title or "")[:100]

    msg = MessageCenter.objects.create(
        title=item.title,
        content=item.content or item.summary or item.title,
        target_type=0,
        creator=request.user,
        modifier=modifier,
        dept_belong_id=dept_belong,
    )

    target_rows = [
        MessageCenterTargetUser(
            messagecenter=msg,
            users_id=uid,
            creator=request.user,
            modifier=modifier,
            dept_belong_id=dept_belong,
        )
        for uid in user_ids
    ]
    MessageCenterTargetUser.objects.bulk_create(target_rows, ignore_conflicts=True)

    unread_counts: dict[int, int] = dict(
        MessageCenterTargetUser.objects.filter(
            users_id__in=user_ids, is_read=False
        )
        .values("users_id")
        .annotate(cnt=Count("id"))
        .values_list("users_id", "cnt")
    )

    for uid in user_ids:
        websocket_push(
            uid,
            {
                "sender": "system",
                "contentType": "PARTY_COMMITTEE",
                "content": "您有一条新的党委宣传",
                "unread": unread_counts.get(uid, 0),
                "party_committee": {
                    "item_id": item.id,
                    "title": item.title,
                    "brief": brief,
                    "publish_at": str(item.publish_at) if item.publish_at else "",
                },
            },
        )

    if set_pushed:
        PartyCommitteePushRecord.objects.filter(
            party_committee_item=item, recipient_id__in=user_ids, push_status="pending"
        ).update(push_status="pushed")


@transaction.atomic
def publish_item(item: PartyCommitteeItem, request):
    """
    发布：更新状态与时间、批量创建接收人、发送消息中心/WebSocket 推送。
    """
    user_ids = _expand_recipients(item)
    if not user_ids:
        raise ValueError("接收范围内没有可选用户，请检查目标用户/角色/部门或改为全员")

    now = timezone.now()
    item.status = "published"
    item.publish_at = now
    item.save(update_fields=["status", "publish_at"])

    dept_belong = str(getattr(request.user, "dept_id", "") or "")
    modifier = str(request.user.id)
    records = [
        PartyCommitteePushRecord(
            party_committee_item=item,
            recipient_id=uid,
            push_status="pending",
            creator=request.user,
            modifier=modifier,
            dept_belong_id=dept_belong,
        )
        for uid in user_ids
    ]
    PartyCommitteePushRecord.objects.bulk_create(records, ignore_conflicts=True)

    _push_to_recipients(item, request, user_ids, set_pushed=True)


@transaction.atomic
def re_push_item(item: PartyCommitteeItem, request, target_data: dict | None = None):
    """
    补推：在已发布条目上调整目标范围，仅向新增接收人发送推送与消息中心通知。
    """
    if item.status != "published":
        raise ValueError("仅已发布条目可补推")

    if target_data:
        scope_type = target_data.get("scope_type")
        if scope_type is not None:
            item.scope_type = int(scope_type)
            item.save(update_fields=["scope_type"])
        if "target_user" in target_data:
            item.target_user.set(target_data["target_user"] or [])
        if "target_role" in target_data:
            item.target_role.set(target_data["target_role"] or [])
        if "target_dept" in target_data:
            item.target_dept.set(target_data["target_dept"] or [])

    full_user_ids = _expand_recipients(item)
    if not full_user_ids:
        raise ValueError("调整后接收范围内没有可选用户")

    existing_ids = set(
        PartyCommitteePushRecord.objects.filter(party_committee_item=item).values_list(
            "recipient_id", flat=True
        )
    )
    new_ids = full_user_ids - existing_ids
    if not new_ids:
        raise ValueError("没有新增的接收人，无需补推")

    dept_belong = str(getattr(request.user, "dept_id", "") or "")
    modifier = str(request.user.id)
    records = [
        PartyCommitteePushRecord(
            party_committee_item=item,
            recipient_id=uid,
            push_status="pending",
            creator=request.user,
            modifier=modifier,
            dept_belong_id=dept_belong,
        )
        for uid in new_ids
    ]
    PartyCommitteePushRecord.objects.bulk_create(records, ignore_conflicts=True)

    _push_to_recipients(item, request, new_ids, set_pushed=True)
    return len(new_ids)


def batch_publish_items(item_ids: list, request):
    """批量发布草稿/已下架条目，逐条处理并汇总结果。"""
    if not item_ids:
        return [], []
    qs = PartyCommitteeItem.objects.filter(
        id__in=item_ids, status__in={"draft", "offline"}
    )
    published_ids = []
    failed = []
    for item in qs:
        try:
            publish_item(item, request)
            published_ids.append(item.id)
        except ValueError as e:
            failed.append({"id": item.id, "title": item.title, "reason": str(e)})
    return published_ids, failed
