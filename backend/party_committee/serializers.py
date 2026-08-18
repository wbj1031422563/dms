# -*- coding: utf-8 -*-
import re

from django.conf import settings
from django.utils import timezone
from django.utils.html import strip_tags
from rest_framework import serializers

from application import dispatch
from dvadmin.utils.content_attachment import build_attachment_display_url
from dvadmin.utils.minio_storage import minio_build_url, minio_object_name_from_url
from dvadmin.utils.serializers import CustomModelSerializer
from party_committee.models import (
    PartyCommitteeAttachment,
    PartyCommitteeCategory,
    PartyCommitteeItem,
)
from party_committee.services import (
    build_party_attachment_preview_url,
    download_party_attachments_qs,
    sync_party_download_attachments,
)


def _rewrite_minio_urls_in_html(html: str) -> str:
    if not html:
        return html
    bucket = settings.MINIO_BUCKET
    current_base = f"{settings.MINIO_URL.rstrip('/')}/{bucket}/"
    pattern = re.compile(r'https?://[^/\s"\']+/' + re.escape(bucket) + r'/')
    return pattern.sub(current_base, html)


def party_committee_has_readable_body(obj: PartyCommitteeItem) -> bool:
    if (obj.link_url or "").strip():
        return True
    if (getattr(obj, "cover", None) or "").strip():
        return True
    return bool(strip_tags(obj.content or "").strip())


def _cover_display_url(obj: PartyCommitteeItem) -> str:
    raw = (getattr(obj, "cover", None) or "").strip()
    if not raw:
        return ""
    engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
    if engine == "minio":
        return minio_build_url(raw)
    return raw


def _is_item_expired(obj: PartyCommitteeItem) -> bool:
    if getattr(obj, "status", "") != "published":
        return False
    expire_at = getattr(obj, "expire_at", None)
    if not expire_at:
        return False
    return expire_at <= timezone.now()


def _display_status(obj: PartyCommitteeItem) -> str:
    return "expired" if _is_item_expired(obj) else (getattr(obj, "status", "") or "")


class PartyCommitteeCategorySerializer(CustomModelSerializer):
    class Meta:
        model = PartyCommitteeCategory
        fields = "__all__"
        read_only_fields = ["id"]


class PartyCommitteeAttachmentSerializer(CustomModelSerializer):
    display_url = serializers.SerializerMethodField()
    preview_url = serializers.SerializerMethodField()

    class Meta:
        model = PartyCommitteeAttachment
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
        if not self.context.get("request"):
            return ""
        try:
            return build_party_attachment_preview_url(obj)
        except Exception:
            return self.get_display_url(obj)


class PartyCommitteePublicListSerializer(CustomModelSerializer):
    category_name = serializers.CharField(
        source="category.name", read_only=True, default=""
    )
    publish_at = serializers.DateTimeField(
        format="%Y-%m-%d %H:%M:%S", read_only=True, allow_null=True
    )
    cover = serializers.SerializerMethodField()

    class Meta:
        model = PartyCommitteeItem
        fields = [
            "id",
            "title",
            "summary",
            "category",
            "category_name",
            "link_url",
            "cover",
            "publish_at",
            "weight",
            "show_on_home",
        ]
        read_only_fields = fields

    def get_cover(self, obj):
        return _cover_display_url(obj)


class PartyCommitteePublicDetailSerializer(CustomModelSerializer):
    attachments = serializers.SerializerMethodField()
    category_name = serializers.CharField(
        source="category.name", read_only=True, default=""
    )
    publish_at = serializers.DateTimeField(
        format="%Y-%m-%d %H:%M:%S", read_only=True, allow_null=True
    )
    expire_at = serializers.DateTimeField(
        format="%Y-%m-%d %H:%M:%S", read_only=True, allow_null=True
    )
    content = serializers.SerializerMethodField()
    cover = serializers.SerializerMethodField()

    class Meta:
        model = PartyCommitteeItem
        fields = [
            "id",
            "title",
            "summary",
            "category",
            "category_name",
            "content",
            "link_url",
            "cover",
            "publish_at",
            "expire_at",
            "weight",
            "show_on_home",
            "creator_name",
            "create_datetime",
            "attachments",
        ]
        read_only_fields = fields

    def get_attachments(self, obj):
        qs = download_party_attachments_qs(obj)
        return PartyCommitteeAttachmentSerializer(qs, many=True, context=self.context).data

    def get_content(self, obj):
        engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
        if engine == "minio":
            return _rewrite_minio_urls_in_html(obj.content)
        return obj.content

    def get_cover(self, obj):
        return _cover_display_url(obj)


