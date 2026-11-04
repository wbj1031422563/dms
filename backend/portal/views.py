"""门户引擎 API。

分两层：
- 管理端 CRUD（门户管理中心用）：Page / WidgetType / WidgetInstance，沿用 dvadmin SoftDeleteViewSet；
- 用户端：
  - GET /api/portal/home/            首页结构（模板+个人覆盖+个人组件 合并渲染规则，00 规划 §4.3/§2.5）
  - GET /api/portal/widget-types/market/  组件市场（allow_user_add 的上架类型）
  - /api/portal/user-widgets/        个人自助组件增删改（阶段 2.5 UI 用，接口先行）
  - /api/portal/user-layout/         个人布局覆盖保存（拖拽落盘/移除/恢复默认）
"""

import logging

from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.views import APIView

from dvadmin.utils.json_response import DetailResponse, ErrorResponse
from dvadmin.utils.soft_delete_viewset import SoftDeleteViewSet
from portal.models import (
    PortalPage,
    PortalUserLayout,
    PortalUserWidget,
    PortalWidgetInstance,
    PortalWidgetType,
)
from portal.serializers import (
    PortalPageCreateUpdateSerializer,
    PortalPageSerializer,
    PortalUserLayoutSerializer,
    PortalUserWidgetCreateUpdateSerializer,
    PortalUserWidgetSerializer,
    PortalWidgetInstanceCreateUpdateSerializer,
    PortalWidgetInstanceSerializer,
    PortalWidgetTypeCreateUpdateSerializer,
    PortalWidgetTypeSerializer,
)
from portal.visibility import visible_widget_instances

logger = logging.getLogger(__name__)


# ==================== 管理端 CRUD（门户管理中心） ====================


class PortalPageViewSet(SoftDeleteViewSet):
    queryset = PortalPage.objects.all()
    serializer_class = PortalPageSerializer
    create_serializer_class = PortalPageCreateUpdateSerializer
    update_serializer_class = PortalPageCreateUpdateSerializer
    search_fields = ["name", "code"]
    filterset_fields = ["layout_mode", "status"]
    renderer_classes = [JSONRenderer]


class PortalWidgetTypeViewSet(SoftDeleteViewSet):
    queryset = PortalWidgetType.objects.all()
    serializer_class = PortalWidgetTypeSerializer
    create_serializer_class = PortalWidgetTypeCreateUpdateSerializer
    update_serializer_class = PortalWidgetTypeCreateUpdateSerializer
    search_fields = ["name", "code"]
    filterset_fields = ["category", "status", "allow_user_add"]
    renderer_classes = [JSONRenderer]

    @action(detail=False, methods=["get"], url_path="market", permission_classes=[IsAuthenticated])
    def market(self, request):
        """组件市场：当前用户可自助添加的上架类型（阶段 2.5 组件市场弹窗用）。"""
        qs = PortalWidgetType.objects.filter(status=1, allow_user_add=True).order_by("sort", "id")
        data = [
            {
                "id": t.id,
                "code": t.code,
                "name": t.name,
                "category": t.category,
                "description": t.description,
                "config_schema": t.config_schema,
                "default_chrome": t.default_chrome,
                "default_slot": t.default_slot,
                "default_w": t.default_w,
                "default_h": t.default_h,
            }
            for t in qs
        ]
        return DetailResponse(data=data)


class PortalWidgetInstanceViewSet(SoftDeleteViewSet):
    queryset = PortalWidgetInstance.objects.select_related("page", "widget_type").all()
    serializer_class = PortalWidgetInstanceSerializer
    create_serializer_class = PortalWidgetInstanceCreateUpdateSerializer
    update_serializer_class = PortalWidgetInstanceCreateUpdateSerializer
    search_fields = ["title"]
    filterset_fields = ["page", "widget_type", "slot", "status", "scope_type"]
    renderer_classes = [JSONRenderer]

    @action(detail=False, methods=["put"], url_path="batch_layout")
    def batch_layout(self, request):
        """管理端排版落盘：批量更新布局字段（slot+sort 或 x/y/w/h，两档通用）。

        items: [{"id": 1, "slot": "left", "sort": 2}] 或 [{"id": 1, "x": 0, "y": 4, "w": 4, "h": 4}]
        只更新报文里出现的字段，未出现的不动。
        """
        items = request.data.get("items", [])
        fields = ("slot", "sort", "x", "y", "w", "h")
        updated = 0
        for it in items:
            inst_id = it.get("id")
            if not inst_id:
                continue
            changes = {f: it[f] for f in fields if f in it}
            if not changes:
                continue
            changes["update_datetime"] = None  # 让 auto_now 生效
            changes.pop("update_datetime")
            PortalWidgetInstance.objects.filter(id=inst_id).update(**changes)
            updated += 1
        return DetailResponse(data={"updated": updated}, msg="布局已保存")


# ==================== 用户端 ====================


def _merged_chrome(widget_type, chrome):
    merged = dict(widget_type.default_chrome or {})
    merged.update(chrome or {})
    return merged


