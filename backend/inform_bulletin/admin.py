from django.contrib import admin

from inform_bulletin.models import (
    BulletinAttachment,
    BulletinCategory,
    BulletinItem,
)


@admin.register(BulletinCategory)
class BulletinCategoryAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "code", "sort", "create_datetime")


@admin.register(BulletinAttachment)
class BulletinAttachmentAdmin(admin.ModelAdmin):
    list_display = ("id", "bulletin", "file_name", "file_url", "create_datetime")
    list_filter = ("is_deleted",)
    search_fields = ("file_name", "file_url")


@admin.register(BulletinItem)
class BulletinItemAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "title",
        "category",
        "status",
        "publish_at",
        "show_on_home",
        "create_datetime",
    )
    list_filter = ("status", "show_on_home")
