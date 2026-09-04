import os

import django_filters
from django.db import transaction
from django.http import FileResponse, Http404
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView
from dvadmin.utils.json_response import DetailResponse, ErrorResponse

from django.core.files.base import ContentFile

from dvadmin.gallery.models import (
    MEDIA_TYPE_IMAGE,
    MEDIA_TYPE_VIDEO,
    GalleryAlbum,
    GalleryEnterprise,
    GalleryImage,
    GalleryMachineType,
    GalleryPlatform,
    GalleryTheme,
)
from dvadmin.gallery.video_utils import (
    build_timestamps_for_range,
    ffmpeg_available,
    is_video_upload,
    preview_frames_base64,
    probe_video,
)
from dvadmin.gallery.serializers import (
    GalleryAlbumSerializer,
    GalleryEnterpriseSerializer,
    GalleryImageSerializer,
    GalleryMachineTypeSerializer,
    GalleryPlatformSerializer,
    GalleryThemeSerializer,
)

from dvadmin.gallery.storage import (
    gallery_db_path_to_abs,
    gallery_default_media_abs,
    get_storage_config_payload,
    is_safe_gallery_serve_path,
    set_storage_config,
    uses_custom_local_gallery_root,
)
from dvadmin.utils.json_response import DetailResponse, ErrorResponse, SuccessResponse
from dvadmin.utils.permission import CustomPermission, has_api_permission
from dvadmin.utils.viewset import CustomModelViewSet


def can_manage_gallery_storage(request):
    """超级管理员或具备图库管理权限的用户可切换存储源。"""
    user = request.user
    if not user or not user.is_authenticated:
        return False
    if getattr(user, "is_superuser", False):
        return True
    return has_api_permission(user, "/api/gallery/storage-config/", "PUT")


def can_manage_current_api(request):
    return has_api_permission(request.user, request.path, request.method)


class GalleryEnterpriseViewSet(CustomModelViewSet):
    """
    图库企业管理（可增删改查，供前端级联筛选与字典维护）
    """
    extra_filter_class = []

    queryset = GalleryEnterprise.objects.all()
    serializer_class = GalleryEnterpriseSerializer
    search_fields = ["name"]
    ordering = ["sort", "id"]
    filterset_fields = ["status"]
    def get_permissions(self):
        if self.action in ["list"]:
            return [AllowAny()]
        return [CustomPermission()]

    def get_queryset(self):
        qs = super().get_queryset()
        if self.action == "list" and not can_manage_current_api(self.request):
            qs = qs.filter(status=True)
        return qs

    @action(methods=["post"], detail=False, url_path="batch_toggle")
    def batch_toggle(self, request):
        ids = request.data.get("ids", [])
        status_val = request.data.get("status", True)
        if not ids:
            return ErrorResponse(msg="请提供 ids 列表")
        updated = GalleryEnterprise.objects.filter(id__in=ids).update(status=bool(status_val))
        return DetailResponse(data={"updated": updated}, msg=f"已{'启用' if status_val else '停用'} {updated} 条")

    @action(methods=["delete"], detail=False, url_path="multiple_delete")
    def multiple_delete(self, request):
        ids = request.data if isinstance(request.data, list) else request.data.get("keys", [])
        if not ids:
            return ErrorResponse(msg="请提供 ids 列表")
        GalleryEnterprise.objects.filter(id__in=ids).delete()
        return DetailResponse(data=[], msg="删除成功")


