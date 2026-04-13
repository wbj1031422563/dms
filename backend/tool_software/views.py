# -*- coding: utf-8 -*-
import logging
import os
import re
import tempfile
import zipfile

import django_filters
from django.http import FileResponse, HttpResponseRedirect
from drf_yasg.utils import swagger_auto_schema
from rest_framework.decorators import action

from dvadmin.utils.json_response import DetailResponse, ErrorResponse, SuccessResponse
from dvadmin.utils.minio_storage import minio_delete, minio_stream_to_path
from dvadmin.utils.soft_delete_viewset import SoftDeleteViewSet
from tool_software.models import ToolSoftware, ToolSoftwareFile
from tool_software.serializers import ToolSoftwareSerializer, ToolSoftwareWriteSerializer

logger = logging.getLogger(__name__)


class _DeletingFileResponse(FileResponse):
    """在响应结束后删除临时 ZIP 文件。"""

    def __init__(self, *args, unlink_path=None, **kwargs):
        self._unlink_path = unlink_path
        super().__init__(*args, **kwargs)

    def close(self):
        super().close()
        p = getattr(self, "_unlink_path", None)
        if p and os.path.isfile(p):
            try:
                os.unlink(p)
            except OSError:
                logger.warning("删除临时 ZIP 失败 path=%s", p)


def _safe_zip_base_name(instance: ToolSoftware) -> str:
    raw = f"{instance.name or 'tool'}_{instance.version or ''}".strip("_")
    safe = re.sub(r"[^\w.\-\u4e00-\u9fff]+", "_", raw).strip("_")
    return (safe[:80] or "tool_attachments")


def _zip_all_attachments_response(instance: ToolSoftware, attachments):
    """
    将多个附件从 MinIO 拉取后打成 ZIP（ZIP_STORED，源已是压缩包时省 CPU）。
    每个对象先落到临时文件再写入 ZIP，控制单进程内存占用。
    """
    fd, zip_path = tempfile.mkstemp(suffix=".zip")
    os.close(fd)
    try:
        used_lower = set()
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
            for tf in attachments:
                arcname = os.path.basename((tf.file_name or f"file_{tf.id}.zip").strip()) or (
                    f"file_{tf.id}.zip"
                )
                lk = arcname.lower()
                if lk in used_lower:
                    stem, ext = os.path.splitext(arcname)
                    arcname = f"{stem}_{tf.id}{ext}"
                    lk = arcname.lower()
                used_lower.add(lk)

                fd_part, part_path = tempfile.mkstemp(suffix=".zip")
                os.close(fd_part)
                try:
                    minio_stream_to_path(tf.file_url, part_path)
                    zf.write(part_path, arcname=arcname)
                finally:
                    if os.path.isfile(part_path):
                        os.unlink(part_path)

        out_fh = open(zip_path, "rb")
        fname = f"{_safe_zip_base_name(instance)}_all.zip"
        return _DeletingFileResponse(
            out_fh,
            as_attachment=True,
            filename=fname,
            unlink_path=zip_path,
        )
    except Exception:
        if os.path.isfile(zip_path):
            try:
                os.unlink(zip_path)
            except OSError:
                pass
        raise


def _purge_tool_software_attachments(tool_ids):
    """
    主表即将软删前：按 tool_id 将未删附件标为逻辑删除并清理 MinIO。
    无 DB 物理外键，须与 ToolSoftware 软删规则配套调用。
    """
    if not tool_ids:
        return
    file_qs = ToolSoftwareFile.objects.filter(tool_id__in=tool_ids)
    for f in file_qs.iterator():
        try:
            minio_delete(f.file_url, ignore_errors=True)
        except Exception:
            logger.exception("清理工具软件附件 MinIO 失败 file_id=%s", f.pk)
    file_qs.update(is_deleted=True)


class ToolSoftwareFilter(django_filters.FilterSet):
    name = django_filters.CharFilter(field_name="name", lookup_expr="icontains")
    version = django_filters.CharFilter(field_name="version", lookup_expr="icontains")
    code = django_filters.CharFilter(field_name="code", lookup_expr="icontains")
    create_datetime = django_filters.DateTimeFromToRangeFilter(field_name="create_datetime")

    class Meta:
        model = ToolSoftware
        fields = ["name", "version", "status", "code"]


class ToolSoftwareViewSet(SoftDeleteViewSet):
    """
    工具软件管理：列表/详情/增删改、多 ZIP 上传至 MinIO 与下载重定向。
    """

    queryset = ToolSoftware.objects.all().prefetch_related("files").order_by("sort", "-id")
    serializer_class = ToolSoftwareSerializer
    create_serializer_class = ToolSoftwareWriteSerializer
    update_serializer_class = ToolSoftwareWriteSerializer
    list_serializer_class = ToolSoftwareSerializer
    retrieve_serializer_class = ToolSoftwareSerializer
    filter_class = ToolSoftwareFilter

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        _purge_tool_software_attachments([instance.pk])
        instance.is_deleted = True
        instance.save()
        return DetailResponse(data=[], msg="删除成功")

    @swagger_auto_schema(operation_summary="批量删除（软删并清理 MinIO 文件）")
    @action(methods=["delete"], detail=False)
    def multiple_delete(self, request, *args, **kwargs):
        keys = request.data.get("keys", None)
        if not keys:
            return ErrorResponse(msg="未获取到keys字段")
        qs = self.filter_queryset(self.get_queryset()).filter(id__in=keys)
        _purge_tool_software_attachments(list(qs.values_list("pk", flat=True)))
        qs.update(is_deleted=True)
        return SuccessResponse(data=[], msg="删除成功")

    @swagger_auto_schema(
        operation_summary=(
            "下载 ZIP：缺省跳转 MinIO 第一个附件；?file_id= 指定单个；"
            "?all=1 打包全部附件为一个 ZIP（仅 1 个附件时仍直链 MinIO）"
        )
    )
    @action(methods=["get"], detail=True)
    def download(self, request, pk=None):
        instance = self.get_object()
        file_id = request.query_params.get("file_id")
        download_all = request.query_params.get("all") in ("1", "true", "yes", "True")

        ordered = instance.files.order_by("sort", "id")
        if download_all and not file_id:
            valid = [f for f in ordered if f.file_url]
            if not valid:
                return ErrorResponse(msg="文件不存在或已删除")
            if len(valid) == 1:
                return HttpResponseRedirect(valid[0].file_url)
            return _zip_all_attachments_response(instance, valid)

        if file_id:
            f = ordered.filter(pk=file_id).first()
        else:
            f = ordered.first()
        if not f or not f.file_url:
            return ErrorResponse(msg="文件不存在或已删除")
        return HttpResponseRedirect(f.file_url)
