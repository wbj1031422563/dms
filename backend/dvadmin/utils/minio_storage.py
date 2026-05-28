# -*- coding: utf-8 -*-

import json
import mimetypes
import os
import shutil
import uuid
from io import BytesIO

from django.conf import settings
from minio import Minio
from rest_framework.exceptions import ValidationError

PUBLIC_READ_POLICY_TEMPLATE = {
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Principal": {"AWS": ["*"]},
            "Action": ["s3:GetObject"],
            "Resource": ["arn:aws:s3:::{bucket}/*"],
        }
    ],
}


def _get_minio_client():
    return Minio(
        endpoint=settings.MINIO_ENDPOINT,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        secure=settings.MINIO_SECURE,
    )


def _ensure_bucket(client: Minio, bucket: str):
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)
        policy = json.loads(
            json.dumps(PUBLIC_READ_POLICY_TEMPLATE).replace("{bucket}", bucket)
        )
        client.set_bucket_policy(bucket, json.dumps(policy))


def _normalize_path_prefix():
    path_prefix = getattr(settings, "MINIO_PATH", "media/")
    if not path_prefix.endswith("/"):
        path_prefix += "/"
    if path_prefix.startswith("/"):
        path_prefix = path_prefix[1:]
    return path_prefix


def _guess_content_type(file_name: str) -> str:
    ct, _ = mimetypes.guess_type(file_name)
    return ct or "application/octet-stream"


def minio_upload(file, file_name):
    """
    上传文件到 MinIO，返回对象键（object key）。
    数据库只存对象键，读取时由 minio_build_url() 动态拼接完整 URL，
    避免 IP / 域名变更导致历史数据不可访问。
    """
    path_prefix = _normalize_path_prefix()
    safe_name = os.path.basename((file_name or "").strip()) or "file"
    object_name = f"{path_prefix}attachments/{uuid.uuid4().hex}/{safe_name}"
    bucket = settings.MINIO_BUCKET

    client = _get_minio_client()
    _ensure_bucket(client, bucket)

    content_type = _guess_content_type(file_name)

    if hasattr(file, "seek") and hasattr(file, "size"):
        file.seek(0)
        if file.size == 0:
            raise ValidationError("请上传文件")
        client.put_object(
            bucket_name=bucket,
            object_name=object_name,
            data=file,
            length=file.size,
            content_type=content_type,
        )
    else:
        file_read = file if isinstance(file, bytes) else (
            file.read() if hasattr(file, "read") else file
        )
        if not file_read:
            raise ValidationError("请上传文件")
        if not isinstance(file_read, bytes):
            file_read = file_read.encode()
        data = BytesIO(file_read)
        client.put_object(
            bucket_name=bucket,
            object_name=object_name,
            data=data,
            length=len(file_read),
            content_type=content_type,
        )

    return object_name


# ---------------------------------------------------------------------------
#  分片上传 (S3 Multipart Upload)
# ---------------------------------------------------------------------------

def minio_multipart_object_name(file_name: str) -> str:
    """生成唯一的对象名，与 minio_upload 保持相同路径规则。"""
    path_prefix = _normalize_path_prefix()
    safe_name = os.path.basename((file_name or "").strip()) or "file"
    return f"{path_prefix}attachments/{uuid.uuid4().hex}/{safe_name}"


def minio_create_multipart_upload(object_name: str,
                                  content_type: str = "application/octet-stream") -> str:
    """创建分片上传任务，返回 upload_id。"""
    bucket = settings.MINIO_BUCKET
    client = _get_minio_client()
    _ensure_bucket(client, bucket)
    return client._create_multipart_upload(
        bucket, object_name, {"Content-Type": content_type},
    )


def minio_presign_upload_part(object_name: str, upload_id: str,
                              part_number: int, expires_secs: int = 3600) -> str:
    """为指定分片生成预签名 PUT URL（前端直传 MinIO）。"""
    from datetime import timedelta
    bucket = settings.MINIO_BUCKET
    client = _get_minio_client()
    return client.get_presigned_url(
        "PUT", bucket, object_name,
        expires=timedelta(seconds=expires_secs),
        extra_query_params={
            "uploadId": upload_id,
            "partNumber": str(part_number),
        },
    )


def minio_complete_multipart_upload(object_name: str, upload_id: str,
                                    parts: list) -> str:
    """
    完成分片上传。
    parts: [{"part_number": int, "etag": str}, ...]
    返回对象键（object key）。
    """
    from minio.datatypes import Part
    bucket = settings.MINIO_BUCKET
    client = _get_minio_client()
    minio_parts = [
        Part(p["part_number"], p["etag"])
        for p in sorted(parts, key=lambda x: x["part_number"])
    ]
    client._complete_multipart_upload(bucket, object_name, upload_id, minio_parts)
    return object_name


