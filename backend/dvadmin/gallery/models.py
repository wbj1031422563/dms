import os
import uuid
from io import BytesIO
from typing import Optional

from django.core.files.base import ContentFile
from django.db import models, transaction
from PIL import Image, ImageDraw, ImageFont

import shutil

from dvadmin.gallery.storage import (
    ENGINE_MINIO,
    delete_gallery_file,
    gallery_db_path_to_abs,
    gallery_default_media_abs,
    get_gallery_storage_engine,
    upload_gallery_bytes,
    uses_custom_local_gallery_root,
)
from dvadmin.utils.models import CoreModel, table_prefix


def gallery_image_path(instance, filename: str) -> str:
    """
    原图存储路径：gallery/original/uuid.ext
    """
    ext = os.path.splitext(filename)[1].lower() or ".jpg"
    return os.path.join("gallery", "original", f"{uuid.uuid4().hex}{ext}")


def gallery_thumb_path(instance, filename: str) -> str:
    """
    缩略图存储路径：gallery/thumb/uuid.ext
    """
    ext = os.path.splitext(filename)[1].lower() or ".jpg"
    return os.path.join("gallery", "thumb", f"{uuid.uuid4().hex}{ext}")


def gallery_video_path(instance, filename: str) -> str:
    """视频存储路径：gallery/video/uuid.ext"""
    ext = os.path.splitext(filename)[1].lower() or ".mp4"
    return os.path.join("gallery", "video", f"{uuid.uuid4().hex}{ext}")


MEDIA_TYPE_IMAGE = "image"
MEDIA_TYPE_VIDEO = "video"
MEDIA_TYPE_CHOICES = (
    (MEDIA_TYPE_IMAGE, "图片"),
    (MEDIA_TYPE_VIDEO, "视频"),
)


class GalleryEnterprise(CoreModel):
    """
    图库企业维度（用于产品展示层级：企业 → 业务 → 平台 → 机型）
    """

    name = models.CharField(max_length=100, unique=True, verbose_name="企业名称", help_text="企业名称")
    sort = models.IntegerField(default=1, verbose_name="排序", help_text="排序")
    status = models.BooleanField(default=True, verbose_name="是否启用", help_text="是否启用")

    class Meta:
        db_table = table_prefix + "gallery_enterprise"
        verbose_name = "图库企业"
        verbose_name_plural = verbose_name
        ordering = ("sort", "id")

    def __str__(self) -> str:
        return self.name


class GalleryMachineType(CoreModel):
    """
    图库业务类型（可维护选项；图片 machine_type 字段存其名称）
    可选归属某企业，用于与平台/机型形成层级。
    """

    name = models.CharField(max_length=50, unique=True, verbose_name="业务名称", help_text="业务名称")
    enterprise = models.ForeignKey(
        GalleryEnterprise,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_constraint=False,
        related_name="business_lines",
        verbose_name="所属企业",
        help_text="为空表示不限定企业（兼容历史数据）",
    )
    sort = models.IntegerField(default=1, verbose_name="排序", help_text="排序")
    status = models.BooleanField(default=True, verbose_name="是否启用", help_text="是否启用")

    class Meta:
        db_table = table_prefix + "gallery_machine_type"
        verbose_name = "图库机型"
        verbose_name_plural = verbose_name
        ordering = ("sort", "id")

    def __str__(self) -> str:
        return self.name


class GalleryPlatform(CoreModel):
    """
    图库平台/渠道（可维护选项；图片 platform 字段存其名称）
    可选归属某业务，用于级联筛选。
    """

    name = models.CharField(max_length=50, unique=True, verbose_name="平台名称", help_text="平台名称")
    business = models.ForeignKey(
        GalleryMachineType,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_constraint=False,
        related_name="platforms",
        verbose_name="所属业务",
        help_text="为空表示不限定业务（兼容历史数据）",
    )
    sort = models.IntegerField(default=1, verbose_name="排序", help_text="排序")
    status = models.BooleanField(default=True, verbose_name="是否启用", help_text="是否启用")

    class Meta:
        db_table = table_prefix + "gallery_platform"
        verbose_name = "图库平台"
        verbose_name_plural = verbose_name
        ordering = ("sort", "id")

    def __str__(self) -> str:
        return self.name


