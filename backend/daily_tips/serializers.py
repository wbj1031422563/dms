# -*- coding: utf-8 -*-
import re

from django.conf import settings
from rest_framework import serializers

from application import dispatch
from daily_tips.models import DailyTip, DailyTipAttachment
from daily_tips.services import build_attachment_display_url
from daily_tips.validators import validate_structured_data, validate_tip_business_rules
from dvadmin.utils.serializers import CustomModelSerializer


def _rewrite_minio_urls_in_html(html: str) -> str:
    if not html:
        return html
    bucket = settings.MINIO_BUCKET
    current_base = f"{settings.MINIO_URL.rstrip('/')}/{bucket}/"
    pattern = re.compile(r'https?://[^/\s"\']+/' + re.escape(bucket) + r'/')
    return pattern.sub(current_base, html)


class DailyTipAttachmentSerializer(CustomModelSerializer):
    """file_url 为存储键；display_url 为浏览器可访问地址。"""

    display_url = serializers.SerializerMethodField()
    preview_url = serializers.SerializerMethodField()

    class Meta:
        model = DailyTipAttachment
        fields = [
            "id",
            "file_name",
            "file_url",
            "display_url",
            "file_size",
            "mime_type",
            "sort",
            "preview_url",
        ]
        read_only_fields = ["id", "file_size", "display_url", "preview_url"]

    def get_display_url(self, obj):
        return build_attachment_display_url(obj.file_url)

    def get_preview_url(self, obj):
        from daily_tips.services import build_attachment_preview_url

        request = self.context.get("request")
        if not request:
            return ""
        try:
            return build_attachment_preview_url(obj)
        except Exception:
            return self.get_display_url(obj)


class DailyTipHomeSerializer(CustomModelSerializer):
    has_override = serializers.SerializerMethodField()
    category_label = serializers.SerializerMethodField()

    class Meta:
        model = DailyTip
        fields = [
            "id",
            "title",
            "category",
            "category_label",
            "summary",
            "is_pinned",
            "has_override",
            "tip_type",
        ]
        read_only_fields = fields

    def get_has_override(self, obj):
        return bool(getattr(obj, "_has_active_override", False) or obj.tip_type == "temporary")

    def get_category_label(self, obj):
        return dict(DailyTip.CATEGORY_CHOICES).get(obj.category, obj.category)


class DailyTipListSerializer(CustomModelSerializer):
    category_label = serializers.CharField(source="get_category_display", read_only=True)
    has_override = serializers.SerializerMethodField()
    publish_start = serializers.DateTimeField(
        format="%Y-%m-%d %H:%M:%S", read_only=True, allow_null=True
    )
    publish_end = serializers.DateTimeField(
        format="%Y-%m-%d %H:%M:%S", read_only=True, allow_null=True
    )

    class Meta:
        model = DailyTip
        fields = [
            "id",
            "title",
            "category",
            "category_label",
            "tip_type",
            "summary",
            "status",
            "weight",
            "is_pinned",
            "show_on_home",
            "publish_start",
            "publish_end",
            "has_override",
            "override_of",
            "create_datetime",
            "update_datetime",
        ]
        read_only_fields = fields

    def get_has_override(self, obj):
        return bool(getattr(obj, "_has_active_override", False))


class DailyTipDetailSerializer(CustomModelSerializer):
    attachments = DailyTipAttachmentSerializer(many=True, read_only=True)
    category_label = serializers.CharField(source="get_category_display", read_only=True)
    content = serializers.SerializerMethodField()
    has_override = serializers.SerializerMethodField()
    overridden_regular = serializers.SerializerMethodField()
    publish_start = serializers.DateTimeField(
        format="%Y-%m-%d %H:%M:%S", read_only=True, allow_null=True
    )
    publish_end = serializers.DateTimeField(
        format="%Y-%m-%d %H:%M:%S", read_only=True, allow_null=True
    )

    class Meta:
        model = DailyTip
        fields = [
            "id",
            "title",
            "category",
            "category_label",
            "tip_type",
            "summary",
            "content",
            "structured_data",
            "external_url",
            "status",
            "weight",
            "is_pinned",
            "show_on_home",
            "publish_start",
            "publish_end",
            "override_of",
            "has_override",
            "overridden_regular",
            "attachments",
            "creator_name",
            "create_datetime",
            "update_datetime",
            "description",
        ]
        read_only_fields = fields

    def get_content(self, obj):
        engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
        if engine == "minio":
            return _rewrite_minio_urls_in_html(obj.content)
        return obj.content

    def get_has_override(self, obj):
        return bool(getattr(obj, "_has_active_override", False))

    def get_overridden_regular(self, obj):
        """详情页：临时贴士展示被覆盖的常规信息。"""
        if obj.tip_type != "temporary" or not obj.override_of_id:
            return None
        regular = getattr(obj, "override_of", None)
        if regular is None:
            regular = DailyTip.objects.filter(
                id=obj.override_of_id, is_deleted=False
            ).first()
        if not regular:
            return None
        return {
            "id": regular.id,
            "title": regular.title,
            "summary": regular.summary,
            "structured_data": regular.structured_data,
            "content": regular.content,
        }


