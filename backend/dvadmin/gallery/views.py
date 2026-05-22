import os

import django_filters
from django.db import transaction
from django.http import FileResponse, Http404
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from dvadmin.gallery.models import (
    GalleryAlbum,
    GalleryEnterprise,
    GalleryImage,
    GalleryMachineType,
    GalleryPlatform,
    GalleryTheme,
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


class GalleryMachineTypeViewSet(CustomModelViewSet):
    """
    图库机型管理（可增删改查，供前端筛选与表单使用）
    """

    queryset = GalleryMachineType.objects.all()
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


class GalleryPlatformViewSet(CustomModelViewSet):
    """
    图库平台管理（可增删改查，供前端筛选与表单使用）
    """

    queryset = GalleryPlatform.objects.all()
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


class GalleryThemeViewSet(CustomModelViewSet):
    """
    图库主题管理（可增删改查，供前端筛选与表单使用）
    """

    queryset = GalleryTheme.objects.all()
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


class GalleryAlbumViewSet(CustomModelViewSet):
    """
    图片相册管理
    """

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

    class Meta:
        model = GalleryImage
        fields = ["album", "is_cover", "tags", "machine_type", "platform", "scene", "theme"]


class GalleryImageViewSet(CustomModelViewSet):
    """
    相册图片管理
    """

    queryset = GalleryImage.objects.select_related("album")
    serializer_class = GalleryImageSerializer
    filter_class = GalleryImageFilter
    search_fields = ["title", "caption", "alt_text", "tags", "machine_type", "platform", "scene"]
    ordering = ["-is_cover", "-create_datetime"]
    def get_permissions(self):
        """
        图片列表/详情允许公开访问，其余操作需要登录。
        """
        if self.action in ["list", "retrieve", "prev_next"]:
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
            # 关键：同一相册只能有一个封面
            GalleryImage.objects.filter(album_id=instance.album_id, is_cover=True).exclude(id=instance.id).update(
                is_cover=False
            )
            GalleryImage.objects.filter(id=instance.id).update(is_cover=True)
            GalleryAlbum.objects.filter(id=instance.album_id).update(cover_image_id=instance.id)
        return SuccessResponse(msg="已设为封面")

    @action(methods=["post"], detail=False, url_path="bulk-upload")
    def bulk_upload(self, request):
        """
        一次上传多张图片（multipart/form-data：album=相册id，images=多文件）
        """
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
        files = request.FILES.getlist("images") or request.FILES.getlist("image")
        if not files:
            return ErrorResponse(msg="请选择至少一张图片（images 或 image）。")
        # 可选：批量元数据
        machine_type = (request.data.get("machine_type") or "").strip()
        platform = (request.data.get("platform") or "").strip()
        scene = (request.data.get("scene") or request.data.get("theme") or "").strip()
        tags = (request.data.get("tags") or "").strip()
        created = []
        with transaction.atomic():
            for f in files:
                if not f or (hasattr(f, "size") and f.size == 0):
                    continue
                title = getattr(f, "name", None) or "image"
                obj = GalleryImage(
                    album=album,
                    title=title,
                    alt_text=album.name or title,
                    image=f,
                    machine_type=machine_type,
                    platform=platform,
                    scene=scene,
                    tags=tags,
                )
                obj.save()
                created.append(obj.id)
        return DetailResponse(
            data={"created": len(created), "ids": created},
            msg=f"成功上传 {len(created)} 张图片。",
        )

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
        data = get_storage_config_payload()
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
