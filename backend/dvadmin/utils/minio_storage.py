# -*- coding: utf-8 -*-

import json
import mimetypes
import os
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
    上传文件到 MinIO，返回外部可访问的文件 URL。
    与 ali_oss_upload / tencent_cos_upload 保持相同的调用签名。
    """
    try:
        file.seek(0)
        file_read = file.read()
    except Exception:
        file_read = file

    if not file_read:
        raise ValidationError("请上传文件")

    path_prefix = _normalize_path_prefix()
    safe_name = os.path.basename((file_name or "").strip()) or "file"
    # 同文件名多次上传必须使用不同对象键，否则后一次会覆盖 MinIO 中的前一次
    object_name = f"{path_prefix}attachments/{uuid.uuid4().hex}/{safe_name}"
    bucket = settings.MINIO_BUCKET

    client = _get_minio_client()
    _ensure_bucket(client, bucket)

    data = BytesIO(file_read) if isinstance(file_read, bytes) else BytesIO(file_read.encode())
    data_len = data.getbuffer().nbytes

    client.put_object(
        bucket_name=bucket,
        object_name=object_name,
        data=data,
        length=data_len,
        content_type=_guess_content_type(file_name),
    )

    return f"{settings.MINIO_URL}/{bucket}/{object_name}"


def minio_delete(file_url: str, ignore_errors: bool = True):
    """
    从 MinIO 删除文件。
    file_url 格式形如: http://host/bucket/media/xxx
    """
    bucket = settings.MINIO_BUCKET
    client = _get_minio_client()

    prefix = f"{settings.MINIO_URL}/{bucket}/"
    if file_url.startswith(prefix):
        object_name = file_url[len(prefix):]
    else:
        object_name = file_url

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


def minio_upload_bytes(content: bytes, object_name: str,
                       content_type: str = "application/octet-stream"):
    """
    直接上传字节内容到 MinIO（用于导出场景）。
    返回外部可访问的文件 URL。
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

    return f"{settings.MINIO_URL}/{bucket}/{object_name}"
