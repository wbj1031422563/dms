"""专题页面标识、投放范围和管理接口输入。"""
import re

from django.db.models import Exists, OuterRef, Q
from rest_framework import serializers

from portal.models import PortalPage, PortalPageRelease
from sso_apps.visibility import user_org_ids

DRAFT_SUFFIX = "__draft"
TOPIC_CODE = re.compile(r"[a-z][a-z0-9-]{1,47}")


def is_topic_code(code):
    return isinstance(code, str) and code != "home" and TOPIC_CODE.fullmatch(code) is not None


def topic_pages():
    return PortalPage.objects.exclude(code="home").filter(code__regex=r"^[a-z][a-z0-9-]{1,47}$").annotate(
        has_release=Exists(PortalPageRelease.objects.filter(page_id=OuterRef("pk"))),
    )


def visible_topics(user):
    topics = topic_pages().filter(status=1, has_release=True)
    if not user or not user.is_authenticated:
        return topics.none()
    if user.is_superuser:
        return topics
    return topics.filter(
        Q(scope_type=3)
        | Q(scope_type=1, target_role__in=user.role.all())
        | Q(scope_type=2, target_dept__id__in=user_org_ids(user)),
    ).distinct()


class TopicSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = PortalPage
        fields = ["status", "scope_type", "target_role", "target_dept"]

    def validate(self, attrs):
        scope = attrs.get("scope_type", getattr(self.instance, "scope_type", 3))
        for value, field in ((1, "target_role"), (2, "target_dept")):
            selected = attrs.get(field)
            if selected is None:
                selected = list(getattr(self.instance, field).all()) if self.instance else []
            if scope == value and not selected:
                raise serializers.ValidationError({field: "请选择至少一个可见对象"})
            if len(selected) > 100:
                raise serializers.ValidationError({field: "最多选择 100 项"})
            attrs[field] = selected if scope == value else []
        return attrs


class TopicCreateSerializer(TopicSettingsSerializer):
    copy_from = serializers.CharField(max_length=48, required=False, write_only=True)

    class Meta(TopicSettingsSerializer.Meta):
        fields = ["name", "code", "copy_from", *TopicSettingsSerializer.Meta.fields]

    def validate_code(self, code):
        if not is_topic_code(code):
            raise serializers.ValidationError("标识须以小写字母开头，由 2–48 个小写字母、数字或短横线组成，且不能为 home")
        if PortalPage.all_objects.filter(code__in=[code, code + DRAFT_SUFFIX]).exists():
            raise serializers.ValidationError("此页面标识已使用")
        return code


class TopicReadSerializer(serializers.ModelSerializer):
    has_release = serializers.BooleanField(read_only=True)

    class Meta:
        model = PortalPage
        fields = ["id", "code", "name", "status", "has_release", "scope_type", "target_role", "target_dept"]