class GalleryMachineTypeViewSet(CustomModelViewSet):
    """
    图库机型管理（可增删改查，供前端筛选与表单使用）
    """

    queryset = GalleryMachineType.objects.select_related("enterprise").all()
    serializer_class = GalleryMachineTypeSerializer
    search_fields = ["name"]
    ordering = ["sort", "id"]
    filterset_fields = ["status", "enterprise"]
    def get_permissions(self):
        if self.action in ["list"]:
            return [AllowAny()]
        return [CustomPermission()]

    def get_queryset(self):
        qs = super().get_queryset()
        if self.action == "list" and not can_manage_current_api(self.request):
            qs = qs.filter(status=True)
        return qs

    @action(methods=["post"], detail=False, url_path="batch_toggle")
    def batch_toggle(self, request):
        ids = request.data.get("ids", [])
        status_val = request.data.get("status", True)
        if not ids:
            return ErrorResponse(msg="请提供 ids 列表")
        updated = GalleryMachineType.objects.filter(id__in=ids).update(status=bool(status_val))
        return DetailResponse(data={"updated": updated}, msg=f"已{'启用' if status_val else '停用'} {updated} 条")

    @action(methods=["delete"], detail=False, url_path="multiple_delete")
    def multiple_delete(self, request):
        ids = request.data if isinstance(request.data, list) else request.data.get("keys", [])
        if not ids:
            return ErrorResponse(msg="请提供 ids 列表")
        GalleryMachineType.objects.filter(id__in=ids).delete()
        return DetailResponse(data=[], msg="删除成功")


class GalleryPlatformViewSet(CustomModelViewSet):
    """
    图库平台管理（可增删改查，供前端筛选与表单使用）
    """

    queryset = GalleryPlatform.objects.select_related("business").all()
    serializer_class = GalleryPlatformSerializer
    search_fields = ["name"]
    ordering = ["sort", "id"]
    filterset_fields = ["status", "business"]
    def get_permissions(self):
        if self.action in ["list"]:
            return [AllowAny()]
        return [CustomPermission()]

    def get_queryset(self):
        qs = super().get_queryset()
        if self.action == "list" and not can_manage_current_api(self.request):
            qs = qs.filter(status=True)
        return qs

    @action(methods=["post"], detail=False, url_path="batch_toggle")
    def batch_toggle(self, request):
        ids = request.data.get("ids", [])
        status_val = request.data.get("status", True)
        if not ids:
            return ErrorResponse(msg="请提供 ids 列表")
        updated = GalleryPlatform.objects.filter(id__in=ids).update(status=bool(status_val))
        return DetailResponse(data={"updated": updated}, msg=f"已{'启用' if status_val else '停用'} {updated} 条")

    @action(methods=["delete"], detail=False, url_path="multiple_delete")
    def multiple_delete(self, request):
        ids = request.data if isinstance(request.data, list) else request.data.get("keys", [])
        if not ids:
            return ErrorResponse(msg="请提供 ids 列表")
        GalleryPlatform.objects.filter(id__in=ids).delete()
        return DetailResponse(data=[], msg="删除成功")


class GalleryThemeViewSet(CustomModelViewSet):
    """
    图库主题管理（可增删改查，供前端筛选与表单使用）
    """

    queryset = GalleryTheme.objects.select_related("parent_platform").all()
    serializer_class = GalleryThemeSerializer
    search_fields = ["name"]
    ordering = ["sort", "id"]
    filterset_fields = ["status", "parent_platform"]
    def get_permissions(self):
        if self.action in ["list"]:
            return [AllowAny()]
        return [CustomPermission()]

    def get_queryset(self):
        qs = super().get_queryset()
        if self.action == "list" and not can_manage_current_api(self.request):
            qs = qs.filter(status=True)
        return qs

    @action(methods=["post"], detail=False, url_path="batch_toggle")
    def batch_toggle(self, request):
        ids = request.data.get("ids", [])
        status_val = request.data.get("status", True)
        if not ids:
            return ErrorResponse(msg="请提供 ids 列表")
        updated = GalleryTheme.objects.filter(id__in=ids).update(status=bool(status_val))
        return DetailResponse(data={"updated": updated}, msg=f"已{'启用' if status_val else '停用'} {updated} 条")

    @action(methods=["delete"], detail=False, url_path="multiple_delete")
    def multiple_delete(self, request):
        ids = request.data if isinstance(request.data, list) else request.data.get("keys", [])
        if not ids:
            return ErrorResponse(msg="请提供 ids 列表")
        GalleryTheme.objects.filter(id__in=ids).delete()
        return DetailResponse(data=[], msg="删除成功")


