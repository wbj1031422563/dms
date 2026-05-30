# -*- coding: utf-8 -*-

import logging

import mimetypes

from datetime import datetime, timedelta



from django.conf import settings

from django.db.models import Q

from django.db.models.functions import Coalesce, TruncDate

from django.utils import timezone



from application import dispatch

from daily_tips.models import DailyTip, DailyTipAttachment
from daily_tips.validators import local_today

from dvadmin.utils.minio_storage import (

    _get_minio_client,

    minio_build_url,

    minio_delete,

    minio_object_name_from_url,

)



logger = logging.getLogger(__name__)





def tip_visible_to_user(tip: DailyTip, now=None) -> bool:

    """判断贴士对普通用户是否可见。"""

    if tip.is_deleted or tip.status != "published":

        return False

    today = local_today() if now is None else (now.date() if isinstance(now, datetime) else now)

    if tip.publish_start and tip.publish_start > today:

        return False

    if tip.publish_end and tip.publish_end < today:

        return False

    return True





def published_visible_qs(now=None):

    """普通用户可见：已发布且在生效窗口内。"""

    today = local_today() if now is None else (now.date() if isinstance(now, datetime) else now)

    return (

        DailyTip.objects.filter(

            is_deleted=False,

            status="published",

        )

        .filter(Q(publish_start__isnull=True) | Q(publish_start__lte=today))

        .filter(Q(publish_end__isnull=True) | Q(publish_end__gte=today))

        .select_related("category")

    )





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


