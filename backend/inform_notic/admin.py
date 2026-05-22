from django.contrib import admin

from inform_notic.models import (
    Notice,
    NoticeAttachment,
    NoticeAuditLog,
    NoticeCategory,
    NoticeRecipient,
)


@admin.register(NoticeCategory)
class NoticeCategoryAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "code", "sort", "create_datetime")


@admin.register(Notice)
class NoticeAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "title",
        "notice_type",
        "status",
        "scope_type",
        "publish_at",
        "create_datetime",
    )
    list_filter = ("notice_type", "status", "scope_type")


@admin.register(NoticeRecipient)
class NoticeRecipientAdmin(admin.ModelAdmin):
    list_display = ("id", "notice", "recipient", "read_status", "push_status")


@admin.register(NoticeAttachment)
class NoticeAttachmentAdmin(admin.ModelAdmin):
    list_display = ("id", "notice", "file_name", "file_url")


@admin.register(NoticeAuditLog)
class NoticeAuditLogAdmin(admin.ModelAdmin):
    list_display = ("id", "notice", "action", "operator", "create_datetime")