class PartyCommitteeAdminListSerializer(CustomModelSerializer):
    category_name = serializers.CharField(
        source="category.name", read_only=True, default=""
    )
    publish_at = serializers.DateTimeField(
        format="%Y-%m-%d %H:%M:%S", read_only=True, allow_null=True
    )
    expire_at = serializers.DateTimeField(
        format="%Y-%m-%d %H:%M:%S", read_only=True, allow_null=True
    )
    cover_url = serializers.SerializerMethodField()
    is_expired = serializers.SerializerMethodField()
    display_status = serializers.SerializerMethodField()

    class Meta:
        model = PartyCommitteeItem
        fields = [
            "id",
            "title",
            "summary",
            "category",
            "category_name",
            "status",
            "publish_at",
            "expire_at",
            "is_expired",
            "display_status",
            "weight",
            "show_on_home",
            "link_url",
            "cover",
            "cover_url",
            "scope_type",
            "creator_name",
            "create_datetime",
            "update_datetime",
        ]
        read_only_fields = ["id"]

    def get_cover_url(self, obj):
        return _cover_display_url(obj)

    def get_is_expired(self, obj):
        return _is_item_expired(obj)

    def get_display_status(self, obj):
        return _display_status(obj)


class PartyCommitteeAdminDetailSerializer(PartyCommitteeAdminListSerializer):
    content = serializers.SerializerMethodField()
    attachments = serializers.SerializerMethodField()

    class Meta:
        model = PartyCommitteeItem
        fields = PartyCommitteeAdminListSerializer.Meta.fields + [
            "content",
            "description",
            "attachments",
            "target_user",
            "target_dept",
            "target_role",
        ]
        read_only_fields = ["id"]

    def get_attachments(self, obj):
        qs = download_party_attachments_qs(obj)
        return PartyCommitteeAttachmentSerializer(qs, many=True, context=self.context).data

    def get_content(self, obj):
        engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
        if engine == "minio":
            return _rewrite_minio_urls_in_html(obj.content)
        return obj.content


class PartyCommitteeAdminWriteSerializer(CustomModelSerializer):
    attachments = serializers.ListField(
        child=serializers.DictField(), required=False, allow_empty=True, write_only=True
    )

    class Meta:
        model = PartyCommitteeItem
        fields = "__all__"
        read_only_fields = [
            "id",
            "status",
            "publish_at",
            "creator",
            "modifier",
            "create_datetime",
            "update_datetime",
            "is_deleted",
        ]

    def create(self, validated_data):
        attachments_data = validated_data.pop("attachments", None)
        instance = super().create(validated_data)
        sync_party_download_attachments(
            instance, attachments_data, self.context["request"].user
        )
        return instance

    def update(self, instance, validated_data):
        attachments_data = validated_data.pop("attachments", None)
        instance = super().update(instance, validated_data)
        sync_party_download_attachments(
            instance, attachments_data, self.context["request"].user
        )
        return instance

    def validate_link_url(self, value):
        v = (value or "").strip()
        if v and not (v.startswith("http://") or v.startswith("https://")):
            raise serializers.ValidationError("外链须以 http:// 或 https:// 开头")
        return v

    def validate_cover(self, value):
        v = (value or "").strip()
        if not v:
            return ""
        engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
        if engine == "minio" and v.startswith(("http://", "https://")):
            key = (minio_object_name_from_url(v) or "").strip()
            return key or v
        return v

    def validate(self, attrs):
        initial = self.initial_data or {}
        scope = attrs.get("scope_type")
        if scope == 0 and not (initial.get("target_user") or attrs.get("target_user")):
            raise serializers.ValidationError("指定用户模式下至少选择一个目标用户")
        if scope == 1 and not (initial.get("target_role") or attrs.get("target_role")):
            raise serializers.ValidationError("按角色模式下至少选择一个目标角色")
        if scope == 2 and not (initial.get("target_dept") or attrs.get("target_dept")):
            raise serializers.ValidationError("按部门模式下至少选择一个目标部门")
        if scope == 4:
            has_user = bool(initial.get("target_user") or attrs.get("target_user"))
            has_dept = bool(initial.get("target_dept") or attrs.get("target_dept"))
            if not has_user and not has_dept:
                raise serializers.ValidationError("指定用户+部门模式下至少选择一个目标用户或部门")
        return attrs
