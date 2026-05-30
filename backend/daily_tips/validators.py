# -*- coding: utf-8 -*-

"""highlights 宽松校验与发布窗口等业务规则。"""

from datetime import date, datetime

from django.conf import settings
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from rest_framework import serializers


def local_today() -> date:
    """当前本地日期（兼容 USE_TZ=False）。"""
    if settings.USE_TZ:
        return timezone.localdate()
    return timezone.now().date()


def validate_highlights(data) -> dict | None:
    if data is None:
        return None
    if not isinstance(data, dict):
        raise serializers.ValidationError({"highlights": "须为 JSON 对象"})

    layout = data.get("layout") or "grid"
    if layout not in ("grid", "table"):
        raise serializers.ValidationError({"highlights": "layout 须为 grid 或 table"})

    if layout == "grid":
        items = data.get("items")
        if not isinstance(items, list) or len(items) < 1:
            raise serializers.ValidationError({"highlights": "grid 布局须包含非空 items"})
        return {**data, "layout": "grid"}

    rows = data.get("rows")
    if not isinstance(rows, list) or len(rows) < 1:
        raise serializers.ValidationError({"highlights": "table 布局须包含非空 rows"})
    return {**data, "layout": "table"}


def parse_publish_date(value) -> date | None:
    """将前端日期字符串或历史 datetime 转为 date。"""
    if value is None or value == "":
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        if settings.USE_TZ:
            if timezone.is_naive(value):
                value = timezone.make_aware(value, timezone.get_current_timezone())
            return timezone.localtime(value).date()
        return value.date()
    s = str(value).strip()
    if not s:
        return None
    d = parse_date(s[:10])
    if d:
        return d
    dt = parse_datetime(s)
    if dt:
        if settings.USE_TZ:
            if timezone.is_naive(dt):
                dt = timezone.make_aware(dt, timezone.get_current_timezone())
            return timezone.localtime(dt).date()
        return dt.date()
    return None


def normalize_publish_start(value):
    return parse_publish_date(value)


def normalize_publish_end(value):
    return parse_publish_date(value)


def validate_tip_business_rules(attrs, instance=None):
    if "publish_start" in attrs:
        attrs["publish_start"] = normalize_publish_start(attrs.get("publish_start"))
    if "publish_end" in attrs:
        attrs["publish_end"] = normalize_publish_end(attrs.get("publish_end"))

    publish_start = attrs.get(
        "publish_start", getattr(instance, "publish_start", None) if instance else None
    )
    publish_end = attrs.get(
        "publish_end", getattr(instance, "publish_end", None) if instance else None
    )

    if publish_start and publish_end and publish_end < publish_start:
        raise serializers.ValidationError({"publish_end": "失效日期不能早于生效开始日期"})
