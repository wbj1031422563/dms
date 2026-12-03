"""弹窗内容与投放参数的结构化契约。"""
from rest_framework import serializers
from django.utils import timezone

from dvadmin.system.models import Dept, Role
from portal.models import PortalPage
from portal.topics import is_topic_code

PRESETS = (
    "top-left", "top", "top-right", "left", "center", "right", "bottom-left", "bottom", "bottom-right", "custom",
)


class PositionSerializer(serializers.Serializer):
    preset = serializers.ChoiceField(choices=PRESETS)
    x = serializers.IntegerField(min_value=0, max_value=100, default=50)
    y = serializers.IntegerField(min_value=0, max_value=100, default=50)
    width = serializers.IntegerField(min_value=240, max_value=960, default=480)


class TextStyleSerializer(serializers.Serializer):
    size = serializers.ChoiceField(choices=["small", "large", "huge"], required=False)
    color = serializers.RegexField(r"^#[0-9a-fA-F]{6}$", required=False)
    bold = serializers.BooleanField(required=False)
    italic = serializers.BooleanField(required=False)
    underline = serializers.BooleanField(required=False)


class TextRunSerializer(serializers.Serializer):
    insert = serializers.CharField(trim_whitespace=False, allow_blank=False, max_length=6000)
    attributes = TextStyleSerializer(required=False)

    def to_internal_value(self, data):
        if not isinstance(data, dict) or not isinstance(data.get("insert"), str):
            raise serializers.ValidationError("文字块仅支持格式化文本")
        return super().to_internal_value(data)


class ContentBlockSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=["text", "image"])
    ops = TextRunSerializer(many=True, max_length=200, required=False)
    image_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    alt = serializers.CharField(max_length=150, allow_blank=True, required=False)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if data["kind"] == "text":
            return {"kind": "text", "ops": data.get("ops", [])}
        return {"kind": "image", "image_id": data.get("image_id"), "alt": data.get("alt", "")}

    def validate(self, attrs):
        if attrs["kind"] == "text":
            ops = attrs.get("ops", [])
            if sum(len(run["insert"]) for run in ops) > 6000:
                raise serializers.ValidationError("单个文字块最多 6000 字符")
            return {"kind": "text", "ops": ops}
        return {"kind": "image", "image_id": attrs.get("image_id"), "alt": attrs.get("alt", "")}


class PromotionActionSerializer(serializers.Serializer):
    """受控站内动作，只保存来源引用，不接受任意 URL。"""

    kind = serializers.ChoiceField(choices=["topic", "menu", "app", "notice"])
    id = serializers.IntegerField(min_value=1)
    label = serializers.CharField(max_length=32, allow_blank=True, required=False, default="")


class PromotionConfig(serializers.Serializer):
    title = serializers.CharField(max_length=64)
    mode = serializers.ChoiceField(choices=["dialog", "floating"], default="dialog")
    position = PositionSerializer(default=lambda: {"preset": "center", "x": 50, "y": 50, "width": 480})
    blocks = ContentBlockSerializer(many=True, max_length=10, default=list)
    action = PromotionActionSerializer(allow_null=True, required=False, default=None)
    pages = serializers.ListField(child=serializers.CharField(max_length=48), min_length=1, max_length=24, default=lambda: ["home"])
    scope_type = serializers.ChoiceField(choices=[1, 2, 3], default=3)
    target_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), max_length=100, default=list)
    starts_at = serializers.DateTimeField(allow_null=True, default=None, default_timezone=timezone.get_default_timezone())
    ends_at = serializers.DateTimeField(allow_null=True, default=None, default_timezone=timezone.get_default_timezone())
    frequency = serializers.ChoiceField(choices=["once", "daily"], default="once")
    priority = serializers.IntegerField(min_value=0, max_value=100, default=50)

    def validate(self, attrs):
        start, end = attrs["starts_at"], attrs["ends_at"]
        if start and end and start >= end:
            raise serializers.ValidationError({"ends_at": "结束时间必须晚于开始时间"})
        pages = list(dict.fromkeys(attrs["pages"]))
        if any(code != "home" and not is_topic_code(code) for code in pages) or (
            PortalPage.objects.filter(code__in=pages).count() != len(pages)
        ):
            raise serializers.ValidationError({"pages": "请选择现有门户页面"})
        targets = list(dict.fromkeys(attrs["target_ids"]))
        scope = attrs["scope_type"]
        if scope != 3:
            model = Role if scope == 1 else Dept
            if not targets or model.objects.filter(pk__in=targets).count() != len(targets):
                raise serializers.ValidationError({"target_ids": "请选择有效的角色或部门"})
        attrs["pages"] = pages
        attrs["target_ids"] = targets if scope != 3 else []
        if sum(block["kind"] == "image" for block in attrs["blocks"]) > 4:
            raise serializers.ValidationError({"blocks": "单条投放最多四张图片"})
        return attrs


class PromotionEventSerializer(serializers.Serializer):
    page = serializers.CharField(max_length=48)
    version = serializers.IntegerField(min_value=1, max_value=2**31 - 1)
    event = serializers.ChoiceField(choices=["displayed", "dismissed"])
