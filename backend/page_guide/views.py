"""页面引导：配置写入沿用菜单 API 权限，播放与记录只作用当前用户。"""
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.permissions import BasePermission, IsAuthenticated

from dvadmin.utils.json_response import DetailResponse, ErrorResponse
from dvadmin.utils.permission import has_api_permission
from dvadmin.utils.soft_delete_viewset import SoftDeleteViewSet
from page_guide.contracts import GuideCompleteInput, GuideStepsInput, configuration_errors, guide_revision, validate_route
from page_guide.models import PageGuideStep, PageGuideTour, PageGuideUserRecord
from page_guide.serializers import PageGuideTourCreateUpdateSerializer, PageGuideTourSerializer


def can_edit(user, pk=1):
    return has_api_permission(user, f"/api/page_guide/tours/{pk}/", "PUT")


class GuideManagementPermission(BasePermission):
    def has_permission(self, request, view):
        pk = view.kwargs.get("pk", 1)
        return can_edit(request.user, pk) or has_api_permission(request.user, request.path, request.method) or (view.action == "preview" and has_api_permission(request.user, f"/api/page_guide/tours/{pk}/", "GET"))


class PageGuideTourViewSet(SoftDeleteViewSet):
    queryset = PageGuideTour.objects.prefetch_related("steps")
    serializer_class = PageGuideTourSerializer
    create_serializer_class = PageGuideTourCreateUpdateSerializer
    update_serializer_class = PageGuideTourCreateUpdateSerializer
    search_fields = ["name", "code", "route"]
    filterset_fields = ["is_enabled"]
    extra_filter_class = []

    def create(self, request, *args, **kwargs):
        if not isinstance(request.data, dict):
            raise serializers.ValidationError("引导配置必须是对象")
        serializer = self.get_serializer(data=request.data, request=request)
        serializer.is_valid(raise_exception=True)
        tour = serializer.save()
        return DetailResponse(data=PageGuideTourSerializer(tour).data, msg="草稿已创建")

    @action(detail=False, methods=["get"], permission_classes=[IsAuthenticated])
    def capabilities(self, request):
        return DetailResponse(data={
            "create": has_api_permission(request.user, "/api/page_guide/tours/", "POST"),
            "edit": can_edit(request.user),
            "steps": can_edit(request.user) or has_api_permission(request.user, "/api/page_guide/tours/1/save_steps/", "POST"),
            "reset": can_edit(request.user) or has_api_permission(request.user, "/api/page_guide/tours/1/reset/", "POST"),
            "delete": has_api_permission(request.user, "/api/page_guide/tours/1/", "DELETE"),
            "preview": can_edit(request.user) or has_api_permission(request.user, "/api/page_guide/tours/1/preview/", "GET") or has_api_permission(request.user, "/api/page_guide/tours/1/", "GET"),
        })

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        if not isinstance(request.data, dict):
            raise serializers.ValidationError("引导配置必须是对象")
        self.get_object()
        tour = PageGuideTour.objects.select_for_update().prefetch_related("steps").get(pk=kwargs["pk"])
        base = request.data.get("base_revision") if isinstance(request.data, dict) else None
        if base is not None and base != guide_revision(tour):
            return ErrorResponse(msg="配置已被其他人修改，请刷新后重试", code=409, status=409)
        serializer = self.get_serializer(tour, data=request.data, partial=True, request=request)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return DetailResponse(data=PageGuideTourSerializer(self.get_queryset().get(pk=tour.pk)).data, msg="已保存")

    @action(detail=False, methods=["get"], permission_classes=[IsAuthenticated])
    def active(self, request):
        path = (request.query_params.get("path") or "").strip()
        if path:
            try:
                validate_route(path)
            except serializers.ValidationError:
                return ErrorResponse(msg="当前页面路径不合法")
        prefixes = {"*"}
        if path:
            prefixes.add("/")
            parts = path.strip("/").split("/")
            prefixes.update("/" + "/".join(parts[:index]) for index in range(1, len(parts) + 1))
        records = dict(PageGuideUserRecord.objects.filter(user=request.user).values_list("tour_id", "revision"))
        tours = self.get_queryset().filter(is_enabled=True, route__in=prefixes).order_by("sort", "id")
        for tour in tours:
            if configuration_errors(tour):
                continue
            first = next(iter(tour.steps.all()), None)
            if first and first.route and first.route != path:
                continue
            revision = guide_revision(tour)
            if tour.pk in records and records[tour.pk] in ("", revision):
                continue
            return DetailResponse(data=PageGuideTourSerializer(tour).data)
        return DetailResponse(data=None, msg="无待展示引导")

    @action(detail=False, methods=["post"], permission_classes=[IsAuthenticated])
    @transaction.atomic
    def complete(self, request):
        payload = GuideCompleteInput(data=request.data)
        payload.is_valid(raise_exception=True)
        values = payload.validated_data
        tour = PageGuideTour.objects.select_for_update().filter(pk=values["tour_id"], is_enabled=True).prefetch_related("steps").first()
        if tour is None or configuration_errors(tour):
            return ErrorResponse(msg="引导不存在或已下线", code=404, status=404)
        revision = guide_revision(tour)
        if values.get("revision", revision) != revision:
            return ErrorResponse(msg="引导已更新，本次旧版本的播放结果未写入", code=409, status=409)
        record, created = PageGuideUserRecord.objects.get_or_create(
            tour=tour, user=request.user,
            defaults={"revision": revision, "outcome": values["outcome"]},
        )
        if not created and record.revision != revision:
            record.revision, record.outcome, record.done_at = revision, values["outcome"], timezone.now()
            record.save(update_fields=["revision", "outcome", "done_at"])
        return DetailResponse(data={"outcome": record.outcome, "revision": record.revision}, msg="已记录播放结果")

    @action(detail=True, methods=["get"], permission_classes=[IsAuthenticated, GuideManagementPermission])
    def preview(self, request, pk=None):
        return DetailResponse(data=PageGuideTourSerializer(self.get_object()).data)

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated, GuideManagementPermission])
    @transaction.atomic
    def reset(self, request, pk=None):
        self.get_object()
        count, _ = PageGuideUserRecord.objects.filter(tour_id=pk).delete()
        return DetailResponse(msg=f"已清空 {count} 条播放记录，重新推送")

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated, GuideManagementPermission])
    @transaction.atomic
    def save_steps(self, request, pk=None):
        self.get_object()
        payload = GuideStepsInput(data=request.data)
        payload.is_valid(raise_exception=True)
        tour = PageGuideTour.objects.select_for_update().prefetch_related("steps").get(pk=pk)
        if tour.is_enabled:
            return ErrorResponse(msg="请先下线引导，再编辑步骤并重新发布", code=409, status=409)
        if payload.validated_data.get("base_revision", guide_revision(tour)) != guide_revision(tour):
            return ErrorResponse(msg="配置已被其他人修改，请重新加载后再保存", code=409, status=409)
        PageGuideStep.objects.filter(tour=tour).delete()
        PageGuideStep.objects.bulk_create([
            PageGuideStep(tour=tour, order=index + 1, **step)
            for index, step in enumerate(payload.validated_data["steps"])
        ])
        tour.save(update_fields=["update_datetime"])
        tour = self.get_queryset().get(pk=pk)
        return DetailResponse(data=PageGuideTourSerializer(tour).data, msg="步骤已保存")
