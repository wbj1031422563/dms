# -*- coding: utf-8 -*-
import re

from django.conf import settings
from rest_framework import serializers

from application import dispatch
from dvadmin.utils.minio_storage import minio_build_url
from dvadmin.utils.serializers import CustomModelSerializer
from inform_notic.models import (
    Notice,
    NoticeAttachment,
    NoticeAuditLog,
    NoticeCategory,
    NoticeRecipient,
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
    """附件 URL：MinIO 存对象键时拼完整访问地址。"""

    file_url = serializers.SerializerMethodField()

    class Meta:
        model = NoticeAttachment
        fields = ["id", "file_name", "file_url", "file_size"]
        read_only_fields = ["id"]

    def get_file_url(self, obj):
        if not obj.file_url:
            return None
        engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
        if engine == "minio":
            return minio_build_url(obj.file_url)
        return obj.file_url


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

    attachments = NoticeAttachmentSerializer(many=True, read_only=True)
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

    def get_content(self, obj):
        engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
        if engine == "minio":
            return _rewrite_minio_urls_in_html(obj.content)
        return obj.content


class NoticeCreateUpdateSerializer(CustomModelSerializer):
    """创建 / 编辑草稿（状态与发布时间由发布动作写入）。"""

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