class GalleryAlbumViewSet(CustomModelViewSet):
    """
    图片相册管理
    """

    # 公开相册全员可见，不按部门隔离数据（与贴士/资讯快报一致）
    extra_filter_class = []

    queryset = GalleryAlbum.objects.all()
    serializer_class = GalleryAlbumSerializer
    create_serializer_class = GalleryAlbumSerializer
    update_serializer_class = GalleryAlbumSerializer
    search_fields = ["name", "slug", "description"]
    ordering = ["sort", "id"]
    filterset_fields = ["status", "is_public"]
    def get_permissions(self):
        """
        相册列表/详情允许公开访问，其余操作需要登录。
        """
        if self.action in ["list", "retrieve", "images"]:
            return [AllowAny()]
        return [CustomPermission()]

    def get_queryset(self):
        """
        未登录用户只看到公开且启用的相册。
        """
        qs = super().get_queryset()
        if not can_manage_current_api(self.request):
            qs = qs.filter(status=True, is_public=True)
        return qs

    @action(methods=["get"], detail=True)
    def images(self, request, pk=None):
        """
        获取某个相册下的全部图片（无分页，供前端画廊使用）
        """
        album = self.get_object()
        imgs = album.images.all()
        serializer = GalleryImageSerializer(imgs, many=True, context={"request": request})
        return DetailResponse(data=serializer.data)


class GalleryImageFilter(django_filters.FilterSet):
    tags = django_filters.CharFilter(lookup_expr="icontains", field_name="tags")
    machine_type = django_filters.CharFilter(lookup_expr="icontains", field_name="machine_type")
    platform = django_filters.CharFilter(lookup_expr="icontains", field_name="platform")
    scene = django_filters.CharFilter(lookup_expr="icontains", field_name="scene")
    # 兼容前端使用“theme”参数（实际存储在 scene 字段里）
    theme = django_filters.CharFilter(lookup_expr="icontains", field_name="scene")

    media_type = django_filters.CharFilter(field_name="media_type")

    class Meta:
        model = GalleryImage
        fields = ["album", "is_cover", "media_type", "tags", "machine_type", "platform", "scene", "theme"]


