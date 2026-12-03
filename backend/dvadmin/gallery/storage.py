# -*- coding: utf-8 -*-
"""
图库存储（对齐 django-vue3-admin 图库模块）：
- 数据库字段 image.name 为 gallery/original/xxx、gallery/thumb/xxx
- 默认本地目录：backend/media/gallery/（原图 original/、缩略图 thumb/）
- 可配置其它本地根目录；MinIO 模式与全局 file_storage 一致
"""
import os
import re
from typing import Optional, Union

from django.conf import settings

from application import dispatch
from dvadmin.utils.minio_storage import minio_build_url, minio_delete, minio_upload_bytes

GALLERY_CONFIG_PARENT_KEY = "gallery_storage"
GALLERY_ENGINE_KEY = "storage_engine"
GALLERY_LOCAL_ROOT_KEY = "local_root_path"

ENGINE_LOCAL = "local"
ENGINE_MINIO = "minio"
VALID_ENGINES = (ENGINE_LOCAL, ENGINE_MINIO)

# 相对 BASE_DIR 的默认图库根（即 backend/media/gallery）
DEFAULT_LOCAL_ROOT_REL = "media/gallery"

_GALLERY_REL_PATTERN = re.compile(r"^gallery/(original|thumb|video)/[\w.\-]+$", re.I)


def get_media_root() -> str:
    return os.path.abspath(getattr(settings, "MEDIA_ROOT", os.path.join(settings.BASE_DIR, "media")))


def get_default_local_gallery_root() -> str:
    """默认：backend/media/gallery"""
    return os.path.join(get_media_root(), "gallery")


def get_gallery_storage_engine() -> str:
    engine = (
        dispatch.get_system_config_values(f"{GALLERY_CONFIG_PARENT_KEY}.{GALLERY_ENGINE_KEY}") or ENGINE_LOCAL
    )
    return engine if engine in VALID_ENGINES else ENGINE_LOCAL


def get_gallery_local_root_path() -> str:
    """系统配置中的本地图库根目录（相对 BASE_DIR 或绝对路径），空表示默认 media/gallery。"""
    raw = dispatch.get_system_config_values(f"{GALLERY_CONFIG_PARENT_KEY}.{GALLERY_LOCAL_ROOT_KEY}") or ""
    return str(raw).strip().strip("/\\")


def resolve_path_under_base(path_str: str) -> str:
    """将配置路径解析为绝对路径（相对路径相对 BASE_DIR）。"""
    path_str = (path_str or "").strip()
    if not path_str:
        return ""
    if os.path.isabs(path_str):
        return os.path.normpath(path_str)
    return os.path.normpath(os.path.join(settings.BASE_DIR, path_str.replace("/", os.sep)))


def get_local_gallery_root() -> str:
    """
    当前本地图库根目录（其下应有 original/、thumb/ 子目录）。
    与 django-vue3-admin 一致：DB 存 gallery/original/xxx，磁盘为 {root}/original/xxx。
    """
    custom = get_gallery_local_root_path()
    if custom:
        resolved = resolve_path_under_base(custom)
        if resolved:
            return resolved
    return get_default_local_gallery_root()


def uses_custom_local_gallery_root() -> bool:
    custom = get_gallery_local_root_path()
    if not custom:
        return False
    return os.path.normpath(get_local_gallery_root()) != os.path.normpath(get_default_local_gallery_root())


def ensure_local_gallery_dirs(root: Optional[str] = None) -> str:
    """确保图库 original、thumb、video 目录存在。"""
    root = root or get_local_gallery_root()
    media_root = get_media_root()
    for sub in ("original", "thumb", "video"):
        os.makedirs(os.path.join(root, sub), exist_ok=True)
    os.makedirs(os.path.join(media_root, "gallery", "video"), exist_ok=True)
    return root


def _normalize_relative_path(path: str) -> str:
    return (path or "").replace("\\", "/").lstrip("/")


def _strip_gallery_prefix(rel: str) -> str:
    """gallery/original/a.jpg -> original/a.jpg"""
    rel = _normalize_relative_path(rel)
    if rel.startswith("gallery/"):
        return rel[len("gallery/") :]
    return rel


