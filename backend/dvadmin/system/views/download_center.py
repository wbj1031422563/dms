import logging
import os

from rest_framework import serializers
from django.conf import settings
from django_filters.rest_framework import FilterSet, CharFilter
from rest_framework.decorators import action

from application import dispatch
from dvadmin.utils.serializers import CustomModelSerializer
from dvadmin.utils.viewset import CustomModelViewSet
from dvadmin.utils.json_response import DetailResponse, SuccessResponse, ErrorResponse
from dvadmin.system.models import DownloadCenter

logger = logging.getLogger(__name__)


class DownloadCenterSerializer(CustomModelSerializer):
    url = serializers.SerializerMethodField(read_only=True)

    def get_url(self, instance):
        if instance.file_url:
            file_engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
            if file_engine == "minio":
                from dvadmin.utils.minio_storage import minio_build_url
                return minio_build_url(instance.file_url)
            return instance.file_url
        if self.request.query_params.get('prefix'):
            if settings.ENVIRONMENT in ['local']:
                prefix = 'http://127.0.0.1:8000'
            elif settings.ENVIRONMENT in ['test']:
                prefix = 'http://{host}/api'.format(host=self.request.get_host())
            else:
                prefix = 'https://{host}/api'.format(host=self.request.get_host())
            return (f'{prefix}/media/{str(instance.url)}')
        return f'media/{str(instance.url)}'

    class Meta:
        model = DownloadCenter
        fields = "__all__"
        read_only_fields = ["id"]


class DownloadCenterFilterSet(FilterSet):
    task_name = CharFilter(field_name='task_name', lookup_expr='icontains')
    file_name = CharFilter(field_name='file_name', lookup_expr='icontains')

    class Meta:
        model = DownloadCenter
        fields = ['task_status', 'task_name', 'file_name']


def _delete_download_file(instance):
    """删除下载中心的实际文件（本地 MEDIA 或 MinIO，与 async_export_data 写入方式一致）"""
    file_engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
    if instance.file_url:
        if file_engine == "minio":
            from dvadmin.utils.minio_storage import minio_delete

            minio_delete(instance.file_url, ignore_errors=False)
    if instance.url:
        file_path = os.path.join(settings.MEDIA_ROOT, str(instance.url))
        if os.path.isfile(file_path):
            os.remove(file_path)


class DownloadCenterViewSet(CustomModelViewSet):
    queryset = DownloadCenter.objects.all()
    serializer_class = DownloadCenterSerializer
    filter_class = DownloadCenterFilterSet
    permission_classes = []
    extra_filter_class = []

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return self.queryset.model.objects.none()

        if self.request.user.is_superuser:
            return super().get_queryset()
        return super().get_queryset().filter(creator=self.request.user)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        try:
            _delete_download_file(instance)
        except Exception as e:
            logger.exception("删除下载中心文件失败")
            return ErrorResponse(msg=f"删除文件失败: {e}")
        instance.delete()
        return DetailResponse(data=[], msg="删除成功")

    @action(methods=['delete'], detail=False)
    def multiple_delete(self, request, *args, **kwargs):
        keys = request.data.get('keys', None) or request.data.get('ids', None)
        if not keys:
            return ErrorResponse(msg="未获取到keys字段")

        if isinstance(keys, str):
            keys = [key.strip() for key in keys.split(",") if key.strip()]

        instances = self.get_queryset().filter(id__in=keys)
        try:
            for instance in instances:
                _delete_download_file(instance)
        except Exception as e:
            logger.exception("批量删除下载中心文件失败")
            return ErrorResponse(msg=f"删除文件失败: {e}")
        instances.delete()
        return SuccessResponse(data=[], msg="删除成功")