class GalleryImageViewSet(CustomModelViewSet):
    """
    相册图片管理
    """

    # 公开相册中的图片全员可见，不按部门隔离数据（与相册一致）
    extra_filter_class = []

    queryset = GalleryImage.objects.select_related("album")
    serializer_class = GalleryImageSerializer
    filter_class = GalleryImageFilter
    search_fields = ["title", "caption", "alt_text", "tags", "machine_type", "platform", "scene"]
    ordering = ["-is_cover", "-create_datetime"]
    def get_permissions(self):
        """
        图片列表/详情允许公开访问，其余操作需要登录。
        """
        if self.action in ["list", "retrieve", "prev_next", "video_meta"]:
            return [AllowAny()]
        return [CustomPermission()]

    def get_queryset(self):
        """
        未登录用户只看到公开相册中的图片。
        可选 query：enterprise — 仅当未按 machine_type / platform 筛选时，
        将结果限制为该「企业」下已配置的业务名称（与字典一致）。
        若同时传了 platform 但未选业务，则不按 enterprise 收紧（与前端「直接选平台」一致）。
        """
        qs = super().get_queryset()
        if not can_manage_current_api(self.request):
            qs = qs.filter(album__status=True, album__is_public=True)

        params = self.request.query_params
        enterprise_raw = (params.get("enterprise") or "").strip()
        machine_type = (params.get("machine_type") or "").strip()
        platform = (params.get("platform") or "").strip()
        if enterprise_raw and not machine_type and not platform:
            try:
                eid = int(enterprise_raw)
            except (TypeError, ValueError):
                eid = None
            if eid is not None:
                names = list(
                    GalleryMachineType.objects.filter(enterprise_id=eid, status=True).values_list("name", flat=True)
                )
                if names:
                    qs = qs.filter(machine_type__in=names)
        return qs

    @action(methods=["get"], detail=True, url_path="prev_next")
    def prev_next(self, request, pk=None):
        """
        获取当前图片的上一张、下一张（用于大图预览导航）。
        可选参数 album：限定在指定相册内查找。
        """
        instance: GalleryImage = self.get_object()
        album_id = request.query_params.get("album")
        qs = self.get_queryset().order_by("-is_cover", "-create_datetime", "id")
        if album_id:
            try:
                qs = qs.filter(album_id=int(album_id))
            except (TypeError, ValueError):
                pass
        ids = list(qs.values_list("id", flat=True))
        try:
            idx = ids.index(instance.id)
        except ValueError:
            idx = -1
        prev_id = ids[idx - 1] if idx > 0 else None
        next_id = ids[idx + 1] if 0 <= idx < len(ids) - 1 else None
        return DetailResponse(data={"previous_id": prev_id, "next_id": next_id})

    @action(methods=["post"], detail=True)
    def set_cover(self, request, pk=None):
        """
        将当前图片设为相册封面
        """
        instance: GalleryImage = self.get_object()
        if not instance.album_id:
            return ErrorResponse(msg="图片未绑定相册，无法设置封面。")
        
        with transaction.atomic():
            # 锁定相册记录，防止并发问题
            album = GalleryAlbum.objects.select_for_update().get(id=instance.album_id)
            
            # 清除同相册的其他封面
            GalleryImage.objects.filter(album_id=instance.album_id, is_cover=True).exclude(id=instance.id).update(
                is_cover=False
            )
            
            # 设置新封面
            GalleryImage.objects.filter(id=instance.id).update(is_cover=True)
            album.cover_image_id = instance.id
            album.save(update_fields=['cover_image'])
        
        return SuccessResponse(msg="已设为封面")

    @action(methods=["post"], detail=False, url_path="bulk-upload")
    def bulk_upload(self, request):
        """
        一次上传多张图片（multipart/form-data：album=相册id，images=多文件）
        """
        import logging
        logger = logging.getLogger(__name__)
        
        album_id = request.data.get("album")
        if album_id is None or album_id == "":
            return ErrorResponse(msg="请提供 album（相册 id）。")
        try:
            album_id = int(album_id)
        except (TypeError, ValueError):
            return ErrorResponse(msg="album 须为有效数字。")
        try:
            album = GalleryAlbum.objects.get(pk=album_id)
        except GalleryAlbum.DoesNotExist:
            return ErrorResponse(msg="相册不存在。")
        
        files = request.FILES.getlist("images") or request.FILES.getlist("image") or request.FILES.getlist("videos")
        if not files:
            return ErrorResponse(msg="请选择至少一个图片或视频文件（images / videos）。")
        
        # 可选：批量元数据
        machine_type = (request.data.get("machine_type") or "").strip()
        platform = (request.data.get("platform") or "").strip()
        scene = (request.data.get("scene") or request.data.get("theme") or "").strip()
        tags = (request.data.get("tags") or "").strip()
        
        created = []
        failed = []
        
        # 不使用事务，允许部分成功
        for f in files:
            if not f or (hasattr(f, "size") and f.size == 0):
                failed.append({"file": getattr(f, "name", "unknown"), "error": "文件为空"})
                continue
            
            try:
                # 检查文件大小
                if hasattr(f, 'size'):
                    max_size = 500 * 1024 * 1024  # 500MB
                    if f.size > max_size:
                        failed.append({
                            "file": getattr(f, "name", "unknown"),
                            "error": f"文件过大 ({f.size // (1024*1024)}MB，最大支持500MB)"
                        })
                        logger.warning(f"文件过大被拒绝: {getattr(f, 'name', 'unknown')}, 大小: {f.size // (1024*1024)}MB")
                        continue
                
                title = getattr(f, "name", None) or "media"
                fname = getattr(f, "name", "") or ""
                ctype = getattr(f, "content_type", "") or ""
                
                if is_video_upload(fname, ctype):
                    obj = GalleryImage(
                        album=album,
                        title=title,
                        alt_text=album.name or title,
                        video=f,
                        media_type=MEDIA_TYPE_VIDEO,
                        machine_type=machine_type,
                        platform=platform,
                        scene=scene,
                        tags=tags,
                    )
                else:
                    obj = GalleryImage(
                        album=album,
                        title=title,
                        alt_text=album.name or title,
                        image=f,
                        media_type=MEDIA_TYPE_IMAGE,
                        machine_type=machine_type,
                        platform=platform,
                        scene=scene,
                        tags=tags,
                    )
                
                obj.save()
                created.append({"id": obj.id, "title": obj.title})
                logger.info(f"文件上传成功: {title}, ID: {obj.id}, 类型: {obj.media_type}")
                
            except Exception as e:
                error_msg = str(e)
                logger.error(f"上传文件失败 {getattr(f, 'name', 'unknown')}: {error_msg}", exc_info=True)
                failed.append({
                    "file": getattr(f, "name", "unknown"),
                    "error": error_msg
                })
        
        msg = f"成功上传 {len(created)} 个文件"
        if failed:
            msg += f"，失败 {len(failed)} 个"
        msg += "。"
        
        return DetailResponse(
            data={
                "created": len(created),
                "failed": len(failed),
                "created_items": created,
                "failed_items": failed
            },
            msg=msg,
        )

    @action(methods=["get"], detail=True, url_path="video-meta")
    def video_meta(self, request, pk=None):
        """视频元信息（时长、ffmpeg 是否可用）。"""
        instance: GalleryImage = self.get_object()
        if instance.media_type != MEDIA_TYPE_VIDEO:
            return ErrorResponse(msg="该记录不是视频。")
        path = instance._video_local_path()
        meta = probe_video(path) if path else {}
        return DetailResponse(
            data={
                "duration_seconds": instance.duration_seconds or meta.get("duration_seconds") or 0,
                "width": instance.width or meta.get("width") or 0,
                "height": instance.height or meta.get("height") or 0,
                "ffmpeg_available": ffmpeg_available(),
                "video_url": GalleryImageSerializer(instance, context={"request": request}).data.get("video_url"),
            }
        )

    @action(methods=["post"], detail=True, url_path="extract-frames/preview")
    def extract_frames_preview(self, request, pk=None):
        """
        按时间范围抽帧预览（返回 base64 缩略图，不写入库）。
        body: start_time, end_time, fps（默认1）, max_frames（默认30）;
              或 timestamps: [1.2, 5.0, ...] 指定时刻列表。
        """
        import logging
        logger = logging.getLogger(__name__)
        
        instance: GalleryImage = self.get_object()
        if instance.media_type != MEDIA_TYPE_VIDEO:
            return ErrorResponse(msg="仅视频支持抽帧预览。")
        
        if not ffmpeg_available():
            return ErrorResponse(msg="服务器未安装 ffmpeg，无法抽帧。请安装 ffmpeg 或配置 GALLERY_FFMPEG_PATH。")
        
        # MinIO 模式下下载视频
        path = instance._video_local_path(download_if_needed=True)
        if not path:
            return ErrorResponse(msg="视频文件不存在或无法读取。")
        
        try:
            duration = float(instance.duration_seconds or probe_video(path).get("duration_seconds") or 0)
            timestamps = request.data.get("timestamps")
            if isinstance(timestamps, list) and timestamps:
                try:
                    times = [max(0.0, min(float(t), duration or 99999)) for t in timestamps]
                except (TypeError, ValueError):
                    return ErrorResponse(msg="timestamps 须为数字数组。")
                times = times[:60]
            else:
                try:
                    start = max(0.0, float(request.data.get("start_time", 0)))
                    end = float(request.data.get("end_time", duration or start))
                    fps = float(request.data.get("fps", 1))
                    max_frames = int(request.data.get("max_frames", 30))
                except (TypeError, ValueError):
                    return ErrorResponse(msg="start_time / end_time / fps 须为有效数字。")
                end = max(start, min(end, duration or end))
                times = build_timestamps_for_range(start, end, fps=fps, max_frames=max(1, min(max_frames, 60)))
            
            frames = preview_frames_base64(path, times, thumb_width=360)
            
            return DetailResponse(
                data={
                    "duration_seconds": duration,
                    "frames": frames,
                    "count": len(frames),
                }
            )
        except Exception as e:
            logger.error(f"抽帧预览失败 (ID: {pk}): {str(e)}", exc_info=True)
            return ErrorResponse(msg=f"抽帧预览失败: {str(e)}")
        finally:
            # 清理临时文件
            instance.cleanup_temp_video()

    @action(methods=["post"], detail=True, url_path="extract-frames/save")
    def extract_frames_save(self, request, pk=None):
        """
        将选定时间点的帧保存为相册内的新图片记录。
        body: { 
            "times": [1.2, 3.4], 
            "tag_prefix": "抽帧", 
            "title_prefix": "",
            "add_timestamp_tag": false  # 是否添加时间戳标签
        }
        """
        import logging
        logger = logging.getLogger(__name__)
        
        instance: GalleryImage = self.get_object()
        if instance.media_type != MEDIA_TYPE_VIDEO:
            return ErrorResponse(msg="仅视频支持抽帧保存。")
        
        if not ffmpeg_available():
            return ErrorResponse(msg="服务器未安装 ffmpeg。")
        
        # MinIO 模式下下载视频
        path = instance._video_local_path(download_if_needed=True)
        if not path:
            return ErrorResponse(msg="视频文件不存在。")
        
        times = request.data.get("times") or []
        if not isinstance(times, list) or not times:
            return ErrorResponse(msg="请提供 times（秒）数组。")
        try:
            times = [float(t) for t in times]
        except (TypeError, ValueError):
            return ErrorResponse(msg="times 须为数字数组。")
        
        tag_prefix = (request.data.get("tag_prefix") or "抽帧").strip()
        title_prefix = (request.data.get("title_prefix") or instance.title or "视频").strip()
        add_timestamp_tag = request.data.get("add_timestamp_tag", False)  # 获取时间戳标签开关
        
        from dvadmin.gallery.video_utils import extract_frame_jpeg, _format_time_label

        saved = []
        failed = []
        
        try:
            with transaction.atomic():
                for ts in times[:30]:
                    try:
                        jpeg = extract_frame_jpeg(path, ts, max_width=1920, quality=2)
                        time_label = _format_time_label(ts)
                        
                        # 根据开关决定是否添加时间戳
                        if add_timestamp_tag:
                            title = f"{title_prefix} @{time_label}"
                            tags = f"{tag_prefix},{time_label}"
                        else:
                            title = f"{title_prefix} @{time_label}"
                            tags = f"{tag_prefix}"
                        
                        img_obj = GalleryImage(
                            album=instance.album,
                            title=title,
                            alt_text=title,
                            media_type=MEDIA_TYPE_IMAGE,
                            machine_type=instance.machine_type,
                            platform=instance.platform,
                            scene=instance.scene,
                            tags=tags,
                            processing_info={
                                "extracted_from_video_id": instance.id, 
                                "extracted_at": ts,
                                "timestamp_tag_added": add_timestamp_tag,
                                "timestamp": time_label
                            },
                        )
                        img_obj.image.save(
                            f"frame_{instance.id}_{int(ts * 1000)}.jpg",
                            ContentFile(jpeg),
                            save=False,
                        )
                        img_obj.save()
                        saved.append(img_obj.id)
                        logger.info(f"抽帧保存成功: 视频ID {instance.id}, 时间 {ts}s ({time_label}), 图片ID {img_obj.id}, 时间戳标签: {add_timestamp_tag}")
                    except Exception as e:
                        logger.error(f"抽帧保存失败: 视频ID {instance.id}, 时间 {ts}s, 错误: {str(e)}")
                        failed.append({"time": ts, "error": str(e)})
            
            msg = f"已保存 {len(saved)} 张抽帧图片到相册。"
            if failed:
                msg += f" {len(failed)} 张失败。"
            if add_timestamp_tag:
                msg += " 已添加时间戳标签。"
            
            return DetailResponse(
                data={"saved": len(saved), "failed": len(failed), "ids": saved, "failed_items": failed},
                msg=msg,
            )
        except Exception as e:
            logger.error(f"抽帧保存事务失败 (ID: {pk}): {str(e)}", exc_info=True)
            return ErrorResponse(msg=f"保存失败: {str(e)}")
        finally:
            # 清理临时文件
            instance.cleanup_temp_video()

    @action(methods=["post"], detail=False, url_path="bulk-update")
    def bulk_update(self, request):
        """
        批量更新图片元信息（JSON）：
        {
          "ids": [1,2,3],
          "tags": "a,b",                 # 可选：覆盖写入
          "append_tags": "c,d",          # 可选：追加标签（去重）
          "machine_type": "小麦机",       # 可选
          "platform": "APP",             # 可选
          "theme": "田间作业",            # 可选（写入 scene）
          "scene": "田间作业",            # 可选（同上，优先使用该字段）
          "title": "xxx",                # 可选：统一标题（谨慎）
          "caption": "xxx"               # 可选
        }
        """
        ids = request.data.get("ids") or []
        if not isinstance(ids, list) or not ids:
            return ErrorResponse(msg="请提供 ids（数组）。")
        try:
            ids = [int(x) for x in ids]
        except (TypeError, ValueError):
            return ErrorResponse(msg="ids 必须为数字数组。")

        tags = (request.data.get("tags") or "").strip()
        append_tags = (request.data.get("append_tags") or "").strip()
        machine_type = (request.data.get("machine_type") or "").strip()
        platform = (request.data.get("platform") or "").strip()
        scene = (request.data.get("scene") or request.data.get("theme") or "").strip()
        title = request.data.get("title")
        caption = request.data.get("caption")

        def _split_tags(val: str) -> list[str]:
            return [t.strip() for t in (val or "").split(",") if t.strip()] + [
                t.strip() for t in (val or "").split("，") if t.strip()
            ]

        updated = 0
        missing = []
        for img_id in ids:
            try:
                obj = GalleryImage.objects.get(pk=img_id)
            except GalleryImage.DoesNotExist:
                missing.append(img_id)
                continue

            if tags != "":
                obj.tags = tags
            elif append_tags:
                exist = _split_tags(obj.tags or "")
                add = _split_tags(append_tags)
                merged = []
                seen = set()
                for t in exist + add:
                    if t in seen:
                        continue
                    seen.add(t)
                    merged.append(t)
                obj.tags = ",".join(merged)

            if machine_type != "":
                obj.machine_type = machine_type
            if platform != "":
                obj.platform = platform
            if scene != "":
                obj.scene = scene
            if title is not None:
                obj.title = str(title)
            if caption is not None:
                obj.caption = str(caption)

            obj.save()
            updated += 1

        return DetailResponse(
            data={"updated": updated, "missing": missing},
            msg=f"成功更新 {updated} 张图片。",
        )

    @action(methods=["post"], detail=False, url_path="bulk-move")
    def bulk_move(self, request):
        """
        批量移动图片到指定相册（JSON）：
        { "ids": [1,2,3], "album": 10 }
        """
        ids = request.data.get("ids") or []
        album_id = request.data.get("album")
        if not isinstance(ids, list) or not ids:
            return ErrorResponse(msg="请提供 ids（数组）。")
        if album_id is None or album_id == "":
            return ErrorResponse(msg="请提供 album（目标相册 id）。")
        try:
            ids = [int(x) for x in ids]
            album_id = int(album_id)
        except (TypeError, ValueError):
            return ErrorResponse(msg="ids 与 album 必须为数字。")
        try:
            album = GalleryAlbum.objects.get(pk=album_id)
        except GalleryAlbum.DoesNotExist:
            return ErrorResponse(msg="目标相册不存在。")

        qs = GalleryImage.objects.filter(id__in=ids)
        moved = qs.update(album=album)
        return DetailResponse(data={"moved": moved, "album": album_id}, msg=f"成功移动 {moved} 张图片。")

    @action(methods=["post"], detail=False, url_path="bulk-delete")
    def bulk_delete(self, request):
        """
        批量删除图片（JSON）：
        { "ids": [1,2,3] }
        """
        ids = request.data.get("ids") or []
        if not isinstance(ids, list) or not ids:
            return ErrorResponse(msg="请提供 ids（数组）。")
        try:
            ids = [int(x) for x in ids]
        except (TypeError, ValueError):
            return ErrorResponse(msg="ids 必须为数字数组。")
        qs = GalleryImage.objects.filter(id__in=ids)
        count = qs.count()
        # 逐个 delete 以触发模型 delete() 清理原图/缩略图文件
        for obj in qs:
            obj.delete()
        return DetailResponse(data={"deleted": count}, msg=f"成功删除 {count} 张图片。")


