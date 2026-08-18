# -*- coding: utf-8 -*-
import hashlib
import json
import logging
import zipfile

from django.conf import settings
from django.db.models import Max
from rest_framework import serializers

from dvadmin.utils.minio_storage import minio_build_url, minio_delete
from dvadmin.utils.serializers import CustomModelSerializer
from tool_software.models import ToolSoftware, ToolSoftwareFile

logger = logging.getLogger(__name__)

ALLOWED_CONTENT_TYPES = frozenset(
    {
        "application/zip",
        "application/x-zip-compressed",
        "multipart/x-zip",
        "application/octet-stream",
        "application/x-iso9660-image",
        "application/x-raw-disk-image",
        "application/x-7z-compressed",
        "application/x-rar-compressed",
        "application/vnd.rar",
        "application/x-tar",
        "application/gzip",
        "application/x-gzip",
        "application/x-bzip2",
        "application/x-xz",
        "application/x-compressed",
    }
)

ALLOWED_EXTENSIONS = frozenset(
    {".zip", ".iso", ".7z", ".rar", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".tar.gz", ".tar.bz2", ".tar.xz", ".img"}
)

DEFAULT_MAX_ZIP_BYTES = 1024 * 1024 * 1024
DEFAULT_MAX_ZIP_COUNT = 20


def _max_zip_bytes():
    return getattr(settings, "TOOL_SOFTWARE_MAX_ZIP_BYTES", DEFAULT_MAX_ZIP_BYTES)


def _max_zip_count():
    return getattr(settings, "TOOL_SOFTWARE_MAX_ZIP_COUNT", DEFAULT_MAX_ZIP_COUNT)


def _match_allowed_ext(name: str) -> bool:
    lower = name.lower()
    return any(lower.endswith(ext) for ext in ALLOWED_EXTENSIONS)


def validate_file_upload(file):
    """校验扩展名、Content-Type、大小；ZIP 文件额外校验可读性与加密条目。"""
    if not file:
        raise serializers.ValidationError("未提供文件")
    name = getattr(file, "name", "") or ""
    if not _match_allowed_ext(name):
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise serializers.ValidationError(f"不支持的文件类型，允许：{allowed}")
    ct = (getattr(file, "content_type", None) or "").lower()
    if ct and ct not in ALLOWED_CONTENT_TYPES:
        raise serializers.ValidationError(
            f"不支持的 Content-Type：{ct}"
        )
    size = getattr(file, "size", None)
    if size is not None and size > _max_zip_bytes():
        raise serializers.ValidationError(
            f"文件过大，单文件不超过 {_max_zip_bytes() // (1024 * 1024)} MB"
        )

    if name.lower().endswith(".zip"):
        if hasattr(file, "seek"):
            file.seek(0)
        try:
            zf = zipfile.ZipFile(file, "r")
        except zipfile.BadZipFile as e:
            raise serializers.ValidationError(f"无效的 ZIP 文件：{e}") from e
        try:
            for info in zf.infolist():
                if info.flag_bits & 0x1:
                    raise serializers.ValidationError("不支持加密 ZIP 压缩包")
            bad = zf.testzip()
            if bad:
                raise serializers.ValidationError(f"ZIP 已损坏，问题条目：{bad}")
        finally:
            zf.close()
        if hasattr(file, "seek"):
            file.seek(0)


def _md5_and_size(file):
    md5 = hashlib.md5()
    total = 0
    for chunk in file.chunks():
        md5.update(chunk)
        total += len(chunk)
    if hasattr(file, "seek"):
        file.seek(0)
    return md5.hexdigest(), total


def _coerce_id_list(seq):
    out = []
    for x in seq:
        try:
            out.append(int(x))
        except (TypeError, ValueError):
            pass
    return out


def _parse_removed_file_ids(request):
    if not request:
        return []
    raw = request.data.get("removed_file_ids")
    if raw is None or raw == "" or raw == "[]":
        return []
    if isinstance(raw, list):
        return _coerce_id_list(raw)
    if isinstance(raw, str):
        raw = raw.strip()
        try:
            arr = json.loads(raw)
            if isinstance(arr, list):
                return _coerce_id_list(arr)
        except json.JSONDecodeError:
            pass
        return _coerce_id_list(x for x in raw.split(",") if x.strip())
    return []


