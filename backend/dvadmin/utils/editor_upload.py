# -*- coding: utf-8 -*-
"""富文本正文插图/视频上传大小校验（通知、宣传栏、党委宣传共用）"""

EDITOR_IMAGE_MAX_BYTES = 30 * 1024 * 1024
EDITOR_VIDEO_MAX_BYTES = 200 * 1024 * 1024

_VIDEO_EXTENSIONS = (".mp4", ".webm", ".mov", ".avi", ".mkv", ".m4v", ".mpeg", ".mpg")


def _is_video_upload(file, *, images_only: bool = False) -> bool:
    if images_only:
        return False
    content_type = (getattr(file, "content_type", "") or "").lower()
    if content_type.startswith("video/"):
        return True
    name = (getattr(file, "name", "") or "").lower()
    return any(name.endswith(ext) for ext in _VIDEO_EXTENSIONS)


def check_editor_upload_size(file, *, images_only: bool = False) -> str | None:
    """
    校验上传文件大小。通过返回 None，不通过返回错误文案。
    images_only=True 时按图片上限（用于封面上传等仅允许图片的场景）。
    """
    size = getattr(file, "size", None)
    if size is None:
        return None
    is_video = _is_video_upload(file, images_only=images_only)
    max_bytes = EDITOR_VIDEO_MAX_BYTES if is_video else EDITOR_IMAGE_MAX_BYTES
    if size <= max_bytes:
        return None
    limit_mb = max_bytes // (1024 * 1024)
    kind = "视频" if is_video else "图片"
    current_mb = size / (1024 * 1024)
    return f"{kind}大小不能超过 {limit_mb}MB（当前约 {current_mb:.1f}MB）"
