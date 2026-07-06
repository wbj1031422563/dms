# -*- coding: utf-8 -*-
from django.utils import timezone
from rest_framework import serializers

from dvadmin.system.models import Users
from dvadmin.utils.content_attachment import build_attachment_display_url
from dvadmin.utils.serializers import CustomModelSerializer
from feedback.models import Feedback


def enrich_feedback_attachments(attachments):
  if not attachments:
    return []
  result = []
  for att in attachments:
    if not isinstance(att, dict):
      continue
    url = (att.get("url") or "").strip()
    display_url = (att.get("display_url") or "").strip() or build_attachment_display_url(url)
    result.append({**att, "display_url": display_url})
  return result


class FeedbackSerializer(CustomModelSerializer):
  handler_name = serializers.SerializerMethodField(read_only=True)
  feedback_type_label = serializers.CharField(source="get_feedback_type_display", read_only=True)
  status_label = serializers.CharField(source="get_status_display", read_only=True)

  class Meta:
    model = Feedback
    fields = [
      "id",
      "feedback_type",
      "feedback_type_label",
      "title",
      "content",
      "page_url",
      "browser_info",
      "attachments",
      "status",
      "status_label",
      "handler",
      "handler_name",
      "reply",
      "resolved_at",
      "creator",
      "creator_name",
      "dept_belong_id",
      "create_datetime",
      "update_datetime",
    ]
    read_only_fields = [
      "id",
      "creator",
      "creator_name",
      "create_datetime",
      "update_datetime",
      "resolved_at",
    ]

  def get_handler_name(self, obj):
    if not obj.handler_id:
      return None
    return Users.objects.filter(id=obj.handler_id).values_list("name", flat=True).first()

  def to_representation(self, instance):
    data = super().to_representation(instance)
    data["attachments"] = enrich_feedback_attachments(data.get("attachments"))
    return data


class FeedbackSubmitSerializer(CustomModelSerializer):
  class Meta:
    model = Feedback
    fields = [
      "feedback_type",
      "title",
      "content",
      "page_url",
      "browser_info",
      "attachments",
    ]

  def create(self, validated_data):
    validated_data["status"] = Feedback.STATUS_PENDING
    if self.request and str(self.request.user) != "AnonymousUser":
      validated_data["creator"] = self.request.user
      validated_data["modifier"] = str(self.request.user.id)
      if validated_data.get("dept_belong_id") is None:
        validated_data["dept_belong_id"] = getattr(self.request.user, "dept_id", None)
    return super().create(validated_data)


class FeedbackManageSerializer(CustomModelSerializer):
  class Meta:
    model = Feedback
    fields = [
      "id",
      "feedback_type",
      "title",
      "content",
      "page_url",
      "browser_info",
      "attachments",
      "status",
      "handler",
      "reply",
      "resolved_at",
    ]
    read_only_fields = ["id", "resolved_at"]

  def to_representation(self, instance):
    data = super().to_representation(instance)
    data["attachments"] = enrich_feedback_attachments(data.get("attachments"))
    return data

  def update(self, instance, validated_data):
    new_status = validated_data.get("status", instance.status)
    if new_status in (Feedback.STATUS_RESOLVED, Feedback.STATUS_CLOSED):
      if instance.status not in (Feedback.STATUS_RESOLVED, Feedback.STATUS_CLOSED):
        validated_data["resolved_at"] = timezone.now()
    elif new_status in (Feedback.STATUS_PENDING, Feedback.STATUS_PROCESSING):
      validated_data["resolved_at"] = None
    if self.request and validated_data.get("handler") is None:
      if new_status == Feedback.STATUS_PROCESSING and instance.handler_id is None:
        validated_data["handler"] = self.request.user
    return super().update(instance, validated_data)