class GalleryTheme(CoreModel):
    """
    图库机型/场景（可维护选项；图片 scene 字段存其名称）
    可选归属某平台，用于级联筛选。
    """

    name = models.CharField(max_length=80, unique=True, verbose_name="机型名称", help_text="机型名称")
    parent_platform = models.ForeignKey(
        GalleryPlatform,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_constraint=False,
        related_name="machine_models",
        verbose_name="所属平台",
        help_text="为空表示不限定平台（兼容历史数据）",
    )
    sort = models.IntegerField(default=1, verbose_name="排序", help_text="排序")
    status = models.BooleanField(default=True, verbose_name="是否启用", help_text="是否启用")

    class Meta:
        db_table = table_prefix + "gallery_theme"
        verbose_name = "图库主题"
        verbose_name_plural = verbose_name
        ordering = ("sort", "id")

    def __str__(self) -> str:
        return self.name


class GalleryAlbum(CoreModel):
    """
    图片相册（画廊分组）
    """

    name = models.CharField(max_length=180, unique=True, verbose_name="相册名称", help_text="相册名称")
    slug = models.SlugField(max_length=180, unique=True, verbose_name="相册编码", help_text="相册编码")
    description = models.TextField(blank=True, verbose_name="相册描述", help_text="相册描述")
    is_public = models.BooleanField(default=True, verbose_name="是否公开", help_text="是否公开")
    sort = models.IntegerField(default=1, verbose_name="排序", help_text="排序")
    status = models.BooleanField(default=True, verbose_name="是否启用", help_text="是否启用")
    cover_image = models.ForeignKey(
        "GalleryImage",
        related_name="cover_for_albums",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_constraint=False,
        verbose_name="封面图片",
        help_text="封面图片",
    )

    class Meta:
        db_table = table_prefix + "gallery_album"
        verbose_name = "图片相册"
        verbose_name_plural = verbose_name
        ordering = ("sort", "id")

    def __str__(self) -> str:
        return self.name


