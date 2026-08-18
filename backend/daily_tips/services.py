# -*- coding: utf-8 -*-

import logging

import mimetypes
import time

from datetime import datetime, timedelta



from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import Count, Q
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone



from application import dispatch
from application.websocketConfig import websocket_push

from daily_tips.models import DailyTip, DailyTipAttachment
from daily_tips.validators import local_today
from dvadmin.system.models import Dept, MessageCenter, MessageCenterTargetUser, Users

from dvadmin.utils.minio_storage import (

    _get_minio_client,

    minio_build_url,

    minio_delete,

    minio_object_name_from_url,

)



logger = logging.getLogger(__name__)





def _collect_children_dept_ids(parent_ids):
    """递归收集所有子部门ID（含父级自身），用于按部门推送与可见性判断。"""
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



def tip_visible_to_user(tip: DailyTip, user=None, now=None) -> bool:

    """判断贴士对普通用户是否可见。"""

    if tip.is_deleted or tip.status != "published":

        return False

    today = local_today() if now is None else (now.date() if isinstance(now, datetime) else now)

    if tip.publish_start and tip.publish_start > today:

        return False

    if tip.publish_end and tip.publish_end < today:

        return False

    if user is None or getattr(user, "is_superuser", False):

        return True

    if tip.scope_type == SCOPE_ALL:

        return True

    if tip.target_user.filter(id=user.id).exists():

        return True

    if user.dept_id and tip.target_dept.exists():
        dept_ids = _collect_children_dept_ids(list(tip.target_dept.values_list("id", flat=True)))
        if user.dept_id in dept_ids:
            return True

    return False





def published_visible_qs(user=None, now=None):

    """普通用户可见：已发布且在生效窗口内；若提供 user 则额外按目标范围过滤。"""

    today = local_today() if now is None else (now.date() if isinstance(now, datetime) else now)

    qs = (

        DailyTip.objects.filter(

            is_deleted=False,

            status="published",

        )

        .filter(Q(publish_start__isnull=True) | Q(publish_start__lte=today))

        .filter(Q(publish_end__isnull=True) | Q(publish_end__gte=today))
        .select_related("category")
    )

    if user is not None and not getattr(user, "is_superuser", False):

        # 按部门：用户的部门或其任意上级部门被选中即视为可见
        ancestor_dept_ids = set()
        cur = user.dept_id
        while cur:
            ancestor_dept_ids.add(cur)
            parent = Dept.objects.filter(id=cur, status=True).values_list("parent_id", flat=True).first()
            cur = parent
        qs = qs.filter(
            Q(scope_type=SCOPE_ALL)
            | Q(target_user=user)
            | Q(target_dept__id__in=ancestor_dept_ids)
        )

    return qs





def public_list_ordering(qs):

    """信息流排序：置顶 > 权重 > 发布时间 > id。"""

    return qs.annotate(

        sort_time=Coalesce("publish_start", TruncDate("create_datetime"))

    ).order_by("-is_pinned", "-weight", "-sort_time", "-id")





def purge_daily_tip_attachments(

    tip_ids: list,

    modifier: str,

    dept_belong_id: str,

) -> list[str]:

    if not tip_ids:

        return []

    engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"

    urls: list[str] = []

    if engine == "minio":

        att_qs = DailyTipAttachment.objects.filter(

            tip_id__in=tip_ids, is_deleted=False

        )

        urls.extend(u for u in att_qs.values_list("file_url", flat=True) if u)

        urls = list(dict.fromkeys(urls))

    DailyTipAttachment.objects.filter(

        tip_id__in=tip_ids, is_deleted=False

    ).update(

        is_deleted=True,

        modifier=modifier,

        dept_belong_id=dept_belong_id,

    )

    return urls





def delete_daily_tip_minio_objects(urls: list[str]) -> None:

    for url in urls:

        try:

            minio_delete(url, ignore_errors=True)

        except Exception:

            logger.exception("清理日常贴士附件 MinIO 失败 url=%s", url)





MIME_TYPE_MAX_LENGTH = 128


def normalize_mime_type(value: str) -> str:

    """截断至模型字段上限；Office Open XML 等 MIME 常超过 64 字符。"""

    return (value or "").strip()[:MIME_TYPE_MAX_LENGTH]


