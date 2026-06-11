import os
import time
import hashlib
from django.core.files.storage import default_storage
from rest_framework.decorators import action
from application import dispatch, settings
from dvadmin.utils.json_response import DetailResponse
from dvadmin.utils.minio_storage import minio_upload, minio_build_url
from dvadmin.utils.soft_delete_viewset import SoftDeleteViewSet
from sso_apps.models import SsoAppLink
from sso_apps.serializers import SsoAppLinkSerializer, SsoAppLinkCreateUpdateSerializer


class SsoAppLinkViewSet(SoftDeleteViewSet):
    """单点登录快捷入口 CRUD"""
    queryset = SsoAppLink.objects.all()
    serializer_class = SsoAppLinkSerializer
    create_serializer_class = SsoAppLinkCreateUpdateSerializer
    update_serializer_class = SsoAppLinkCreateUpdateSerializer
    search_fields = ["name"]
    filterset_fields = ["is_enabled"]

    @action(detail=False, methods=["get"], url_path="public", permission_classes=[])
    def public_list(self, request):
        """首页调用：返回已启用的快捷入口，按排序排列"""
        from sso_apps.serializers import _icon_image_display_url
        qs = SsoAppLink.objects.filter(is_enabled=True).order_by("sort", "id")
        data = [
            {"name": obj.name, "url": obj.url, "icon": obj.icon, "color": obj.color,
             "icon_image": _icon_image_display_url(obj)}
            for obj in qs
        ]
        return DetailResponse(data=data)

    @action(detail=False, methods=["post"], url_path="upload_icon")
    def upload_icon(self, request):
        """上传自定义图标，根据系统配置走 MinIO / OSS / 本地存储"""
        file_obj = request.FILES.get("file")
        if not file_obj:
            return DetailResponse(msg="请选择文件")
        ext = os.path.splitext(file_obj.name)[1] or ".png"
        name = hashlib.md5((file_obj.name + str(time.time())).encode()).hexdigest()[:12] + ext
        file_engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
        try:
            if file_engine == "oss":
                from dvadmin.utils.aliyunoss import ali_oss_upload
                file_url = ali_oss_upload(file_obj, file_name=name)
            elif file_engine == "cos":
                from dvadmin.utils.tencentcos import tencent_cos_upload
                file_url = tencent_cos_upload(file_obj, file_name=name)
            elif file_engine == "minio":
                file_url = minio_upload(file_obj, file_name=name)
            else:
                path = default_storage.save(f"sso_icons/{name}", file_obj)
                file_url = f"{settings.MEDIA_URL}{path}".replace("//", "/")
        except Exception:
            return DetailResponse(msg="图标上传失败")
        display_url = minio_build_url(file_url) if file_engine == "minio" else file_url
        return DetailResponse(data={"url": file_url, "display_url": display_url})

    @action(detail=False, methods=["put"], url_path="batch_sort")
    def batch_sort(self, request):
        """拖拽排序：批量更新 sort 值"""
        items = request.data.get("items", [])
        id_map = {it["id"]: it.get("sort", 0) for it in items if "id" in it}
        if not id_map:
            return DetailResponse(msg="empty items")
        updated = 0
        for obj in SsoAppLink.objects.filter(id__in=list(id_map.keys())):
            new_sort = id_map.get(obj.id)
            if new_sort is not None and obj.sort != new_sort:
                obj.sort = new_sort
                obj.save(update_fields=["sort", "update_datetime"])
                updated += 1
        return DetailResponse(data={"updated": updated}, msg="排序已更新")