class GalleryImage(CoreModel):
    """
    相册媒体（图片或视频），带缩略图/封面与基础元数据
    """

    album = models.ForeignKey(
        GalleryAlbum,
        related_name="images",
        on_delete=models.CASCADE,
        db_constraint=False,
        verbose_name="所属相册",
        help_text="所属相册",
    )
    title = models.CharField(max_length=180, blank=True, verbose_name="图片标题", help_text="图片标题")
    caption = models.TextField(blank=True, verbose_name="图片描述", help_text="图片描述")
    alt_text = models.CharField(max_length=255, blank=True, verbose_name="可访问性描述", help_text="可访问性描述")
    tags = models.CharField(max_length=255, blank=True, verbose_name="标签", help_text="标签（逗号分隔）")
    machine_type = models.CharField(
        max_length=50,
        blank=True,
        db_index=True,
        verbose_name="业务类型",
        help_text="业务类型（用于筛选，与业务管理字典一致）",
    )
    platform = models.CharField(
        max_length=50,
        blank=True,
        db_index=True,
        verbose_name="平台/渠道",
        help_text="平台/渠道（用于筛选，如官网PC/大屏/APP/H5/小程序，由平台管理维护）",
    )
    scene = models.CharField(
        max_length=100,
        blank=True,
        db_index=True,
        verbose_name="机型/场景",
        help_text="机型或场景（用于筛选，与机型管理字典一致）",
    )
    media_type = models.CharField(
        max_length=16,
        choices=MEDIA_TYPE_CHOICES,
        default=MEDIA_TYPE_IMAGE,
        db_index=True,
        verbose_name="媒体类型",
        help_text="媒体类型",
    )
    image = models.ImageField(
        upload_to=gallery_image_path,
        null=True,
        blank=True,
        verbose_name="原图",
        help_text="原图（图片类型时使用）",
    )
    video = models.FileField(
        upload_to=gallery_video_path,
        null=True,
        blank=True,
        verbose_name="视频",
        help_text="视频原文件",
    )
    duration_seconds = models.FloatField(default=0, verbose_name="时长(秒)", help_text="视频时长（秒）")
    thumbnail = models.ImageField(
        upload_to=gallery_thumb_path, null=True, blank=True, verbose_name="缩略图", help_text="缩略图/视频封面"
    )
    width = models.IntegerField(default=0, verbose_name="宽度", help_text="宽度")
    height = models.IntegerField(default=0, verbose_name="高度", help_text="高度")
    file_size = models.BigIntegerField(default=0, verbose_name="文件大小", help_text="文件大小")
    mime_type = models.CharField(max_length=100, blank=True, verbose_name="Mime类型", help_text="Mime类型")
    dominant_color = models.CharField(max_length=32, blank=True, verbose_name="主色调", help_text="主色调")
    processing_info = models.JSONField(default=dict, blank=True, verbose_name="处理信息", help_text="处理信息")
    is_cover = models.BooleanField(default=False, verbose_name="作为相册封面", help_text="作为相册封面")

    class Meta:
        db_table = table_prefix + "gallery_image"
        verbose_name = "相册图片"
        verbose_name_plural = verbose_name
        ordering = ("-is_cover", "-create_datetime", "id")

    def __str__(self) -> str:
        return self.title or f"Image #{self.pk}"

    # ---- 图片处理能力 ----
    def _build_watermark(self, image: Image.Image, watermark_text: str) -> Image.Image:
        """
        为图片添加简单的文字水印
        """
        if not watermark_text:
            return image
        watermark_img = image.copy()
        draw = ImageDraw.Draw(watermark_img)
        font = ImageFont.load_default()
        bbox = draw.textbbox((0, 0), watermark_text, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
        padding = 8
        position = (watermark_img.width - text_width - padding, watermark_img.height - text_height - padding)
        draw.rectangle(
            (
                position[0] - padding,
                position[1] - padding // 2,
                position[0] + text_width + padding,
                position[1] + text_height + padding // 2,
            ),
            fill=(0, 0, 0),
        )
        draw.text(position, watermark_text, font=font, fill=(255, 255, 255))
        return watermark_img

    def _save_variant(self, image_obj: Image.Image, path_func, quality: int = 88):
        """
        将处理后的图片写入缩略图字段
        """
        buffer = BytesIO()
        image_obj.save(buffer, format="JPEG", quality=quality)
        filename = path_func(self, "thumb.jpg")
        self.thumbnail.save(filename, ContentFile(buffer.getvalue()), save=False)

    def _extract_color(self, image_obj: Image.Image) -> str:
        """
        计算主色调（简单平均值）
        """
        img = image_obj.convert("RGB").resize((50, 50))
        pixels = list(img.getdata())
        if not pixels:
            return ""
        r = sum([p[0] for p in pixels]) // len(pixels)
        g = sum([p[1] for p in pixels]) // len(pixels)
        b = sum([p[2] for p in pixels]) // len(pixels)
        return f"rgb({r},{g},{b})"

    def refresh_metadata(self, image_obj: Image.Image):
        """
        更新图片元数据
        """
        import mimetypes
        
        self.width, self.height = image_obj.size
        
        # 优先使用 PIL 的 MIME 类型
        mime = Image.MIME.get(image_obj.format)
        
        # 如果 PIL 无法识别，尝试从文件名推断
        if not mime and self.image and self.image.name:
            mime, _ = mimetypes.guess_type(self.image.name)
        
        # 最后使用默认值
        self.mime_type = mime or "image/jpeg"
        
        self.file_size = getattr(self.image, "size", 0) or 0
        self.dominant_color = self._extract_color(image_obj)

    def _video_local_path(self, download_if_needed: bool = False) -> Optional[str]:
        """
        获取视频本地路径。
        MinIO 模式下，如果 download_if_needed=True，会下载到临时目录。
        """
        if not self.video:
            return None
        
        # 尝试获取本地路径
        try:
            path = self.video.path
            if path and os.path.isfile(path):
                return path
        except (ValueError, NotImplementedError, AttributeError):
            pass
        
        # MinIO 模式且需要下载
        if download_if_needed:
            engine = get_gallery_storage_engine()
            if engine == ENGINE_MINIO:
                return self._download_video_to_temp()
        
        return None

    def _download_video_to_temp(self) -> Optional[str]:
        """从 MinIO 下载视频到临时目录"""
        import tempfile
        import logging
        from dvadmin.utils.minio_storage import minio_download_bytes
        from dvadmin.gallery.storage import _to_minio_object_key

        logger = logging.getLogger(__name__)

        try:
            # 获取视频内容（需要补全 media/ 前缀匹配 MinIO 实际路径）
            object_key = _to_minio_object_key(self.video.name)
            video_bytes = minio_download_bytes(object_key)
            if not video_bytes:
                logger.error(f"从 MinIO 下载视频失败 (ID: {self.pk}): 内容为空")
                return None
            
            # 保存到临时文件
            ext = os.path.splitext(self.video.name)[1] or '.mp4'
            temp_file = tempfile.NamedTemporaryFile(
                delete=False,
                suffix=ext,
                prefix=f'video_{self.id}_'
            )
            temp_file.write(video_bytes)
            temp_file.close()
            
            # 记录临时文件路径，用于后续清理
            self._temp_video_path = temp_file.name
            logger.info(f"视频已下载到临时文件 (ID: {self.pk}): {temp_file.name}")
            return temp_file.name
            
        except Exception as e:
            logger.error(f"从 MinIO 下载视频失败 (ID: {self.pk}): {str(e)}")
            return None

    def cleanup_temp_video(self):
        """清理临时视频文件"""
        if hasattr(self, '_temp_video_path') and self._temp_video_path:
            try:
                if os.path.isfile(self._temp_video_path):
                    os.remove(self._temp_video_path)
                    import logging
                    logger = logging.getLogger(__name__)
                    logger.info(f"已清理临时视频文件 (ID: {self.pk}): {self._temp_video_path}")
            except OSError as e:
                import logging
                logger = logging.getLogger(__name__)
                logger.warning(f"清理临时视频文件失败 (ID: {self.pk}): {str(e)}")
            self._temp_video_path = None

    def validate_video_file(self):
        """验证视频文件"""
        if not self.video:
            return False, "视频文件不存在"
        
        # 检查文件大小（限制为500MB）
        max_size = 500 * 1024 * 1024  # 500MB
        if hasattr(self.video, 'size') and self.video.size > max_size:
            return False, f"视频文件过大，最大支持 {max_size // (1024*1024)}MB"
        
        # 检查文件扩展名
        if self.video.name:
            from dvadmin.gallery.video_utils import VIDEO_EXTENSIONS
            ext = os.path.splitext(self.video.name)[1].lower()
            if ext and ext not in VIDEO_EXTENSIONS:
                return False, f"不支持的视频格式: {ext}"
        
        return True, ""

    def _generate_default_video_thumbnail(self):
        """生成默认视频封面"""
        from PIL import Image, ImageDraw, ImageFont
        from io import BytesIO
        from django.core.files.base import ContentFile
        
        # 创建一个简单的占位图
        img = Image.new('RGB', (720, 480), color=(45, 55, 72))
        draw = ImageDraw.Draw(img)
        
        # 添加视频图标或文字
        text = "视频封面\n处理中..."
        font = ImageFont.load_default()
        bbox = draw.textbbox((0, 0), text, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
        position = ((720 - text_width) // 2, (480 - text_height) // 2)
        draw.text(position, text, font=font, fill=(255, 255, 255))
        
        buffer = BytesIO()
        img.save(buffer, format='JPEG', quality=85)
        filename = gallery_thumb_path(self, "default_thumb.jpg")
        self.thumbnail.save(filename, ContentFile(buffer.getvalue()), save=False)

    def process_video_and_save(self, poster_time_sec: Optional[float] = None, quality: int = 88):
        """ffmpeg 生成视频封面缩略图并写入元数据。"""
        import logging
        from dvadmin.gallery.video_utils import extract_poster_jpeg, ffmpeg_available, probe_video, get_video_mime_type

        logger = logging.getLogger(__name__)
        
        path = self._video_local_path(download_if_needed=True)
        if not path:
            self.processing_info = {
                **(self.processing_info or {}),
                "video": {"error": "视频文件路径无效"}
            }
            logger.warning(f"视频文件路径无效 (ID: {self.pk})")
            return
        
        if not ffmpeg_available():
            self.processing_info = {
                **(self.processing_info or {}),
                "video": {
                    "ffmpeg": False, 
                    "warning": "未安装 ffmpeg，无法生成封面",
                    "needs_manual_thumbnail": True
                }
            }
            logger.warning(f"FFmpeg 不可用，无法处理视频 (ID: {self.pk})")
            # 生成默认封面
            self._generate_default_video_thumbnail()
            return
        
        try:
            meta = probe_video(path)
            self.duration_seconds = meta.get("duration_seconds") or 0.0
            if meta.get("width"):
                self.width = int(meta["width"])
            if meta.get("height"):
                self.height = int(meta["height"])
            try:
                self.file_size = os.path.getsize(path)
            except OSError:
                pass
            
            # 设置正确的 MIME 类型
            self.mime_type = get_video_mime_type(self.video.name if self.video else '')
            
            jpeg_bytes = extract_poster_jpeg(path, poster_time_sec)
            image_obj = Image.open(BytesIO(jpeg_bytes))
            self.dominant_color = self._extract_color(image_obj)
            thumb = image_obj.copy()
            thumb.thumbnail((720, 720))
            self._save_variant(thumb, gallery_thumb_path, quality=quality)
            
            self.processing_info = {
                **(self.processing_info or {}),
                "media_type": MEDIA_TYPE_VIDEO,
                "video": {
                    "ffmpeg": True,
                    "poster_time": poster_time_sec,
                    "duration_seconds": self.duration_seconds,
                },
            }
            logger.info(f"视频处理成功 (ID: {self.pk}), 时长: {self.duration_seconds}s")
            
        except Exception as e:
            logger.error(f"视频处理失败 (ID: {self.pk}): {str(e)}", exc_info=True)
            self.processing_info = {
                **(self.processing_info or {}),
                "video": {
                    "ffmpeg": True,
                    "error": f"处理失败: {str(e)}",
                    "needs_retry": True
                }
            }
            # 生成默认封面
            self._generate_default_video_thumbnail()

    def process_and_save(
        self,
        thumbnail_size=(720, 720),
        quality: int = 88,
        watermark_text: Optional[str] = None,
    ):
        """
        创建缩略图、更新元数据
        """
        if not self.image or self.media_type == MEDIA_TYPE_VIDEO:
            return
        self.image.open()
        image_obj = Image.open(self.image)
        origin_format = image_obj.format or "JPEG"
        image_obj = image_obj.convert("RGB")
        origin_info = {"format": origin_format}

        # TIF/TIFF 浏览器无法原生显示 → 转存为 PNG；原始格式仍记录到 processing_info。
        if origin_format and origin_format.upper() in ("TIF", "TIFF"):
            from io import BytesIO
            original_name = self.image.name
            storage = self.image.storage
            buffer = BytesIO()
            image_obj.save(buffer, format="PNG")
            buffer.seek(0)
            new_name = os.path.splitext(original_name)[0] + ".png"
            self.image.save(new_name, ContentFile(buffer.getvalue()), save=False)
            if original_name != self.image.name:
                try:
                    storage.delete(original_name)
                except (OSError, ValueError):
                    pass
            origin_info["converted_from"] = origin_format
            origin_info["format"] = "PNG"
        # 生成缩略图
        thumb = image_obj.copy()
        thumb.thumbnail(thumbnail_size)
        thumb = self._build_watermark(thumb, watermark_text)
        self._save_variant(thumb, gallery_thumb_path, quality=quality)
        # 元数据
        self.refresh_metadata(image_obj)
        if origin_info.get("converted_from"):
            self.mime_type = "image/png"
        self.processing_info = {
            "thumbnail": {"size": thumbnail_size, "quality": quality},
            "watermark": bool(watermark_text),
            **origin_info,
        }

    def _relocate_file_to_custom_local_root(self, field_name: str) -> None:
        """自定义本地目录时，将 ImageField 默认落在 MEDIA_ROOT/gallery/ 的文件移到配置目录。"""
        if not uses_custom_local_gallery_root():
            return
        field = getattr(self, field_name, None)
        if not field or not field.name:
            return
        rel = field.name.replace("\\", "/")
        src = gallery_default_media_abs(rel)
        dest = gallery_db_path_to_abs(rel)
        if not src or not dest or src == dest or not os.path.isfile(src):
            return
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if os.path.isfile(dest):
            try:
                os.remove(src)
            except OSError:
                pass
            return
        try:
            shutil.move(src, dest)
        except OSError:
            try:
                shutil.copy2(src, dest)
                os.remove(src)
            except OSError:
                pass

    def _sync_file_field_to_configured_storage(self, field_name: str) -> None:
        """MinIO 模式下将 ImageField 已写入本地的文件同步到对象存储。"""
        field = getattr(self, field_name, None)
        if not field or not field.name:
            return
        try:
            local_path = field.path
        except (ValueError, NotImplementedError, AttributeError):
            return
        if not local_path or not os.path.isfile(local_path):
            return
        rel = field.name.replace("\\", "/")
        with open(local_path, "rb") as f:
            content = f.read()
        mime = self.mime_type or "image/jpeg"
        new_rel = upload_gallery_bytes(content, rel, content_type=mime)
        field.name = new_rel
        try:
            os.remove(local_path)
        except OSError:
            pass

    def save(self, *args, **kwargs):
        """
        保存时自动生成缩略图与元数据
        """
        import logging
        from dvadmin.gallery.video_utils import normalize_video_title

        logger = logging.getLogger(__name__)

        if self.media_type == MEDIA_TYPE_VIDEO:
            self.title = normalize_video_title(self.title or getattr(self.video, "name", ""))
        
        if self.media_type == MEDIA_TYPE_VIDEO and self.video and not self.thumbnail:
            # 验证视频文件
            is_valid, error_msg = self.validate_video_file()
            if not is_valid:
                logger.error(f"视频文件验证失败 (ID: {self.pk}): {error_msg}")
                raise ValueError(error_msg)
            
            try:
                self.process_video_and_save()
            except Exception as e:
                logger.error(f"视频处理失败 (ID: {self.pk}): {str(e)}", exc_info=True)
                # 保存错误信息到 processing_info
                self.processing_info = {
                    **(self.processing_info or {}),
                    "video_processing_error": str(e),
                    "video_processing_failed": True
                }
                # 生成默认封面，允许保存继续
                self._generate_default_video_thumbnail()
        elif self.image and not self.thumbnail:
            self.process_and_save()
        
        use_minio = get_gallery_storage_engine() == ENGINE_MINIO
        super().save(*args, **kwargs)
        if use_minio:
            self._sync_file_field_to_configured_storage("image")
            self._sync_file_field_to_configured_storage("video")
            self._sync_file_field_to_configured_storage("thumbnail")
            info = dict(self.processing_info or {})
            info["storage_engine"] = ENGINE_MINIO
            if info != self.processing_info:
                GalleryImage.objects.filter(pk=self.pk).update(processing_info=info)
                self.processing_info = info
            super().save(update_fields=["image", "video", "thumbnail", "processing_info"])
        elif uses_custom_local_gallery_root():
            self._relocate_file_to_custom_local_root("image")
            self._relocate_file_to_custom_local_root("video")
            self._relocate_file_to_custom_local_root("thumbnail")
        # 将封面同步到相册
        if self.is_cover and self.album_id:
            self.album.cover_image = self
            self.album.save(update_fields=["cover_image"])

    def delete(self, using=None, keep_parents=False):
        """
        删除时同时删除存储中的原图与缩略图
        """
        album_id = self.album_id
        # 删除封面时同步选择下一张图片，避免相册保留已删除图片的 cover_image 指针。
        if album_id:
            with transaction.atomic():
                try:
                    album = GalleryAlbum.objects.select_for_update().get(pk=album_id)
                except GalleryAlbum.DoesNotExist:
                    album = None
                if album and (self.is_cover or album.cover_image_id == self.pk):
                    next_image = (
                        GalleryImage.objects.filter(album_id=album_id)
                        .exclude(pk=self.pk)
                        .order_by("-is_cover", "id")
                        .first()
                    )
                    GalleryImage.objects.filter(album_id=album_id).exclude(pk=self.pk).update(is_cover=False)
                    if next_image:
                        GalleryImage.objects.filter(pk=next_image.pk).update(is_cover=True)
                        album.cover_image_id = next_image.pk
                    else:
                        album.cover_image_id = None
                    album.save(update_fields=["cover_image"])
        _remove_gallery_image_files(self)
        super().delete(using=using, keep_parents=keep_parents)


def _remove_gallery_image_files(instance: GalleryImage) -> None:
    """删除原图与缩略图（本地或 MinIO，优先按记录上的 storage_engine）。"""
    import logging
    logger = logging.getLogger(__name__)
    
    stored_engine = (instance.processing_info or {}).get("storage_engine")
    current_engine = get_gallery_storage_engine()
    
    for field in [instance.image, instance.video, instance.thumbnail]:
        if not field or not field.name:
            continue
        
        # 尝试从记录的存储引擎删除
        if stored_engine:
            try:
                delete_gallery_file(field.name, storage_engine=stored_engine)
                logger.info(f"已从 {stored_engine} 删除文件: {field.name}")
            except Exception as e:
                logger.warning(f"从 {stored_engine} 删除文件失败 {field.name}: {str(e)}")
        
        # 如果当前引擎不同，也尝试删除（处理迁移场景）
        if current_engine != stored_engine:
            try:
                delete_gallery_file(field.name, storage_engine=current_engine)
                logger.info(f"已从 {current_engine} 删除文件: {field.name}")
            except Exception as e:
                logger.warning(f"从 {current_engine} 删除文件失败 {field.name}: {str(e)}")
        
        # 清理本地文件
        try:
            local_path = field.path
            if local_path and os.path.isfile(local_path):
                os.remove(local_path)
                logger.info(f"已删除本地文件: {local_path}")
        except (ValueError, NotImplementedError, AttributeError, OSError) as e:
            logger.debug(f"清理本地文件失败或不存在 {field.name}: {str(e)}")