class DailyTipWriteSerializer(CustomModelSerializer):
    attachments = serializers.ListField(
        child=serializers.DictField(), required=False, allow_empty=True, write_only=True
    )

    class Meta:
        model = DailyTip
        fields = [
            "id",
            "title",
            "category",
            "tip_type",
            "summary",
            "content",
            "structured_data",
            "external_url",
            "weight",
            "is_pinned",
            "show_on_home",
            "publish_start",
            "publish_end",
            "override_of",
            "description",
            "attachments",
        ]
        read_only_fields = [
            "id",
            "status",
            "creator",
            "modifier",
            "create_datetime",
            "update_datetime",
            "is_deleted",
        ]

    def validate_structured_data(self, value):
        category = self.initial_data.get("category") or (
            self.instance.category if self.instance else ""
        )
        return validate_structured_data(category, value)

    def validate(self, attrs):
        validate_tip_business_rules(attrs, self.instance)
        category = attrs.get("category") or (
            self.instance.category if self.instance else None
        )
        if category in ("meal", "shuttle"):
            sd = attrs.get(
                "structured_data",
                self.instance.structured_data if self.instance else None,
            )
            validate_structured_data(category, sd)
        return attrs

    def validate_external_url(self, value):
        v = (value or "").strip()
        if v and not (v.startswith("http://") or v.startswith("https://")):
            raise serializers.ValidationError("外链须以 http:// 或 https:// 开头")
        return v

    def _sync_attachments(self, tip, attachments_data):
        if attachments_data is None:
            return
        user = self.context["request"].user
        modifier = str(user.id)
        dept = str(getattr(user, "dept_id", "") or "")
        existing_ids = set(
            tip.attachments.filter(is_deleted=False).values_list("id", flat=True)
        )
        keep_ids = set()
        for idx, item in enumerate(attachments_data or []):
            att_id = item.get("id")
            file_url = (item.get("file_url") or "").strip()
            if not file_url:
                continue
            file_name = (item.get("file_name") or "file").strip()[:255]
            sort_val = item.get("sort", idx)
            mime_type = (item.get("mime_type") or "").strip()
            if att_id and att_id in existing_ids:
                DailyTipAttachment.objects.filter(id=att_id, tip=tip).update(
                    file_name=file_name,
                    file_url=file_url,
                    sort=sort_val,
                    mime_type=mime_type,
                    modifier=modifier,
                    dept_belong_id=dept,
                )
                keep_ids.add(att_id)
            else:
                att = DailyTipAttachment.objects.create(
                    tip=tip,
                    file_name=file_name,
                    file_url=file_url,
                    file_size=item.get("file_size"),
                    mime_type=mime_type,
                    sort=sort_val,
                    creator=user,
                    modifier=modifier,
                    dept_belong_id=dept,
                )
                keep_ids.add(att.id)
        remove_ids = existing_ids - keep_ids
        if remove_ids:
            from daily_tips.services import (
                delete_daily_tip_minio_objects,
                purge_daily_tip_attachments,
            )

            urls = []
            for aid in remove_ids:
                att = DailyTipAttachment.objects.filter(id=aid, tip=tip).first()
                if att and att.file_url:
                    urls.append(att.file_url)
            DailyTipAttachment.objects.filter(id__in=remove_ids, tip=tip).update(
                is_deleted=True, modifier=modifier, dept_belong_id=dept
            )
            delete_daily_tip_minio_objects(urls)

    def create(self, validated_data):
        attachments_data = validated_data.pop("attachments", None)
        instance = super().create(validated_data)
        self._sync_attachments(instance, attachments_data)
        return instance

    def update(self, instance, validated_data):
        attachments_data = validated_data.pop("attachments", None)
        instance = super().update(instance, validated_data)
        self._sync_attachments(instance, attachments_data)
        return instance