def gallery_db_path_to_abs(rel: str) -> str:
    """将 DB 中的 gallery/original/xxx 转为当前本地根目录下的绝对路径。"""
    inner = _strip_gallery_prefix(rel)
    return os.path.join(get_local_gallery_root(), inner.replace("/", os.sep))


def gallery_default_media_abs(rel: str) -> str:
    """django-vue3-admin 默认落盘：MEDIA_ROOT + gallery/original/xxx"""
    rel = _normalize_relative_path(rel)
    return os.path.join(get_media_root(), rel.replace("/", os.sep))
def _to_minio_object_key(path: str) -> str:
    p = _normalize_relative_path(path)
    if p.startswith("http://") or p.startswith("https://"):
        from dvadmin.utils.minio_storage import minio_object_name_from_url
        return minio_object_name_from_url(p)
    prefix = getattr(settings, "MINIO_PATH", "media/").lstrip("/")
    if not prefix.endswith("/"):
        prefix += "/"
    if p.startswith(prefix):
        return p
    if p.startswith("media/"):
        return p
    return f"{prefix}{p}"


def build_gallery_file_url(
    path: Union[str, None],
    request=None,
    storage_engine: Optional[str] = None,
) -> Union[str, None]:
    """
    将 DB 路径转为可访问 URL。
    默认本地根：/media/gallery/original/xxx（与参考项目一致）。
    自定义本地根：走 /api/gallery/serve/ 代理读取。
    """
    if not path:
        return None
    path = str(path).strip()
    if path.startswith(("http://", "https://")):
        engine = storage_engine or get_gallery_storage_engine()
        if engine == ENGINE_MINIO:
            return minio_build_url(path)
        return path
    
    engine = storage_engine or get_gallery_storage_engine()
    rel = _normalize_relative_path(path)
    if engine == ENGINE_MINIO:
        return minio_build_url(_to_minio_object_key(rel))
    if uses_custom_local_gallery_root():
        serve_path = rel if rel.startswith("gallery/") else f"gallery/{rel}"
        api = f"/api/gallery/serve/{serve_path}"
        return request.build_absolute_uri(api) if request else api
    base = (settings.MEDIA_URL or "/media/").rstrip("/")
    url_path = "/" + base.lstrip("/") + "/" + rel
    url_path = url_path.replace("//", "/")
    return request.build_absolute_uri(url_path) if request else url_path


def upload_gallery_bytes(content: bytes, relative_path: str, content_type: str = "image/jpeg") -> str:
    """
    上传图库文件；返回 DB 相对路径 gallery/original/xxx 或 gallery/thumb/xxx。
    """
    rel = _normalize_relative_path(relative_path)
    if not rel.startswith("gallery/"):
        inner = _strip_gallery_prefix(rel)
        rel = f"gallery/{inner}"

    engine = get_gallery_storage_engine()
    if engine == ENGINE_MINIO:
        object_key = _to_minio_object_key(rel)
        minio_upload_bytes(content, object_key, content_type=content_type)
        prefix = getattr(settings, "MINIO_PATH", "media/").rstrip("/") + "/"
        if object_key.startswith(prefix):
            return object_key[len(prefix) :]
        return rel

    dest = gallery_db_path_to_abs(rel)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "wb") as f:
        f.write(content)
    return rel


def delete_gallery_file(path: Union[str, None], storage_engine: Optional[str] = None) -> None:
    if not path:
        return
    path = str(path).strip()
    engine = storage_engine or get_gallery_storage_engine()
    if path.startswith(("http://", "https://")):
        if engine == ENGINE_MINIO:
            minio_delete(path, ignore_errors=True)
        return
    rel = _normalize_relative_path(path)
    if engine == ENGINE_MINIO:
        minio_delete(_to_minio_object_key(rel), ignore_errors=True)
        return
    for abs_path in (gallery_db_path_to_abs(rel), gallery_default_media_abs(rel)):
        if abs_path and os.path.isfile(abs_path):
            try:
                os.remove(abs_path)
            except OSError:
                pass


def is_safe_gallery_serve_path(rel: str) -> bool:
    return bool(_GALLERY_REL_PATTERN.match(_normalize_relative_path(rel)))


