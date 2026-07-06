from django.contrib import admin

from feedback.models import Feedback


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
  list_display = ("id", "title", "feedback_type", "status", "creator", "create_datetime")
  list_filter = ("feedback_type", "status")
  search_fields = ("title", "content")