class ToolSoftwareFileSerializer(serializers.ModelSerializer):
    file_url = serializers.SerializerMethodField(read_only=True)
    download_url = serializers.SerializerMethodField(read_only=True)

    def _full_url(self, obj: ToolSoftwareFile):
        return minio_build_url(obj.file_url) if obj.file_url else None

    def get_file_url(self, obj: ToolSoftwareFile):
        return self._full_url(obj)

    def get_download_url(self, obj: ToolSoftwareFile):
        return self._full_url(obj)

    class Meta:
        model = ToolSoftwareFile
        fields = [
            "id",
            "file_url",
            "file_name",
            "file_size",
            "file_md5",
            "sort",
            "download_url",
        ]
        read_only_fields = fields


class ToolSoftwareSerializer(CustomModelSerializer):
    """列表 / 详情：嵌套附件列表；download_url 为排序第一的附件直链。"""

    files = ToolSoftwareFileSerializer(many=True, read_only=True)
    download_url = serializers.SerializerMethodField(read_only=True)

    def get_download_url(self, obj: ToolSoftware):
        cache = getattr(obj, "_prefetched_objects_cache", None)
        if cache and "files" in cache:
            fl = cache["files"]
            if fl:
                return minio_build_url(fl[0].file_url)
            return None
        f = obj.files.order_by("sort", "id").first()
        return minio_build_url(f.file_url) if f and f.file_url else None

    class Meta:
        model = ToolSoftware
        fields = "__all__"
        read_only_fields = ["id"]


class ToolSoftwareWriteSerializer(ToolSoftwareSerializer):
    """创建 / 更新：multipart 中重复字段 zip_files 可传多个 ZIP；removed_file_ids 为 JSON 数组字符串。"""

    class Meta(ToolSoftwareSerializer.Meta):
        read_only_fields = ["id", "files"]

    def validate_code(self, value):
        if value is None:
            raise serializers.ValidationError("业务编码不能为空")
        s = str(value).strip()
        if not s:
            raise serializers.ValidationError("业务编码不能为空")
        return s

    def _create_tool_file(self, instance: ToolSoftware, zip_file, sort_order: int):
        validate_file_upload(zip_file)
        file_md5, file_size = _md5_and_size(zip_file)
        display_name = zip_file.name or "tool.zip"

        from dvadmin.utils.minio_storage import minio_upload

        path = minio_upload(zip_file, file_name=display_name)
        if not path:
            raise serializers.ValidationError({"zip_files": "上传至 MinIO 失败"})
        ToolSoftwareFile.objects.create(
            tool=instance,
            file_url=path,
            file_name=display_name,
            file_size=file_size,
            file_md5=file_md5,
            sort=sort_order,
        )

    def create(self, validated_data):
        request = self.context.get("request")
        zip_files = list(request.FILES.getlist("zip_files")) if request else []
        chunked = request.data.get("chunked_upload") if request else None
        max_c = _max_zip_count()
        if len(zip_files) > max_c:
            raise serializers.ValidationError(
                {"zip_files": f"单次最多上传 {max_c} 个 ZIP"}
            )
        if not zip_files and not chunked:
            raise serializers.ValidationError(
                {"zip_files": "创建时请至少上传一个 ZIP 文件"}
            )
        instance = super().create(validated_data)
        for idx, zf in enumerate(zip_files):
            self._create_tool_file(instance, zf, idx)
        return instance
    

    def update(self, instance, validated_data):
        request = self.context.get("request")
        removed_ids = _parse_removed_file_ids(request)
        if removed_ids:
            qs = instance.files.filter(pk__in=removed_ids)
            for f in qs:
                try:
                    minio_delete(f.file_url, ignore_errors=True)
                except Exception:
                    logger.exception("删除附件 MinIO 文件失败 id=%s", f.pk)
            qs.update(is_deleted=True)

        zip_files = list(request.FILES.getlist("zip_files")) if request else []
        max_c = _max_zip_count()
        if len(zip_files) > max_c:
            raise serializers.ValidationError(
                {"zip_files": f"单次最多上传 {max_c} 个 ZIP"}
            )

        instance = super().update(instance, validated_data)
        if zip_files:
            agg = instance.files.aggregate(m=Max("sort"))
            base = agg["m"]
            if base is None:
                base = -1
            for idx, zf in enumerate(zip_files):
                self._create_tool_file(instance, zf, base + 1 + idx)
        return instance
