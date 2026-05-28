# -*- coding: utf-8 -*-
import logging
import mimetypes
from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from application import dispatch
from dvadmin.utils.minio_storage import (
    _get_minio_client,
    minio_build_url,
    minio_delete,
    minio_object_name_from_url,
)
from daily_tips.models import DailyTip, DailyTipAttachment

logger = logging.getLogger(__name__)

CATEGORY_HOME_PRIORITY = ("meal", "shuttle", "office", "other")


def tip_visible_to_user(tip: DailyTip, now=None) -> bool:
    """判断贴士对普通用户是否可见。"""
    if tip.is_deleted or tip.status != "published":
        return False
    now = now or timezone.now()
    if tip.publish_start and tip.publish_start > now:
        return False
    if tip.publish_end and tip.publish_end < now:
        return False
    return True


def published_visible_qs(now=None):
    """普通用户可见：已发布且在生效窗口内。"""
    now = now or timezone.now()
    return DailyTip.objects.filter(
        is_deleted=False,
        status="published",
    ).filter(Q(publish_start__isnull=True) | Q(publish_start__lte=now)).filter(
        Q(publish_end__isnull=True) | Q(publish_end__gte=now)
    )


def active_override_map(now=None) -> dict[int, DailyTip]:
    """常规贴士 id -> 当前生效中的临时贴士。"""
    now = now or timezone.now()
    overrides = (
        published_visible_qs(now)
        .filter(tip_type="temporary", override_of_id__isnull=False)
        .select_related("override_of")
    )
    return {o.override_of_id: o for o in overrides if o.override_of_id}


def resolve_public_tips(qs, now=None) -> list[DailyTip]:
    """
    临时覆盖：存在生效中的 temporary 时，列表/首页不重复展示被覆盖的 regular。
    返回的 temporary 条目可挂 has_active_override=True（表示其正在覆盖常规）。
    """
    now = now or timezone.now()
    tips = list(qs)
    overrides = active_override_map(now)
    covered_regular_ids = set(overrides.keys())
    result: list[DailyTip] = []
    for tip in tips:
        if tip.tip_type == "regular" and tip.id in covered_regular_ids:
            temp = overrides[tip.id]
            temp._has_active_override = True  # noqa: SLF001
            temp._overridden_regular_id = tip.id
            result.append(temp)
        elif tip.tip_type == "temporary" and tip.override_of_id in covered_regular_ids:
            if tip.id == overrides[tip.override_of_id].id:
                tip._has_active_override = True
                result.append(tip)
            continue
        else:
            result.append(tip)
    return result


def sort_tips_for_home(tips: list[DailyTip]) -> list[DailyTip]:
    def sort_key(t: DailyTip):
        try:
            cat_rank = CATEGORY_HOME_PRIORITY.index(t.category)
        except ValueError:
            cat_rank = 99
        ps = t.publish_start or timezone.datetime.min.replace(tzinfo=timezone.get_current_timezone())
        return (
            -int(t.is_pinned),
            -t.weight,
            cat_rank,
            -(ps.timestamp() if hasattr(ps, "timestamp") else 0),
            -t.id,
        )

    return sorted(tips, key=sort_key)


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


def guess_mime_type(file_name: str, fallback: str = "") -> str:
    ct, _ = mimetypes.guess_type(file_name or "")
    return ct or fallback or "application/octet-stream"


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
