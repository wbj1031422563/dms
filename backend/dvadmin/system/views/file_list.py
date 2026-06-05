import hashlib
import logging
import mimetypes
import os

import django_filters
from django.conf import settings
from django.db import connection
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated

from application import dispatch
from dvadmin.system.models import FileList
from dvadmin.utils.json_response import DetailResponse, SuccessResponse, ErrorResponse
from dvadmin.utils.serializers import CustomModelSerializer
from dvadmin.utils.viewset import CustomModelViewSet

logger = logging.getLogger(__name__)


class FileSerializer(CustomModelSerializer):
    url = serializers.SerializerMethodField(read_only=True)

    def get_url(self, instance):
        if instance.engine == 'minio' and instance.file_url:
            from dvadmin.utils.minio_storage import minio_build_url
            return minio_build_url(instance.file_url)
        if self.request.query_params.get('prefix'):
            if settings.ENVIRONMENT in ['local']:
                prefix = 'http://127.0.0.1:8000'
            elif settings.ENVIRONMENT in ['test']:
                prefix = 'http://{host}/api'.format(host=self.request.get_host())
            else:
                prefix = 'https://{host}/api'.format(host=self.request.get_host())
            if instance.file_url:
                return instance.file_url if instance.file_url.startswith('http') else f"{prefix}/{instance.file_url}"
            return (f'{prefix}/media/{str(instance.url)}')
        return instance.file_url or (f'media/{str(instance.url)}')

    class Meta:
        model = FileList
        fields = "__all__"

    def create(self, validated_data):
        file_engine = getattr(settings, 'FILE_ENGINE', None) or dispatch.get_system_config_values("file_storage.file_engine") or 'local'
        file_backup = dispatch.get_system_config_values("file_storage.file_backup")
        file = self.initial_data.get('file')
        file_size = file.size
        validated_data['name'] = str(file)
        validated_data['size'] = file_size
        md5 = hashlib.md5()
        for chunk in file.chunks():
            md5.update(chunk)
        validated_data['md5sum'] = md5.hexdigest()
        validated_data['engine'] = file_engine
        validated_data['mime_type'] = file.content_type
        ft = {'image':0,'video':1,'audio':2}.get(file.content_type.split('/')[0], None)
        validated_data['file_type'] = 3 if ft is None else ft
        if file_backup:
            validated_data['url'] = file
        if file_engine == 'oss':
            from dvadmin.utils.aliyunoss import ali_oss_upload
            file_path = ali_oss_upload(file, file_name=validated_data['name'])
            if file_path:
                validated_data['file_url'] = file_path
            else:
                raise ValueError("上传失败")
        elif file_engine == 'cos':
            from dvadmin.utils.tencentcos import tencent_cos_upload
            file_path = tencent_cos_upload(file, file_name=validated_data['name'])
            if file_path:
                validated_data['file_url'] = file_path
            else:
                raise ValueError("上传失败")
        elif file_engine == 'minio':
            from dvadmin.utils.minio_storage import minio_upload
            file_path = minio_upload(file, file_name=validated_data['name'])
            if file_path:
                validated_data['file_url'] = file_path
            else:
                raise ValueError("上传失败")
        else:
            validated_data['url'] = file
        # 审计字段
        try:
            request_user = self.request.user
            validated_data['dept_belong_id'] = request_user.dept.id
            validated_data['creator'] = request_user.id
            validated_data['modifier'] = request_user.id
        except:
            pass
        return super().create(validated_data)


class FileAllSerializer(CustomModelSerializer):
    
    class Meta:
        model = FileList
        fields = ['id', 'name']


class FileFilter(django_filters.FilterSet):
    name = django_filters.CharFilter(field_name="name", lookup_expr="icontains", help_text="文件名")
    mime_type = django_filters.CharFilter(field_name="mime_type", lookup_expr="icontains", help_text="文件类型")

    class Meta:
        model = FileList
        fields = ['name', 'mime_type', 'upload_method', 'file_type']


def _delete_storage_file(instance):
    """根据存储引擎删除实际文件"""
    engine = getattr(instance, 'engine', 'local')
    if engine == 'minio' and instance.file_url:
        from dvadmin.utils.minio_storage import minio_delete
        minio_delete(instance.file_url, ignore_errors=False)
    elif engine == 'oss' and instance.file_url:
        from dvadmin.utils.aliyunoss import ali_oss_delete
        ali_oss_delete(instance.file_url)
    elif engine == 'cos' and instance.file_url:
        from dvadmin.utils.tencentcos import tencent_cos_delete
        tencent_cos_delete(instance.file_url)

    if instance.url:
        file_path = os.path.join(settings.MEDIA_ROOT, str(instance.url))
        if os.path.isfile(file_path):
            os.remove(file_path)


class FileViewSet(CustomModelViewSet):
    """
    文件管理接口
    list:查询
    create:新增
    update:修改
    retrieve:单例
    destroy:删除
    """
    queryset = FileList.objects.all()
    serializer_class = FileSerializer
    filter_class = FileFilter
    permission_classes = [IsAuthenticated]

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        try:
            _delete_storage_file(instance)
        except Exception as e:
            logger.exception("删除存储文件失败")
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
                _delete_storage_file(instance)
        except Exception as e:
            logger.exception("批量删除存储文件失败")
            return ErrorResponse(msg=f"删除文件失败: {e}")
        instances.delete()
        return SuccessResponse(data=[], msg="删除成功")

    @action(methods=['GET'], detail=False)
    def get_all(self, request):
        data1 = self.get_serializer(self.get_queryset(), many=True).data
        data2 = []
        if dispatch.is_tenants_mode():
            from django_tenants.utils import schema_context
            with schema_context('public'):
                data2 = self.get_serializer(FileList.objects.all(), many=True).data
        return DetailResponse(data=data2+data1)

    def list(self, request, *args, **kwargs):
        if self.request.query_params.get('system', 'False') == 'True' and dispatch.is_tenants_mode():
            from django_tenants.utils import schema_context
            with schema_context('public'):
                return super().list(request, *args, **kwargs)
        return super().list(request, *args, **kwargs)