def minio_abort_multipart_upload(object_name: str, upload_id: str):
    """中止分片上传，清理已上传的分片。"""
    bucket = settings.MINIO_BUCKET
    client = _get_minio_client()
    try:
        client._abort_multipart_upload(bucket, object_name, upload_id)
    except Exception:
        pass


def minio_list_uploaded_parts(object_name: str, upload_id: str) -> list:
    """
    查询已上传的分片（用于断点续传）。
    返回 [{"part_number": int, "etag": str, "size": int}, ...]
    """
    bucket = settings.MINIO_BUCKET
    client = _get_minio_client()
    result = client._list_parts(bucket, object_name, upload_id)
    return [
        {
            "part_number": p.part_number,
            "etag": p.etag,
            "size": p.size,
        }
        for p in result.parts
    ]


def minio_build_url(file_url: str):
    """
    将 DB 中保存的对象键（或遗留的完整 URL）转为当前 MINIO 配置下的完整访问 URL。
    - 对象键（media/xxx）→ 拼接当前 MINIO_URL
    - 遗留完整 URL（http://旧IP/bucket/xxx）→ 替换为当前 MINIO_URL
    确保 IP / 域名变更后只需改配置即可恢复访问。
    """
    if file_url is None:
        return None
    s = str(file_url).strip()
    if not s:
        return file_url
    bucket = settings.MINIO_BUCKET
    base = f"{settings.MINIO_URL.rstrip('/')}/{bucket}"
    if s.startswith(("http://", "https://")):
        object_key = minio_object_name_from_url(s)
        return f"{base}/{object_key.lstrip('/')}"
    return f"{base}/{s.lstrip('/')}"


def minio_object_name_from_url(file_url: str) -> str:
    """
    从完整访问 URL 或对象键中解析出 MinIO 对象键。
    兼容三种格式：
      - 完整 URL:  http://host:9000/bucket/media/xxx
      - 带 bucket 前缀:  /bucket/media/xxx
      - 纯对象键:  media/xxx
    """
    if not file_url:
        return file_url
    s = str(file_url).strip()
    if s.startswith(("http://", "https://")):
        bucket = settings.MINIO_BUCKET
        prefix = f"{settings.MINIO_URL}/{bucket}/"
        if s.startswith(prefix):
            return s[len(prefix):]
        marker = f"/{bucket}/"
        if marker in s:
            return s.split(marker, 1)[1]
    return s


def minio_stream_to_path(file_url: str, dest_path: str, chunk_size: int = 1024 * 1024) -> None:
    """
    将 MinIO 对象流式写入本地路径，避免整文件读入内存。
    """
    bucket = settings.MINIO_BUCKET
    client = _get_minio_client()
    object_name = minio_object_name_from_url(file_url)
    response = None
    try:
        response = client.get_object(bucket, object_name)
        with open(dest_path, "wb") as out:
            shutil.copyfileobj(response, out, length=chunk_size)
    finally:
        if response:
            response.close()
            response.release_conn()


def minio_delete(file_url: str, ignore_errors: bool = True):
    """
    从 MinIO 删除文件。
    file_url 格式形如: http://host/bucket/media/xxx
    """
    bucket = settings.MINIO_BUCKET
    client = _get_minio_client()
    object_name = minio_object_name_from_url(file_url)

    try:
        client.remove_object(bucket, object_name)
    except Exception:
        if ignore_errors:
            return
        raise


def minio_download(object_name):
    """
    从 MinIO 下载文件，返回字节内容。
    用于导入场景：需要读取 MinIO 上的 Excel 文件。
    """
    bucket = settings.MINIO_BUCKET
    client = _get_minio_client()

    response = None
    try:
        response = client.get_object(bucket, object_name)
        return response.read()
    finally:
        if response:
            response.close()
            response.release_conn()


def minio_download_bytes(object_name: str):
    """
    从 MinIO 下载文件内容（字节）。
    兼容完整 URL 和对象键格式。
    """
    import logging
    logger = logging.getLogger(__name__)
    
    bucket = settings.MINIO_BUCKET
    client = _get_minio_client()
    
    # 规范化对象名
    obj_key = minio_object_name_from_url(object_name)
    
    response = None
    try:
        response = client.get_object(bucket, obj_key)
        return response.read()
    except Exception as e:
        logger.error(f"MinIO 下载失败 {obj_key}: {str(e)}")
        return None
    finally:
        if response:
            response.close()
            response.release_conn()


def minio_upload_bytes(content: bytes, object_name: str,
                       content_type: str = "application/octet-stream"):
    """
    直接上传字节内容到 MinIO（用于导出场景）。
    返回对象键（object key）。
    """
    bucket = settings.MINIO_BUCKET
    client = _get_minio_client()
    _ensure_bucket(client, bucket)

    data = BytesIO(content)
    data_len = len(content)

    client.put_object(
        bucket_name=bucket,
        object_name=object_name,
        data=data,
        length=data_len,
        content_type=content_type,
    )

    return object_name
