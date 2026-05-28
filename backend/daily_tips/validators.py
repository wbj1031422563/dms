# -*- coding: utf-8 -*-
"""structured_data 按 category 的 Schema 校验。"""

from rest_framework import serializers


def validate_structured_data(category: str, data) -> dict | None:
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise serializers.ValidationError({"structured_data": "须为 JSON 对象"})

    if category in ("office", "other"):
        return data or None

    if category == "meal":
        if "weekday" not in data:
            raise serializers.ValidationError(
                {"structured_data": "就餐贴士须包含 weekday 字段"}
            )
        return data

    if category == "shuttle":
        lines = data.get("lines")
        if not isinstance(lines, list) or len(lines) < 1:
            raise serializers.ValidationError(
                {"structured_data": "班车贴士须至少包含 1 条线路（lines）"}
            )
        return data

    return data


def validate_tip_business_rules(attrs, instance=None):
    """发布窗口、临时覆盖等业务约束。"""
    publish_start = attrs.get(
        "publish_start", getattr(instance, "publish_start", None) if instance else None
    )
    publish_end = attrs.get(
        "publish_end", getattr(instance, "publish_end", None) if instance else None
    )
    if publish_start and publish_end and publish_end < publish_start:
        raise serializers.ValidationError(
            {"publish_end": "失效时间不能早于生效开始时间"}
        )

    tip_type = attrs.get(
        "tip_type", getattr(instance, "tip_type", "regular") if instance else "regular"
    )
    override_of = attrs.get(
        "override_of",
        getattr(instance, "override_of", None) if instance else None,
    )

    if tip_type == "temporary":
        if not override_of:
            raise serializers.ValidationError(
                {"override_of": "临时调整贴士须指定被覆盖的常规贴士"}
            )
        if override_of.tip_type != "regular":
            raise serializers.ValidationError(
                {"override_of": "仅可覆盖类型为「常规」的贴士"}
            )
    elif override_of:
        raise serializers.ValidationError(
            {"override_of": "仅临时调整类型可填写 override_of"}
        )
