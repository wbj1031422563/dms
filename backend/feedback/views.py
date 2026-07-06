# -*- coding: utf-8 -*-
import hashlib
import os
import time

import django_filters
from django.core.files.storage import default_storage
from django.utils import timezone
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated

from application import dispatch, settings
from dvadmin.utils.json_response import DetailResponse, ErrorResponse
from dvadmin.utils.minio_storage import minio_build_url, minio_upload
from dvadmin.utils.soft_delete_viewset import SoftDeleteViewSet
from feedback.models import Feedback
from feedback.serializers import (
  FeedbackManageSerializer,
  FeedbackSerializer,
  FeedbackSubmitSerializer,
)


class FeedbackFilter(django_filters.FilterSet):
  title = django_filters.CharFilter(field_name="title", lookup_expr="icontains")
  feedback_type = django_filters.CharFilter(field_name="feedback_type")
  status = django_filters.CharFilter(field_name="status")
  create_datetime = django_filters.DateTimeFromToRangeFilter(field_name="create_datetime")

  class Meta:
    model = Feedback
    fields = ["feedback_type", "status"]


class FeedbackViewSet(SoftDeleteViewSet):
  """问题反馈：用户提交 / 我的反馈 / 管理端处理。"""

  queryset = Feedback.objects.all().select_related("creator", "handler").order_by("-create_datetime")
  serializer_class = FeedbackSerializer
  create_serializer_class = FeedbackSubmitSerializer
  update_serializer_class = FeedbackManageSerializer
  filter_class = FeedbackFilter
  search_fields = ["title", "content"]

  @action(detail=False, methods=["post"], url_path="submit", permission_classes=[IsAuthenticated])
  def submit(self, request):
    serializer = FeedbackSubmitSerializer(data=request.data, request=request)
    serializer.is_valid(raise_exception=True)
    instance = serializer.save()
    return DetailResponse(data=FeedbackSerializer(instance, request=request).data, msg="反馈已提交")

  @action(detail=False, methods=["get"], url_path="my", permission_classes=[IsAuthenticated])
  def my_list(self, request):
    qs = self.queryset.filter(creator_id=request.user.id)
    page = self.paginate_queryset(qs)
    if page is not None:
      serializer = FeedbackSerializer(page, many=True, request=request)
      return self.get_paginated_response(serializer.data)
    serializer = FeedbackSerializer(qs, many=True, request=request)
    return DetailResponse(data=serializer.data)

  @action(detail=False, methods=["post"], url_path="upload_attachment", permission_classes=[IsAuthenticated])
  def upload_attachment(self, request):
    file_obj = request.FILES.get("file")
    if not file_obj:
      return ErrorResponse(msg="请选择文件")
    if file_obj.size > 10 * 1024 * 1024:
      return ErrorResponse(msg="单个附件不能超过 10MB")
    ext = os.path.splitext(file_obj.name)[1] or ".png"
    name = hashlib.md5((file_obj.name + str(time.time())).encode()).hexdigest()[:16] + ext
    file_engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
    try:
      if file_engine == "oss":
        from dvadmin.utils.aliyunoss import ali_oss_upload
        file_url = ali_oss_upload(file_obj, file_name=name)
      elif file_engine == "cos":
        from dvadmin.utils.tencentcos import tencent_cos_upload
        file_url = tencent_cos_upload(file_obj, file_name=name)
      elif file_engine == "minio":
        file_url = minio_upload(file_obj, file_name=name)
      else:
        path = default_storage.save(f"feedback/{name}", file_obj)
        file_url = f"{settings.MEDIA_URL}{path}".replace("//", "/")
    except Exception:
      return ErrorResponse(msg="附件上传失败")
    display_url = minio_build_url(file_url) if file_engine == "minio" else file_url
    return DetailResponse(
      data={
        "url": file_url,
        "display_url": display_url,
        "name": file_obj.name,
      }
    )

  @action(detail=True, methods=["post"], url_path="resolve")
  def resolve(self, request, pk=None):
    instance = self.get_object()
    instance.status = Feedback.STATUS_RESOLVED
    instance.reply = request.data.get("reply", instance.reply)
    instance.handler = request.user
    instance.resolved_at = timezone.now()
    instance.save()
    return DetailResponse(data=FeedbackSerializer(instance, request=request).data, msg="已标记为已解决")