class GalleryStorageConfigView(APIView):
    """
    图库存储源配置：本地 MEDIA 与 MinIO 切换（管理员）。
    GET  任意登录用户可读当前配置（用于展示图片 URL 说明）
    PUT  超级管理员或图库管理员可修改
    """

    def get_permissions(self):
        if self.request.method == "GET":
            return [AllowAny()]
        return [CustomPermission()]

    def get(self, request):
        try:
            data = get_storage_config_payload()
        except Exception as e:
            # 配置未初始化，尝试自动初始化
            try:
                from dvadmin.gallery.storage import ensure_storage_config_initialized
                ensure_storage_config_initialized()
                data = get_storage_config_payload()
            except Exception as init_error:
                return ErrorResponse(
                    msg=f"图库存储配置未初始化: {str(init_error)}",
                    code=500
                )
        
        data["can_manage"] = can_manage_gallery_storage(request)
        return DetailResponse(data=data)

    def put(self, request):
        if not can_manage_gallery_storage(request):
            return ErrorResponse(msg="无权限修改图库存储配置。", code=403)
        engine = (request.data.get("storage_engine") or "").strip()
        local_root = (request.data.get("local_root_path") or request.data.get("local_media_subdir") or "").strip()
        if not engine:
            return ErrorResponse(msg="请提供 storage_engine（local 或 minio）。")
        try:
            data = set_storage_config(storage_engine=engine, local_root_path=local_root)
        except ValueError as e:
            return ErrorResponse(msg=str(e))
        data["can_manage"] = True
        return DetailResponse(data=data, msg="图库存储配置已更新，请刷新页面以加载新数据源的图片。")


class GalleryFileServeView(APIView):
    """
    自定义本地图库目录时，通过此接口读取图片（默认目录仍走 /media/ 静态映射）。
    GET /api/gallery/serve/gallery/original/xxx.jpg
    """

    permission_classes = [AllowAny]

    def get(self, request, filepath: str):
        rel = filepath.replace("\\", "/").lstrip("/")
        if not is_safe_gallery_serve_path(rel):
            raise Http404("无效路径")
        if not uses_custom_local_gallery_root():
            abs_default = gallery_default_media_abs(rel)
            if abs_default and os.path.isfile(abs_default):
                return FileResponse(open(abs_default, "rb"))
            raise Http404("文件不存在")
        abs_path = gallery_db_path_to_abs(rel)
        if not abs_path or not os.path.isfile(abs_path):
            raise Http404("文件不存在")
        return FileResponse(open(abs_path, "rb"))
