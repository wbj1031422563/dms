from rest_framework.decorators import action
from dvadmin.utils.json_response import DetailResponse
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
        qs = SsoAppLink.objects.filter(is_enabled=True).order_by("sort", "id")
        data = [
            {"name": obj.name, "url": obj.url, "icon": obj.icon, "color": obj.color}
            for obj in qs
        ]
        return DetailResponse(data=data)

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
