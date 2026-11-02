"""页面引导 ViewSet：CRUD + 用户端拉取/完成 + 重新推送。"""
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated

from dvadmin.utils.json_response import DetailResponse, ErrorResponse
from dvadmin.utils.soft_delete_viewset import SoftDeleteViewSet

from page_guide.models import PageGuideStep, PageGuideTour, PageGuideUserRecord
from page_guide.serializers import (
    PageGuideTourCreateUpdateSerializer,
    PageGuideTourSerializer,
)


class PageGuideTourViewSet(SoftDeleteViewSet):
    """页面引导流程 CRUD 与推送。"""

    queryset = PageGuideTour.objects.all()
    serializer_class = PageGuideTourSerializer
    create_serializer_class = PageGuideTourCreateUpdateSerializer
    update_serializer_class = PageGuideTourCreateUpdateSerializer
    search_fields = ["name", "code", "route"]
    filterset_fields = ["is_enabled"]

    @action(detail=False, methods=["get"], url_path="active", permission_classes=[IsAuthenticated])
    def active(self, request):
        """当前用户在当前页面的待展示引导（已发布、未完成、按 sort 取第一个）。"""
        path = (request.query_params.get("path") or "").strip()
        done_ids = PageGuideUserRecord.objects.filter(user=request.user).values_list("tour_id", flat=True)
        tours = list(
            PageGuideTour.objects.filter(is_enabled=True)
            .exclude(id__in=done_ids)
            .prefetch_related("steps")
            .order_by("sort", "id")
        )
        if path and path != "*":
            tours = [t for t in tours if t.route == "*" or path.startswith(t.route)]
        else:
            tours = [t for t in tours if t.route == "*"]
        if not tours:
            return DetailResponse(data=None, msg="无待展示引导")
        return DetailResponse(data=PageGuideTourSerializer(tours[0]).data)

    @action(detail=False, methods=["post"], url_path="complete", permission_classes=[IsAuthenticated])
    def complete(self, request):
        """标记完成（走完或关闭都算，每条引导对每个用户只打扰一次）。"""
        tour_id = request.data.get("tour_id")
        if not tour_id:
            return ErrorResponse(msg="缺少 tour_id")
        PageGuideUserRecord.objects.get_or_create(tour_id=tour_id, user=request.user)
        return DetailResponse(msg="已记录完成")

    @action(detail=True, methods=["post"], url_path="reset", permission_classes=[IsAuthenticated])
    def reset(self, request, pk=None):
        """重新推送：清空该引导的全部完成记录。"""
        count = PageGuideUserRecord.objects.filter(tour_id=pk).count()
        PageGuideUserRecord.objects.filter(tour_id=pk).delete()
        return DetailResponse(msg=f"已清空 {count} 条完成记录，重新推送")

    @action(detail=True, methods=["post"], url_path="save_steps", permission_classes=[IsAuthenticated])
    def save_steps(self, request, pk=None):
        """整组保存步骤：先清后建，按传入顺序写入 order。"""
        steps_data = request.data.get("steps") or []
        PageGuideStep.objects.filter(tour_id=pk).delete()
        objs = [
            PageGuideStep(
                tour_id=pk,
                order=i + 1,
                route=str(s.get("route", "")).strip(),
                target=str(s.get("target", "")).strip(),
                title=str(s.get("title", "")).strip(),
                description=str(s.get("description", "")).strip(),
                anchor_text=str(s.get("anchor_text", "")).strip(),
                anchor_src=str(s.get("anchor_src", "")).strip(),
            )
            for i, s in enumerate(steps_data)
            if str(s.get("target", "")).strip()
        ]
        PageGuideStep.objects.bulk_create(objs)
        return DetailResponse(msg=f"已保存 {len(objs)} 个步骤")