class PortalHomeView(APIView):
    """首页结构接口：模板实例 → 个人覆盖（隐藏/位置）→ 个人自助组件，合并输出。

    未登录：只返回全员可见的模板实例（无个人层）。
    前端拿不到本接口数据时回退静态首页（00 规划 §4.3 降级）。
    """

    permission_classes = []
    renderer_classes = [JSONRenderer]

    def get(self, request):
        code = request.query_params.get("code", "home")
        page = PortalPage.objects.filter(code=code, status=1).first()
        if page is None:
            return DetailResponse(data=None, msg=f"页面 {code} 未配置或已停用")

        user = request.user if getattr(request.user, "is_authenticated", False) else None
        instances = visible_widget_instances(user, page)

        overrides = {}
        if user is not None:
            overrides = {
                o.instance_id: o
                for o in PortalUserLayout.objects.filter(user=user, instance__in=instances)
            }

        widgets = []
        for inst in instances:
            wt = inst.widget_type
            if wt.status != 1:  # 类型下架后存量实例不渲染（数据保留）
                continue
            ov = overrides.get(inst.id)
            if ov is not None and ov.hidden:
                continue
            widgets.append({
                "id": inst.id,
                "source": "template",
                "type": wt.code,
                "title": inst.title,
                "chrome": _merged_chrome(wt, inst.chrome),
                "config": inst.config,
                "dataAdapter": inst.data_adapter,
                "placeholder": inst.status == 2,
                "layout": {
                    "slot": (ov.slot if ov and ov.slot else inst.slot),
                    "sort": (ov.sort if ov and ov.sort is not None else inst.sort),
                    "x": (ov.x if ov and ov.x is not None else inst.x),
                    "y": (ov.y if ov and ov.y is not None else inst.y),
                    "w": (ov.w if ov and ov.w is not None else inst.w),
                    "h": (ov.h if ov and ov.h is not None else inst.h),
                },
            })

        if user is not None:
            for uw in PortalUserWidget.objects.filter(user=user).select_related("widget_type"):
                if uw.widget_type.status != 1:
                    continue
                widgets.append({
                    "id": f"u{uw.id}",
                    "source": "user",
                    "type": uw.widget_type.code,
                    "title": uw.title,
                    "chrome": _merged_chrome(uw.widget_type, uw.chrome),
                    "config": uw.config,
                    "dataAdapter": "",
                    "placeholder": False,
                    "layout": {"slot": uw.slot, "sort": uw.sort, "x": uw.x, "y": uw.y, "w": uw.w, "h": uw.h},
                })

        data = {
            "page": {
                "code": page.code,
                "name": page.name,
                "layoutMode": page.layout_mode,
                "layoutConfig": page.layout_config,
                "bgcolor": page.bgcolor,
                "styleid": page.styleid,
                "isRememberTab": page.is_remember_tab,
            },
            "widgets": widgets,
        }
        return DetailResponse(data=data)


class PortalUserLayoutView(APIView):
    """个人布局覆盖保存（阶段 2.5 个人编辑态用，接口先行）。

    POST /api/portal/user-layout/  {"overrides":[{"instance":1,"slot":"left","sort":2,...,"hidden":false}]}
    - 每条 upsert 一条 (user, instance) 覆盖记录；hidden=true 表示个人移除；
    - {"reset": true} 清空本人全部覆盖 + 个人组件（恢复默认布局）。
    """

    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    def post(self, request):
        if request.data.get("reset"):
            deleted_layout = PortalUserLayout.objects.filter(user=request.user).delete()
            deleted_widget = PortalUserWidget.objects.filter(user=request.user).delete()
            return DetailResponse(
                data={"layout_cleared": deleted_layout[0], "widget_cleared": deleted_widget[0]},
                msg="已恢复默认布局",
            )

        overrides = request.data.get("overrides", [])
        fields = ("slot", "sort", "x", "y", "w", "h", "hidden")
        saved = 0
        for it in overrides:
            inst_id = it.get("instance")
            if not inst_id:
                continue
            defaults = {f: it[f] for f in fields if f in it}
            PortalUserLayout.objects.update_or_create(
                user=request.user, instance_id=inst_id, defaults=defaults
            )
            saved += 1
        return DetailResponse(data={"saved": saved}, msg="布局已保存")


class PortalUserWidgetViewSet(SoftDeleteViewSet):
    """个人自助组件管理（只动自己的；管理员实例走 PortalWidgetInstanceViewSet）。"""

    serializer_class = PortalUserWidgetSerializer
    create_serializer_class = PortalUserWidgetCreateUpdateSerializer
    update_serializer_class = PortalUserWidgetCreateUpdateSerializer
    filterset_fields = ["widget_type"]
    renderer_classes = [JSONRenderer]
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if self.request.user.is_superuser:
            return PortalUserWidget.objects.select_related("widget_type", "user").all()
        return PortalUserWidget.objects.filter(user=self.request.user).select_related("widget_type")

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=True, methods=["post"], url_path="config")
    def save_config(self, request, pk=None):
        """个人组件配置保存（自助编辑用，如 app-shortcuts 的 appIds 排序/增删）。

        不用 PATCH：dvadmin DataLevelPermissionsFilter 的 methodList 不含 PATCH 会直接
        ValueError；PUT 全量又要前端回传全部字段。专用动作最干净。
        """
        obj = self.get_object()
        if not request.user.is_superuser and obj.user_id != request.user.id:
            return ErrorResponse(msg="只能修改自己的组件")
        obj.config = request.data.get("config") or {}
        obj.save(update_fields=["config", "update_datetime"])
        return DetailResponse(data={"id": obj.id, "config": obj.config}, msg="配置已保存")

    @action(detail=True, methods=["post"], url_path="config")
    def save_config(self, request, pk=None):
        """个人组件配置保存（自助编辑用，如 app-shortcuts 的 appIds 排序/增删）。

        不用 PATCH：dvadmin DataLevelPermissionsFilter 的 methodList 不含 PATCH 会直接
        ValueError；PUT 全量又要前端回传全部字段。专用动作最干净。
        """
        obj = self.get_object()
        if not request.user.is_superuser and obj.user_id != request.user.id:
            return ErrorResponse(msg="只能修改自己的组件")
        obj.config = request.data.get("config") or {}
        obj.save(update_fields=["config", "update_datetime"])
        return DetailResponse(data={"id": obj.id, "config": obj.config}, msg="配置已保存")