def guess_mime_type(file_name: str, fallback: str = "") -> str:

    ct, _ = mimetypes.guess_type(file_name or "")

    raw = ct or fallback or "application/octet-stream"

    return normalize_mime_type(raw)





def build_attachment_preview_url(attachment: DailyTipAttachment, expires_secs: int = 300) -> str:

    """生成附件预览用签名 URL（MinIO 预签名；本地存储返回带 token 的 API 地址）。"""

    engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"

    raw = (attachment.file_url or "").strip()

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



    signer = TimestampSigner(salt="daily-tip-attachment-preview")

    token = signer.sign(str(attachment.id))

    base = (getattr(settings, "API_BASE_PATH", "") or "").rstrip("/")

    path = f"/api/daily_tips/attachments/stream/{attachment.id}/"

    return f"{base}{path}?token={token}" if base else f"{path}?token={token}"





def build_attachment_display_url(file_url: str) -> str:

    if not file_url:

        return ""

    engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"

    if engine == "minio":

        return minio_build_url(file_url)

    if file_url.startswith(("http://", "https://")):

        return file_url

    media = settings.MEDIA_URL.rstrip("/")

    return f"{media}/{file_url.lstrip('/')}"





def get_default_category():

    """草稿/上传附件时使用的默认分类。"""

    from daily_tips.models import DailyTipCategory



    cat = (

        DailyTipCategory.objects.filter(is_active=True, is_deleted=False)

        .order_by("sort", "id")

        .first()

    )

    if cat:

        return cat

    return DailyTipCategory.objects.filter(is_deleted=False).order_by("sort", "id").first()


# ═════════════════════════════════════════════════════════════
# 目标推送与补推
# ═════════════════════════════════════════════════════════════

SCOPE_ALL = 3
SCOPE_USER = 0
SCOPE_DEPT = 2
SCOPE_USER_DEPT = 4

DAILY_TIP_PUSH_CONTENT_TYPE = "DAILY_TIP"


def _expand_recipients(tip: DailyTip) -> set[int]:
    """按 scope_type 展开接收用户主键集合（用户 + 部门用户取并集）。"""
    user_ids = set()
    if tip.scope_type == SCOPE_ALL:
        user_ids.update(Users.objects.values_list("id", flat=True))
        return user_ids
    if tip.scope_type in (SCOPE_USER, SCOPE_USER_DEPT):
        user_ids.update(tip.target_user.values_list("id", flat=True))
    if tip.scope_type in (SCOPE_DEPT, SCOPE_USER_DEPT):
        dept_ids = list(tip.target_dept.values_list("id", flat=True))
        if dept_ids:
            all_dept_ids = _collect_children_dept_ids(dept_ids)
            user_ids.update(
                Users.objects.filter(dept_id__in=all_dept_ids)
                .values_list("id", flat=True)
                .distinct()
            )
    return user_ids


def _push_to_recipients(tip: DailyTip, request, user_ids: set[int] | list[int]):
    """向指定用户发送消息中心消息与 WebSocket 推送，并记录到 pushed_user。"""
    if not user_ids:
        return 0
    user_ids = list(user_ids)
    dept_belong = str(getattr(request.user, "dept_id", "") or "")
    modifier = str(request.user.id)
    brief = (tip.summary or (tip.content or "")[:100])[:100]
    publish_at_str = str(tip.publish_start) if tip.publish_start else ""

    msg = MessageCenter.objects.create(
        title=tip.title,
        content=tip.summary or tip.title,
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

    unread_counts = dict(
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
                "contentType": DAILY_TIP_PUSH_CONTENT_TYPE,
                "content": "您有一条新日常贴士",
                "unread": unread_counts.get(uid, 0),
                "notice": {
                    "tip_id": tip.id,
                    "title": tip.title,
                    "brief": brief,
                    "publish_at": publish_at_str,
                },
            },
        )

    tip.pushed_user.add(*user_ids)
    return len(user_ids)


def _apply_target_data(tip: DailyTip, target_data: dict | None):
    """将前端传入的目标范围应用到贴士对象（不保存主表）。"""
    if not target_data:
        return
    scope_type = target_data.get("scope_type")
    if scope_type is not None:
        try:
            tip.scope_type = int(scope_type)
        except (TypeError, ValueError):
            raise ValueError("scope_type 无效")
    if "target_user" in target_data:
        tip.target_user.set(target_data["target_user"] or [])
    if "target_dept" in target_data:
        tip.target_dept.set(target_data["target_dept"] or [])


