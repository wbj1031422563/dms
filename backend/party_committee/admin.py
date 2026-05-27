from django.contrib import admin

from party_committee.models import (
    PartyCommitteeAttachment,
    PartyCommitteeCategory,
    PartyCommitteeItem,
)


@admin.register(PartyCommitteeCategory)
class PartyCommitteeCategoryAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "code", "sort", "create_datetime")


@admin.register(PartyCommitteeAttachment)
class PartyCommitteeAttachmentAdmin(admin.ModelAdmin):
    list_display = ("id", "item", "file_name", "file_url", "create_datetime")
    list_filter = ("is_deleted",)
    search_fields = ("file_name", "file_url")


@admin.register(PartyCommitteeItem)
class PartyCommitteeItemAdmin(admin.ModelAdmin):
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
