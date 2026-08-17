# -*- coding: utf-8 -*-
import re

from django.conf import settings
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from application import dispatch
from dvadmin.utils.content_attachment import build_attachment_display_url
from dvadmin.utils.minio_storage import minio_build_url
from dvadmin.utils.serializers import CustomModelSerializer
from inform_notic.models import (
    Notice,
    NoticeAttachment,
    NoticeAuditLog,
    NoticeCategory,
    NoticeRecipient,
)
from inform_notic.services import (
    build_notice_attachment_preview_url,
    standalone_notice_attachments_qs,
    sync_notice_standalone_attachments,
)


def _rewrite_minio_urls_in_html(html: str) -> str:
    """将富文本中嵌入的旧 MinIO 完整 URL 替换为当前配置下的 URL。"""
    if not html:
        return html
    bucket = settings.MINIO_BUCKET
    current_base = f"{settings.MINIO_URL.rstrip('/')}/{bucket}/"
    pattern = re.compile(r'https?://[^/\s"\']+/' + re.escape(bucket) + r'/')
    return pattern.sub(current_base, html)


class NoticeCategorySerializer(CustomModelSerializer):
    class Meta:
        model = NoticeCategory
        fields = "__all__"
        read_only_fields = ["id"]


class NoticeAttachmentSerializer(CustomModelSerializer):
    """独立下载附件：file_url 为存储键；display_url / preview_url 供前端展示。"""

    display_url = serializers.SerializerMethodField()
    preview_url = serializers.SerializerMethodField()

    class Meta:
        model = NoticeAttachment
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
            return build_notice_attachment_preview_url(obj)
        except Exception:
            return self.get_display_url(obj)


class NoticeListSerializer(CustomModelSerializer):
    """发布端列表（轻量字段）。"""

    category_name = serializers.CharField(
        source="category.name", read_only=True, default=""
    )
    publish_at = serializers.DateTimeField(
        format="%Y-%m-%d %H:%M:%S", read_only=True, allow_null=True
    )

    class Meta:
        model = Notice
        fields = [
            "id",
            "title",
            "notice_type",
            "status",
            "publish_at",
            "scope_type",
            "category",
            "category_name",
            "is_top",
            "creator_name",
            "create_datetime",
        ]
        read_only_fields = ["id"]


class NoticeDetailSerializer(CustomModelSerializer):
    """详情：附件、接收范围、分类名。"""

    attachments = serializers.SerializerMethodField()
    category_name = serializers.CharField(
        source="category.name", read_only=True, default=""
    )
    publish_at = serializers.DateTimeField(
        format="%Y-%m-%d %H:%M:%S", read_only=True, allow_null=True
    )
    content = serializers.SerializerMethodField()

    class Meta:
        model = Notice
        fields = "__all__"
        read_only_fields = ["id"]

    def get_attachments(self, obj):
        qs = standalone_notice_attachments_qs(obj)
        return NoticeAttachmentSerializer(
            qs, many=True, context=self.context
        ).data

    def get_content(self, obj):
        engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
        if engine == "minio":
            return _rewrite_minio_urls_in_html(obj.content)
        return obj.content


class NoticeCreateUpdateSerializer(CustomModelSerializer):
    """创建 / 编辑草稿（状态与发布时间由发布动作写入）。"""

    attachments = serializers.ListField(
        child=serializers.DictField(), required=False, allow_empty=True, write_only=True
    )

    class Meta:
        model = Notice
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
        sync_notice_standalone_attachments(
            instance, attachments_data, self.context["request"].user
        )
        return instance

    def update(self, instance, validated_data):
        attachments_data = validated_data.pop("attachments", None)
        instance = super().update(instance, validated_data)
        sync_notice_standalone_attachments(
            instance, attachments_data, self.context["request"].user
        )
        return instance

    def validate(self, attrs):
        initial = self.initial_data or {}
        scope = attrs.get("scope_type")
        if scope == 0 and not (initial.get("target_user") or attrs.get("target_user")):
            raise ValidationError("指定用户模式下至少选择一个目标用户")
        if scope == 1 and not (initial.get("target_role") or attrs.get("target_role")):
            raise ValidationError("按角色模式下至少选择一个目标角色")
        if scope == 2 and not (initial.get("target_dept") or attrs.get("target_dept")):
            raise ValidationError("按部门模式下至少选择一个目标部门")
        if scope == 4:
            has_user = bool(initial.get("target_user") or attrs.get("target_user"))
            has_dept = bool(initial.get("target_dept") or attrs.get("target_dept"))
            if not has_user and not has_dept:
                raise ValidationError("指定用户+部门模式下至少选择一个目标用户或部门")
        return attrs


class InboxListSerializer(CustomModelSerializer):
    """收件箱列表：展平关联通知的展示字段。"""

    notice_title = serializers.CharField(source="notice.title", read_only=True)
    notice_type = serializers.CharField(source="notice.notice_type", read_only=True)
    notice_creator_name = serializers.SerializerMethodField(read_only=True)
    publish_at = serializers.DateTimeField(
        source="notice.publish_at",
        read_only=True,
        allow_null=True,
        format="%Y-%m-%d %H:%M:%S",
    )

    def get_notice_creator_name(self, obj):
        notice = getattr(obj, "notice", None)
        if not notice:
            return ""
        user = getattr(notice, "creator", None)
        if user is None:
            return ""
        return getattr(user, "name", None) or getattr(user, "username", None) or ""

    class Meta:
        model = NoticeRecipient
        fields = [
            "id",
            "notice",
            "notice_title",
            "notice_type",
            "notice_creator_name",
            "publish_at",
            "read_status",
            "read_at",
        ]
        read_only_fields = ["id"]


class NoticeAuditLogSerializer(CustomModelSerializer):
    notice_title = serializers.CharField(source="notice.title", read_only=True)
    operator_name = serializers.SerializerMethodField()

    class Meta:
        model = NoticeAuditLog
        fields = [
            "id",
            "description",
            "creator",
            "modifier",
            "dept_belong_id",
            "update_datetime",
            "create_datetime",
            "notice",
            "notice_title",
            "action",
            "operator",
            "operator_name",
            "detail",
        ]
        read_only_fields = ["id"]

    def get_operator_name(self, obj):
        if not obj.operator_id:
            return None
        op = obj.operator
        return getattr(op, "name", None) or getattr(op, "username", None)