def get_storage_config_payload() -> dict:
    engine = get_gallery_storage_engine()
    local_root_cfg = get_gallery_local_root_path()
    default_root = get_default_local_gallery_root()
    active_root = get_local_gallery_root()
    base_dir = os.path.abspath(settings.BASE_DIR)
    return {
        "storage_engine": engine,
        "local_root_path": local_root_cfg,
        "default_local_root_rel": DEFAULT_LOCAL_ROOT_REL,
        "default_local_root_display": default_root,
        "local_root_display": active_root,
        "media_root": get_media_root(),
        "uses_custom_local_root": uses_custom_local_gallery_root(),
        "minio_bucket": getattr(settings, "MINIO_BUCKET", ""),
        "minio_url": getattr(settings, "MINIO_URL", ""),
        "engines": [
            {"value": ENGINE_LOCAL, "label": "本地图库"},
            {"value": ENGINE_MINIO, "label": "MinIO 图库"},
        ],
        "local_root_hints": [
            {"value": "", "label": f"默认（{DEFAULT_LOCAL_ROOT_REL}）"},
            {"value": DEFAULT_LOCAL_ROOT_REL, "label": DEFAULT_LOCAL_ROOT_REL},
            {"value": "media/gallery", "label": "media/gallery（与默认相同）"},
        ],
        "path_help": (
            f"留空使用默认目录 {DEFAULT_LOCAL_ROOT_REL}（即 {default_root}）。"
            f"可填写相对 backend 的路径（如 media/test_gallery）或绝对路径；"
            f"目录下需包含 original/、thumb/ 子文件夹，与数据库 gallery/original/ 路径对应。"
        ),
    }


def ensure_storage_config_initialized():
    """确保存储配置已初始化"""
    from dvadmin.system.models import SystemConfig
    from django.db import transaction
    import logging
    logger = logging.getLogger(__name__)
    parent = SystemConfig.objects.filter(
        key=GALLERY_CONFIG_PARENT_KEY,
        parent__isnull=True
    ).first()
    if parent:
        return parent
    
    # 自动创建配置
    try:
        with transaction.atomic():
            parent = SystemConfig.objects.create(
                key=GALLERY_CONFIG_PARENT_KEY,
                title="图库存储配置",
                value="",
                sort=100,
                status=True
            )
            
            SystemConfig.objects.create(
                parent=parent,
                key=GALLERY_ENGINE_KEY,
                title="存储引擎",
                value=ENGINE_LOCAL,
                sort=1,
                status=True
            )
            
            SystemConfig.objects.create(
                parent=parent,
                key=GALLERY_LOCAL_ROOT_KEY,
                title="本地图库目录",
                value="",
                sort=2,
                status=True
            )
            
            logger.info("图库存储配置已自动初始化")
            return parent
            
    except Exception as e:
        logger.error(f"图库存储配置初始化失败: {str(e)}")
        raise ValueError(
            "图库存储配置未初始化且自动初始化失败。"
            "请手动执行: python manage.py init_gallery_storage_config"
        )


def set_storage_config(*, storage_engine: str, local_root_path: str = "", local_media_subdir: str = "") -> dict:
    """保存配置；兼容旧参数 local_media_subdir。"""
    from dvadmin.system.models import SystemConfig

    if storage_engine not in VALID_ENGINES:
        raise ValueError("storage_engine 须为 local 或 minio")

    # 确保配置已初始化
    parent = ensure_storage_config_initialized()

    root_value = (local_root_path or local_media_subdir or "").strip().strip("/\\")
    if root_value in (DEFAULT_LOCAL_ROOT_REL, "gallery"):
        root_value = ""

    engine_obj = SystemConfig.objects.filter(parent=parent, key=GALLERY_ENGINE_KEY).first()
    root_obj = SystemConfig.objects.filter(parent=parent, key=GALLERY_LOCAL_ROOT_KEY).first()
    if not root_obj:
        root_obj = SystemConfig.objects.filter(parent=parent, key="local_media_subdir").first()
        
    if engine_obj:
        engine_obj.value = storage_engine
        engine_obj.save(update_fields=["value"])
        
    if root_obj:
        root_obj.key = GALLERY_LOCAL_ROOT_KEY
        root_obj.value = root_value
        root_obj.title = "本地图库目录"
        root_obj.save(update_fields=["key", "value", "title"])

    dispatch.refresh_system_config()
    if storage_engine == ENGINE_LOCAL:
        ensure_local_gallery_dirs()
    return get_storage_config_payload()