@transaction.atomic
def publish_tip(tip: DailyTip, request, target_data: dict | None = None):
    """发布：设置状态/时间、展开接收人、推送并记录已推送用户。"""
    if tip.status not in {"draft", "offline"}:
        raise ValueError("仅草稿或已下架状态可发布")

    if target_data:
        _apply_target_data(tip, target_data)
        tip.save(update_fields=["scope_type"])

    user_ids = _expand_recipients(tip)
    if not user_ids:
        raise ValueError("接收范围内没有可选用户，请检查目标用户/部门或改为全员")

    tip.status = "published"
    if not tip.publish_start:
        tip.publish_start = local_today()
    tip.save(update_fields=["status", "publish_start", "update_datetime"])

    tip.pushed_user.set(user_ids)
    _push_to_recipients(tip, request, user_ids)
    cache.set("last_db_change_time", time.time(), timeout=None)
    return len(user_ids)


@transaction.atomic
def re_push_tip(tip: DailyTip, request, target_data: dict | None = None):
    """补推：在已发布贴士上调整目标范围，仅向新增接收人发送推送。"""
    if tip.status != "published":
        raise ValueError("仅已发布贴士可补推")

    if target_data:
        _apply_target_data(tip, target_data)
        tip.save(update_fields=["scope_type"])

    full_user_ids = _expand_recipients(tip)
    if not full_user_ids:
        raise ValueError("调整后接收范围内没有可选用户")

    existing_ids = set(tip.pushed_user.values_list("id", flat=True))
    new_ids = full_user_ids - existing_ids
    if not new_ids:
        raise ValueError("没有新增的接收人，无需补推")

    _push_to_recipients(tip, request, new_ids)
    cache.set("last_db_change_time", time.time(), timeout=None)
    return len(new_ids)


def batch_publish_tips(tip_ids: list, request, target_data: dict | None = None):
    """批量发布草稿/已下架贴士，逐条处理并汇总结果。"""
    if not tip_ids:
        return [], []
    qs = DailyTip.objects.filter(id__in=tip_ids, status__in={"draft", "offline"})
    published_ids = []
    failed = []
    for tip in qs:
        try:
            publish_tip(tip, request, target_data=target_data)
            published_ids.append(tip.id)
        except ValueError as e:
            failed.append({"id": tip.id, "title": tip.title, "reason": str(e)})
    return published_ids, failed

DUTY_PUSH_CONTENT_TYPE = "DUTY_SCHEDULE"


def push_duty_reminder(schedule, request=None) -> bool:
    """向值班排班关联的系统用户推送值班提醒（消息中心）。

    未关联 user 或已推送过则跳过；成功返回 True 并更新 push_status/pushed_at。
    """
    from django.utils import timezone

    from dvadmin.system.models import MessageCenter, MessageCenterTargetUser

    if not schedule.user_id:
        return False
    # 已推送过且排班信息未变时跳过；重新推送可调用 force_push
    if schedule.push_status == "pushed":
        return False

    creator = request.user if request else None
    modifier = str(creator.id) if creator else ""
    dept_belong = str(getattr(creator, "dept_id", "") or "")

    title = f"值班提醒：{schedule.duty_date} {schedule.leader_name}"
    content = (
        f"您将于 {schedule.duty_date} 值班"
        f"（{schedule.get_duty_type_display()}，{schedule.get_time_slot_display()}）"
        f"{('。备注：' + schedule.remark) if schedule.remark else '。'}"
    )

    msg = MessageCenter.objects.create(
        title=title,
        content=content,
        target_type=0,
        creator=creator,
        modifier=modifier,
        dept_belong_id=dept_belong,
    )
    MessageCenterTargetUser.objects.create(
        messagecenter=msg,
        users_id=schedule.user_id,
        creator=creator,
        modifier=modifier,
        dept_belong_id=dept_belong,
    )
    schedule.push_status = "pushed"
    schedule.pushed_at = timezone.now()
    schedule.save(update_fields=["push_status", "pushed_at"])
    return True

