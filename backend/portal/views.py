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

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.views import APIView

from dvadmin.utils.json_response import DetailResponse, ErrorResponse
from dvadmin.utils.soft_delete_viewset import SoftDeleteViewSet
from dvadmin.utils.permission import has_api_permission
from portal.contracts import existing_or_current, fingerprint, runtime_from_template, runtime_payload, type_revision, validate_contract_config
from portal.publishing import prepare_publish, release_contract_state, type_impact, validate_release_bindings
from portal.models import (
    PortalAuditLog,
    PortalPage,
    PortalPageLayoutRevision,
    PortalPageRelease,
    PortalUserLayout,
    PortalUserWidget,
    PortalWidgetInstance,
    PortalWidgetType,
)
from portal.serializers import (
    PortalAuditLogSerializer,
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
from portal.template_cache import get_portal_template, invalidate_portal_template
from portal.rollout import evaluate_home_rollout
from portal.schema import user_editable_schema
from portal.visibility import visible_template_instances, visible_widget_instances
from portal.validation import MAX_LAYOUT_ITEMS, validate_layout_values
from portal.topics import DRAFT_SUFFIX, TopicCreateSerializer, TopicReadSerializer, TopicSettingsSerializer, is_topic_code, topic_pages, visible_topics

logger = logging.getLogger(__name__)

INSTANCE_COPY_FIELDS = (
    "widget_type_id",
    "bound_contract",
    "title",
    "chrome",
    "config",
    "data_adapter",
    "scope_type",
    "slot",
    "sort",
    "x",
    "y",
    "w",
    "h",
    "status",
)
INSTANCE_UPDATE_FIELDS = (
    "widget_type",
    "bound_contract",
    "title",
    "chrome",
    "config",
    "data_adapter",
    "scope_type",
    "slot",
    "sort",
    "x",
    "y",
    "w",
    "h",
    "status",
    "is_deleted",
    "update_datetime",
)


def _portal_page_version(page):
    """以页面和模板实例的最新更新时间作为个人保存的轻量版本号。"""

    latest_instance = PortalWidgetInstance.objects.filter(page=page).aggregate(
        latest=Max("update_datetime")
    ).get("latest")
    candidates = [value for value in (page.update_datetime, latest_instance) if value is not None]
    stamp = max(candidates).isoformat() if candidates else ""
    definitions = set()
    for instance in PortalWidgetInstance.objects.filter(page=page).select_related("widget_type"):
        wt = instance.widget_type
        revision = type_revision(wt) if page.code.endswith(DRAFT_SUFFIX) or not instance.bound_contract else ""
        definitions.add((wt.pk, wt.status, wt.is_deleted, revision))
    return fingerprint({"stamp": stamp, "types": sorted(definitions)})


def _draft_page_code(page_code):
    return f"{page_code}{DRAFT_SUFFIX}"


def _managed_pages(code):
    if code == "home":
        return PortalPage.objects.filter(code=code, status=1)
    if is_topic_code(code):
        return PortalPage.objects.filter(code=code)
    return PortalPage.objects.none()


def _copy_instance_values(instance):
    return {field: getattr(instance, field) for field in INSTANCE_COPY_FIELDS}


def _sync_instance_scope(source, target):
    target.target_dept.set(source.target_dept.all())
    target.target_role.set(source.target_role.all())


def _page_snapshot(page):
    instances = []
    for instance in PortalWidgetInstance.all_objects.filter(page=page).order_by("id"):
        values = _copy_instance_values(instance)
        values.update(
            {
                "id": instance.id,
                "is_deleted": instance.is_deleted,
                "target_dept_ids": list(instance.target_dept.values_list("id", flat=True)),
                "target_role_ids": list(instance.target_role.values_list("id", flat=True)),
            }
        )
        instances.append(values)
    return {
        "snapshot_format": 2,
        "page": {
            "name": page.name,
            "layout_mode": page.layout_mode,
            "layout_config": page.layout_config or {},
            "bgcolor": page.bgcolor,
            "styleid": page.styleid,
            "is_remember_tab": page.is_remember_tab,
            "status": page.status,
            "sort": page.sort,
        },
        "instances": instances,
    }


def _clone_page_to_draft(page, request):
    draft_code = _draft_page_code(page.code)
    draft = PortalPage.all_objects.filter(code=draft_code).first()
    if draft is not None:
        if draft.is_deleted:
            PortalPage.all_objects.filter(id=draft.id).update(is_deleted=False, update_datetime=timezone.now())
            draft.refresh_from_db()
        return draft, False

    user = request.user if getattr(request.user, "is_authenticated", False) else None
    draft = PortalPage.objects.create(
        name=page.name if is_topic_code(page.code) else f"{page.name}（草稿）"[:64],
        code=draft_code,
        layout_mode=page.layout_mode,
        layout_config=page.layout_config or {},
        bgcolor=page.bgcolor,
        styleid=page.styleid,
        is_remember_tab=page.is_remember_tab,
        status=1,
        sort=page.sort,
        creator=user,
    )
    for source in PortalWidgetInstance.objects.filter(page=page).select_related("widget_type"):
        clone = PortalWidgetInstance.objects.create(
            page=draft,
            source_instance=source,
            creator=user,
            **_copy_instance_values(source),
        )
        _sync_instance_scope(source, clone)
    _write_portal_audit(
        request,
        action="draft_create",
        target_type="page",
        target_id=page.code,
        summary=f"创建门户草稿：{page.name}",
        page=page,
        after={"draft_code": draft.code},
    )
    return draft, True


def _update_instance_from_draft(source, target, values):
    for field, value in values.items():
        setattr(target, field, value)
    target.is_deleted = False
    target.save(update_fields=INSTANCE_UPDATE_FIELDS)


def _publish_draft(page, draft, request, prepared, removed_ids):
    live_instances = {
        instance.id: instance
        for instance in PortalWidgetInstance.all_objects.filter(page=page)
    }
    for item in prepared:
        source = item["source"]
        target = live_instances.get(source.source_instance_id) if source.source_instance_id else None
        if source.is_deleted:
            if target is not None and not target.is_deleted:
                target.is_deleted = True
                target.save(update_fields=["is_deleted", "update_datetime"])
            continue
        if target is None:
            values = {**_copy_instance_values(source), "bound_contract": item["contract"], "config": item["config"]}
            target = PortalWidgetInstance.objects.create(page=page, **values)
            source.source_instance = target
            source.save(update_fields=["source_instance", "update_datetime"])
        else:
            values = {**_copy_instance_values(source), "bound_contract": item["contract"], "config": item["config"]}
            _update_instance_from_draft(source, target, values)
        target.target_dept.set(item["dept_ids"])
        target.target_role.set(item["role_ids"])
    for pk in removed_ids:
        target = live_instances.get(pk)
        if target is not None and not target.is_deleted:
            target.is_deleted = True
            target.save(update_fields=["is_deleted", "update_datetime"])

    for field in ("name", "layout_mode", "layout_config", "bgcolor", "styleid", "is_remember_tab", "sort"):
        setattr(page, field, getattr(draft, field))
    page.update_datetime = timezone.now()
    page.save(update_fields=["name", "layout_mode", "layout_config", "bgcolor", "styleid", "is_remember_tab", "sort", "update_datetime"])
    page.refresh_from_db()
    latest = PortalPageRelease.objects.filter(page=page).aggregate(latest=Max("version")).get("latest") or 0
    release = PortalPageRelease.objects.create(
        page=page,
        version=latest + 1,
        note=(request.data.get("note") or "管理员发布门户草稿")[:255],
        snapshot=_page_snapshot(page),
        creator=request.user if getattr(request.user, "is_authenticated", False) else None,
    )
    _write_portal_audit(
        request,
        action="page_publish",
        target_type="page",
        target_id=page.code,
        summary=f"发布门户草稿：{page.name}",
        page=page,
        after={"release_id": release.id, "version": release.version},
    )
    return release


def _restore_page_snapshot(page, snapshot):
    page_data = snapshot.get("page") or {}
    for field in ("name", "layout_mode", "layout_config", "bgcolor", "styleid", "is_remember_tab", "status", "sort"):
        if field == "status" and is_topic_code(page.code):
            continue  # 停用是即时运行策略，回滚内容不重新开启投放。
        if field in page_data:
            setattr(page, field, page_data[field])
    page.update_datetime = timezone.now()
    page.save(update_fields=["name", "layout_mode", "layout_config", "bgcolor", "styleid", "is_remember_tab", "status", "sort", "update_datetime"])

    existing = {instance.id: instance for instance in PortalWidgetInstance.all_objects.filter(page=page)}
    seen_ids = set()
    for item in snapshot.get("instances") or []:
        if not isinstance(item, dict) or not item.get("id") or not item.get("widget_type_id"):
            continue
        target = existing.get(item["id"])
        values = {field: item.get(field) for field in INSTANCE_COPY_FIELDS if field in item}
        values.setdefault("bound_contract", {})
        values["is_deleted"] = bool(item.get("is_deleted", False))
        if target is None:
            target = PortalWidgetInstance.objects.create(page=page, **values)
        else:
            for field, value in values.items():
                setattr(target, field, value)
            target.save(update_fields=[
                "widget_type" if field == "widget_type_id" else field
                for field in (*values.keys(), "update_datetime")
            ])
        target.target_dept.set(item.get("target_dept_ids") or [])
        target.target_role.set(item.get("target_role_ids") or [])
        seen_ids.add(target.id)
    for target in existing.values():
        if target.id not in seen_ids and not target.is_deleted:
            target.is_deleted = True
            target.save(update_fields=["is_deleted", "update_datetime"])


def _reset_draft_from_page(page, draft):
    for field in ("name", "layout_mode", "layout_config", "bgcolor", "styleid", "is_remember_tab", "status", "sort"):
        setattr(draft, field, getattr(page, field))
    if is_topic_code(page.code):
        draft.status = 1
    else:
        draft.name = f"{page.name}（草稿）"[:64]
    draft.update_datetime = timezone.now()
    draft.save(update_fields=["name", "layout_mode", "layout_config", "bgcolor", "styleid", "is_remember_tab", "status", "sort", "update_datetime"])
    PortalWidgetInstance.all_objects.filter(page=draft).delete()
    for source in PortalWidgetInstance.objects.filter(page=page).select_related("widget_type"):
        clone = PortalWidgetInstance.objects.create(
            page=draft,
            source_instance=source,
            creator=draft.creator,
            **_copy_instance_values(source),
        )
        _sync_instance_scope(source, clone)


def _layout_snapshot_items(page):
    """只快照实例布局字段，回滚不覆盖组件配置、权限和上下架状态。"""

    return list(
        PortalWidgetInstance.objects.filter(page=page).values(
            "id", "slot", "sort", "x", "y", "w", "h"
        )
    )


def _create_layout_revision(page, request, note):
    user = request.user if getattr(request.user, "is_authenticated", False) else None
    return PortalPageLayoutRevision.objects.create(
        page=page,
        page_version=_portal_page_version(page),
        layout_mode=page.layout_mode,
        layout_config=page.layout_config or {},
        items=_layout_snapshot_items(page),
        note=(note or "管理员保存排版")[:255],
        creator=user,
    )


def _write_portal_audit(request, *, action, target_type, target_id, summary, page=None, before=None, after=None):
    user = request.user if getattr(request.user, "is_authenticated", False) else None
    return PortalAuditLog.objects.create(
        page=page,
        action=action,
        target_type=target_type,
        target_id=str(target_id or ""),
        summary=(summary or "")[:255],
        before_data=before or {},
        after_data=after or {},
        creator=user,
    )


def _instance_audit_snapshot(instance):
    return {
        "id": instance.id,
        "page_id": instance.page_id,
        "widget_type_id": instance.widget_type_id,
        "title": instance.title,
        "status": instance.status,
        "scope_type": instance.scope_type,
        "slot": instance.slot,
        "sort": instance.sort,
        "x": instance.x,
        "y": instance.y,
        "w": instance.w,
        "h": instance.h,
    }


def _widget_type_audit_snapshot(instance):
    return {
        "id": instance.id,
        "code": instance.code,
        "name": instance.name,
        "status": instance.status,
        "allow_user_add": instance.allow_user_add,
        "sort": instance.sort,
        "contract_revision": type_revision(instance),
    }


# ==================== 管理端 CRUD（门户管理中心） ====================
class PortalReviewPermission(BasePermission):
    def has_permission(self, request, view):
        if view.action == "publish_review":
            return has_api_permission(request.user, "/api/portal/pages/publish-draft/", "POST") or has_api_permission(request.user, "/api/portal/pages/1/", "PUT")
        pk = view.kwargs.get("pk")
        return has_api_permission(request.user, f"/api/portal/widget-types/{pk}/", "PUT") or has_api_permission(request.user, request.path, request.method)


class PortalTopicPermission(BasePermission):
    def has_permission(self, request, view):
        if view.action == "topic_settings":
            return has_api_permission(request.user, f"/api/portal/pages/{view.kwargs['pk']}/", "PUT")
        if request.method in {"GET", "HEAD"}:
            return has_api_permission(request.user, "/api/portal/pages/", "GET") or has_api_permission(request.user, "/api/portal/pages/ensure-draft/", "POST")
        return has_api_permission(request.user, "/api/portal/pages/", "POST")



class PortalPageViewSet(SoftDeleteViewSet):
    queryset = PortalPage.objects.all()
    serializer_class = PortalPageSerializer
    create_serializer_class = PortalPageCreateUpdateSerializer
    update_serializer_class = PortalPageCreateUpdateSerializer
    search_fields = ["name", "code"]
    filterset_fields = ["layout_mode", "status"]
    renderer_classes = [JSONRenderer]
    extra_filter_class = []  # 门户模板全院一份，不按创建人部门过滤

    @action(detail=False, methods=["get", "post"], url_path="topics", permission_classes=[IsAuthenticated, PortalTopicPermission])
    def topics(self, request):
        if request.method in {"GET", "HEAD"}:
            pages = topic_pages().prefetch_related("target_role", "target_dept")
            return DetailResponse(data=TopicReadSerializer(pages, many=True).data)
        serializer = TopicCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if serializer.validated_data.get("copy_from") and not (
            has_api_permission(request.user, "/api/portal/pages/", "GET")
            or has_api_permission(request.user, "/api/portal/pages/ensure-draft/", "POST")
        ):
            return ErrorResponse(msg="无权读取复制来源", code=403, status=403)
        try:
            with transaction.atomic():
                copy_code = serializer.validated_data.pop("copy_from", None)
                source = _managed_pages(copy_code).select_for_update().first() if copy_code else None
                if copy_code and (
                    source is None or source.layout_mode != "slot"
                    or (source.code != "home" and not PortalPageRelease.objects.filter(page=source).exists())
                ):
                    raise ValidationError({"copy_from": "请选择已有正式版本的槽位页面作为复制来源"})
                page = serializer.save(
                    creator=request.user,
                    layout_config=source.layout_config if source else {"slots": [{"flag": "center", "size": "100%"}]},
                )
                if source:
                    page.scope_type = source.scope_type if source.code != "home" else 3
                    page.save(update_fields=["scope_type"])
                    page.target_role.set(source.target_role.all() if page.scope_type == 1 else [])
                    page.target_dept.set(source.target_dept.all() if page.scope_type == 2 else [])
                draft, _ = _clone_page_to_draft(page, request)
                if source:
                    for instance in PortalWidgetInstance.objects.filter(page=source):
                        values = _copy_instance_values(instance)
                        values["bound_contract"] = {}
                        copied = PortalWidgetInstance.objects.create(page=draft, creator=request.user, **values)
                        _sync_instance_scope(instance, copied)
                _write_portal_audit(request, action="topic_create", target_type="page", target_id=page.code,
                                    summary=f"新建专题门户：{page.name}", page=page, after={"copy_from": copy_code})
        except IntegrityError:
            if PortalPage.all_objects.filter(code__in=[serializer.validated_data["code"], _draft_page_code(serializer.validated_data["code"])]).exists():
                return ErrorResponse(msg="页面标识已被使用，请更换", code=409, status=409)
            raise
        page.has_release = False
        return DetailResponse(data=TopicReadSerializer(page).data)

    @action(detail=True, methods=["put"], url_path="topic-settings", permission_classes=[IsAuthenticated, PortalTopicPermission])
    @transaction.atomic
    def topic_settings(self, request, pk=None):
        page = topic_pages().select_for_update().filter(pk=pk).first()
        if page is None:
            return ErrorResponse(msg="专题门户不存在", code=404, status=404)
        before = TopicReadSerializer(page).data
        serializer = TopicSettingsSerializer(page, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        after = TopicReadSerializer(page).data
        _write_portal_audit(request, action="topic_settings", target_type="page", target_id=page.code,
                            summary=f"调整专题可见范围与状态：{page.name}", page=page, before=before, after=after)
        return DetailResponse(data=after)

    @action(detail=False, methods=["post"], url_path="ensure-draft")
    def ensure_draft(self, request):
        if not isinstance(request.data, dict):
            return ErrorResponse(msg="页面参数不合法", code=400, status=400)
        page_code = request.data.get("page_code", "home")
        with transaction.atomic():
            page = _managed_pages(page_code).select_for_update().first()
            if page is None:
                return ErrorResponse(msg="正式门户页面不存在或已停用", code=404, status=404)
            draft, created = _clone_page_to_draft(page, request)
        return DetailResponse(
            data={
                "draft": PortalPageSerializer(draft, context={"request": request}).data,
                "published": {"id": page.id, "code": page.code, "name": page.name, "status": page.status},
                "has_release": page.code == "home" or PortalPageRelease.objects.filter(page=page).exists(),
                "draft_version": _portal_page_version(draft),
                "published_version": _portal_page_version(page),
                "created": created,
            },
            msg="草稿已准备" if created else "草稿已加载",
        )

    @action(detail=False, methods=["get"], url_path="releases")
    def releases(self, request):
        page_code = request.query_params.get("page_code", "home")
        page = _managed_pages(page_code).first()
        if page is None:
            return ErrorResponse(msg="正式门户页面不存在或已停用", code=404, status=404)
        releases = PortalPageRelease.objects.filter(page=page).select_related("creator")[:30]
        return DetailResponse(
            data=[
                {
                    "id": release.id,
                    "version": release.version,
                    "note": release.note,
                    "published_at": release.published_at.isoformat() if release.published_at else "",
                    "creator_name": getattr(release.creator, "name", "") if release.creator else "",
                    "contract_state": release_contract_state(release.snapshot or {}),
                }
                for release in releases
            ]
        )

    @action(detail=False, methods=["post"], url_path="publish-review", permission_classes=[IsAuthenticated, PortalReviewPermission])
    def publish_review(self, request):
        if not isinstance(request.data, dict) or not isinstance(request.data.get("page_code", "home"), str):
            return ErrorResponse(msg="发布检查参数不合法", code=400, status=400)
        code = request.data.get("page_code", "home")
        page = _managed_pages(code).first()
        draft = PortalPage.objects.filter(code=_draft_page_code(code), status=1).first()
        if page is None or draft is None:
            return ErrorResponse(msg="正式页面或草稿不存在", code=404, status=404)
        report, _, _ = prepare_publish(page, draft)
        return DetailResponse(data={**report, "draft_version": _portal_page_version(draft)})

    @action(detail=False, methods=["post"], url_path="publish-draft")
    def publish_draft(self, request):
        if not isinstance(request.data, dict) or not isinstance(request.data.get("page_code", "home"), str):
            return ErrorResponse(msg="发布参数不合法", code=400, status=400)
        if request.data.get("note") is not None and not isinstance(request.data["note"], str):
            return ErrorResponse(msg="发布说明必须是文本", code=400, status=400)
        page_code = request.data.get("page_code", "home")
        expected_version = request.data.get("draft_version", "")
        with transaction.atomic():
            page = _managed_pages(page_code).select_for_update().first()
            draft = PortalPage.objects.select_for_update().filter(code=_draft_page_code(page_code), status=1).first()
            if page is None or draft is None:
                return ErrorResponse(msg="正式页面或草稿不存在，请先准备草稿", code=404, status=404)
            current_version = _portal_page_version(draft)
            if expected_version and expected_version != current_version:
                return ErrorResponse(msg="草稿已被其他管理员更新，请刷新后再发布", code=409, status=409)
            report, prepared, removed_ids = prepare_publish(page, draft, lock_types=True)
            if request.data.get("review_token") is not None and request.data["review_token"] != report["review_token"]:
                return ErrorResponse(msg="草稿、可见范围或组件定义已变化，请重新检查后发布", code=409, status=409)
            if report["errors"]:
                return ErrorResponse(data=report, msg="草稿配置尚不能发布，请先修正检查项", code=400, status=400)
            release = _publish_draft(page, draft, request, prepared, removed_ids)
        return DetailResponse(
            data={
                "release_id": release.id,
                "version": release.version,
                "page_version": _portal_page_version(page),
                "draft_version": _portal_page_version(draft),
            },
            msg=f"门户草稿已发布 v{release.version}",
        )

    @action(detail=False, methods=["post"], url_path="rollback-release")
    def rollback_release(self, request):
        if not isinstance(request.data, dict):
            return ErrorResponse(msg="回滚参数不合法", code=400, status=400)
        page_code = request.data.get("page_code", "home")
        release_id = request.data.get("release_id")
        expected_version = request.data.get("page_version", "")
        with transaction.atomic():
            page = _managed_pages(page_code).select_for_update().first()
            if page is None:
                return ErrorResponse(msg="正式门户页面不存在或已停用", code=404, status=404)
            release = PortalPageRelease.objects.filter(page=page, id=release_id).first()
            if release is None:
                return ErrorResponse(msg="发布版本不存在或不属于当前页面", code=404, status=404)
            if expected_version and expected_version != _portal_page_version(page):
                return ErrorResponse(msg="正式门户已发生变化，请刷新发布历史后再回滚", code=409, status=409)
            validate_release_bindings(release.snapshot or {})
            _restore_page_snapshot(page, release.snapshot or {})
            draft, _ = _clone_page_to_draft(page, request)
            _reset_draft_from_page(page, draft)
            latest = PortalPageRelease.objects.filter(page=page).aggregate(latest=Max("version")).get("latest") or 0
            rollback_release = PortalPageRelease.objects.create(
                page=page,
                version=latest + 1,
                note=f"回滚到 v{release.version}",
                snapshot=_page_snapshot(page),
                creator=request.user if getattr(request.user, "is_authenticated", False) else None,
            )
            _write_portal_audit(
                request,
                action="page_publish_rollback",
                target_type="page",
                target_id=page.code,
                summary=f"回滚门户发布版本：v{release.version}",
                page=page,
                after={"release_id": rollback_release.id, "source_release_id": release.id},
            )
        return DetailResponse(
            data={"release_id": rollback_release.id, "version": rollback_release.version, "contract_state": release_contract_state(rollback_release.snapshot)},
            msg=f"已回滚到门户发布版本 v{release.version}",
        )

    @action(detail=True, methods=["get"], url_path="layout-revisions")
    def layout_revisions(self, request, pk=None):
        page = self.get_object()
        revisions = PortalPageLayoutRevision.objects.filter(page=page).select_related("creator")[:20]
        data = [
            {
                "id": revision.id,
                "page_version": revision.page_version,
                "layout_mode": revision.layout_mode,
                "note": revision.note,
                "created_at": revision.create_datetime.isoformat() if revision.create_datetime else "",
                "creator_name": getattr(revision.creator, "name", "") if revision.creator else "",
            }
            for revision in revisions
        ]
        return DetailResponse(data=data)

    @action(detail=True, methods=["post"], url_path="rollback-layout")
    def rollback_layout(self, request, pk=None):
        page = self.get_object()
        revision_id = request.data.get("revision_id")
        revision = PortalPageLayoutRevision.objects.filter(page=page, id=revision_id).first()
        if revision is None:
            return ErrorResponse(msg="布局快照不存在或不属于当前页面", code=404, status=404)

        expected_version = request.data.get("page_version", "")
        current_version = _portal_page_version(page)
        if expected_version and expected_version != current_version:
            return ErrorResponse(
                msg="门户模板已发生变化，请刷新历史版本后再回滚",
                code=409,
                status=409,
            )

        layout_fields = ("slot", "sort", "x", "y", "w", "h")
        with transaction.atomic():
            before_items = _layout_snapshot_items(page)
            _create_layout_revision(page, request, "回滚前自动快照")
            for item in revision.items or []:
                if not isinstance(item, dict) or not item.get("id"):
                    continue
                changes = {field: item[field] for field in layout_fields if field in item}
                if changes:
                    PortalWidgetInstance.objects.filter(id=item["id"], page=page).update(
                        **changes, update_datetime=timezone.now()
                    )
            PortalPage.objects.filter(id=page.id).update(
                layout_mode=revision.layout_mode,
                layout_config=revision.layout_config or {},
                update_datetime=timezone.now(),
            )
            _write_portal_audit(
                request,
                action="layout_rollback",
                target_type="page",
                target_id=page.code,
                summary=f"回滚门户排版：{page.name}",
                page=page,
                before={"items": before_items},
                after={"revision_id": revision.id, "items": revision.items or []},
            )

        invalidate_portal_template(page.id)
        page.refresh_from_db()
        return DetailResponse(
            data={"revision_id": revision.id, "page_version": _portal_page_version(page)},
            msg="布局已回滚",
        )


class PortalAuditLogViewSet(SoftDeleteViewSet):
    queryset = PortalAuditLog.objects.select_related("page", "creator").all()
    serializer_class = PortalAuditLogSerializer
    search_fields = ["summary", "target_id", "target_type"]
    filterset_fields = ["action", "target_type"]
    renderer_classes = [JSONRenderer]
    extra_filter_class = []
    http_method_names = ["get", "head", "options"]

    def get_queryset(self):
        queryset = super().get_queryset()
        page_id = self.request.query_params.get("page_id")
        if page_id:
            queryset = queryset.filter(page_id=page_id)
        return queryset


class PortalWidgetTypeViewSet(SoftDeleteViewSet):
    queryset = PortalWidgetType.objects.all()
    serializer_class = PortalWidgetTypeSerializer
    create_serializer_class = PortalWidgetTypeCreateUpdateSerializer
    update_serializer_class = PortalWidgetTypeCreateUpdateSerializer
    impact_serializer_class = PortalWidgetTypeCreateUpdateSerializer
    search_fields = ["name", "code"]
    filterset_fields = ["category", "status", "allow_user_add"]
    renderer_classes = [JSONRenderer]
    extra_filter_class = []

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        if not isinstance(request.data, dict):
            return ErrorResponse(msg="组件定义必须是对象", code=400, status=400)
        self.get_object()
        instance = self.get_queryset().select_for_update().get(pk=kwargs["pk"])
        base = request.data.get("base_contract_revision")
        if base is not None and base != type_revision(instance):
            return ErrorResponse(msg="组件定义已变化，请刷新后重新检查影响", code=409, status=409)
        definition_version = instance.update_datetime.isoformat() if instance.update_datetime else ""
        if request.data.get("base_definition_version", definition_version) != definition_version:
            return ErrorResponse(msg="组件管理配置已变化，请刷新后重试", code=409, status=409)
        serializer = self.get_serializer(instance, data=request.data, partial=True, request=request)
        serializer.is_valid(raise_exception=True)
        if type_revision(instance, serializer.validated_data) != type_revision(instance):
            impact = type_impact(instance, serializer.validated_data)
            if request.data.get("impact_token") is not None and request.data["impact_token"] != impact["impact_token"]:
                return ErrorResponse(msg="组件引用或配置已变化，请重新检查影响", code=409, status=409)
            if impact["blocking_count"]:
                return ErrorResponse(data=impact, msg="存在不兼容的未绑定组件，请先冻结旧契约或修正配置", code=409, status=409)
        self.perform_update(serializer)
        return DetailResponse(data=PortalWidgetTypeSerializer(instance).data, msg="组件定义已更新，已绑定实例保持原契约")

    @action(detail=True, methods=["post"], url_path="impact", permission_classes=[IsAuthenticated, PortalReviewPermission])
    def impact(self, request, pk=None):
        if not isinstance(request.data, dict):
            return ErrorResponse(msg="候选组件定义必须是对象", code=400, status=400)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=True, request=request)
        serializer.is_valid(raise_exception=True)
        return DetailResponse(data=type_impact(instance, serializer.validated_data))

    def perform_update(self, serializer):
        before = _widget_type_audit_snapshot(serializer.instance)
        instance = serializer.save()
        _write_portal_audit(
            self.request,
            action="widget_type_update",
            target_type="widget_type",
            target_id=instance.id,
            summary=f"修改组件类型：{instance.name}",
            before=before,
            after=_widget_type_audit_snapshot(instance),
        )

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
                "contract_revision": type_revision(t),
                # 组件市场只暴露个人可配置字段，管理员字段仍留在管理端契约中。
                "config_schema": user_editable_schema(t.config_schema),
                "user_config_schema": user_editable_schema(t.config_schema),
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
    filterset_fields = ["widget_type", "slot", "status", "scope_type"]
    renderer_classes = [JSONRenderer]
    extra_filter_class = []  # 可见范围走 scope_type，不走部门数据权限

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action == "list" and "page_id" in self.request.query_params:
            page_id = self.request.query_params["page_id"]
            if not page_id.isascii() or not page_id.isdecimal() or len(page_id) > 18:
                raise ValidationError({"page_id": "页面 ID 不合法"})
            return queryset.filter(page_id=int(page_id))
        return queryset

    def perform_create(self, serializer):
        instance = serializer.save()
        PortalPage.objects.filter(id=instance.page_id).update(update_datetime=timezone.now())
        _write_portal_audit(
            self.request,
            action="instance_create",
            target_type="widget_instance",
            target_id=instance.id,
            summary=f"新增门户卡片：{instance.title}",
            page=instance.page,
            after=_instance_audit_snapshot(instance),
        )

    def perform_update(self, serializer):
        before = _instance_audit_snapshot(serializer.instance)
        instance = serializer.save()
        PortalPage.objects.filter(id=instance.page_id).update(update_datetime=timezone.now())
        _write_portal_audit(
            self.request,
            action="instance_update",
            target_type="widget_instance",
            target_id=instance.id,
            summary=f"修改门户卡片：{instance.title}",
            page=instance.page,
            before=before,
            after=_instance_audit_snapshot(instance),
        )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        before = _instance_audit_snapshot(instance)
        page = instance.page
        instance.delete()
        PortalPage.objects.filter(id=page.id).update(update_datetime=timezone.now())
        _write_portal_audit(
            request,
            action="instance_delete",
            target_type="widget_instance",
            target_id=instance.id,
            summary=f"删除门户卡片：{instance.title}",
            page=page,
            before=before,
            after={"is_deleted": True},
        )
        return DetailResponse(data=[], msg="删除成功")

    @action(detail=False, methods=["put"], url_path="batch_layout")
    def batch_layout(self, request):
        """管理端排版落盘：批量更新布局字段（slot+sort 或 x/y/w/h，两档通用）。

        items: [{"id": 1, "slot": "left", "sort": 2}] 或 [{"id": 1, "x": 0, "y": 4, "w": 4, "h": 4}]
        只更新报文里出现的字段，未出现的不动。
        """
        items = request.data.get("items", [])
        if not isinstance(items, list) or len(items) > MAX_LAYOUT_ITEMS:
            return ErrorResponse(msg=f"布局项必须是最多 {MAX_LAYOUT_ITEMS} 项的数组", code=400, status=400)
        if not items:
            return DetailResponse(data={"updated": 0}, msg="没有需要保存的布局")

        fields = ("slot", "sort", "x", "y", "w", "h")
        ids = []
        for it in items:
            if not isinstance(it, dict):
                return ErrorResponse(msg="布局项必须是对象", code=400, status=400)
            inst_id = it.get("id")
            if not inst_id:
                return ErrorResponse(msg="布局项缺少实例 ID", code=400, status=400)
            ids.append(inst_id)

        if len(set(ids)) != len(ids):
            return ErrorResponse(msg="布局项不能包含重复实例", code=400, status=400)

        instances = list(
            PortalWidgetInstance.objects.select_related("page").filter(id__in=ids)
        )
        by_id = {instance.id: instance for instance in instances}
        if len(by_id) != len(ids):
            return ErrorResponse(msg="部分组件实例不存在或已下架", code=400, status=400)
        page_ids = {instance.page_id for instance in instances}
        if len(page_ids) != 1:
            return ErrorResponse(msg="一次只能保存同一门户页面的布局", code=400, status=400)

        page = instances[0].page
        page_id = request.data.get("page_id")
        if page_id is not None and str(page_id) != str(page.id):
            return ErrorResponse(msg="布局页面与组件实例不一致", code=400, status=400)

        expected_version = request.data.get("page_version", "")
        current_version = _portal_page_version(page)
        if expected_version and expected_version != current_version:
            return ErrorResponse(
                msg="管理员模板已被其他人更新，请刷新页面后重新保存",
                code=409,
                status=409,
            )

        changes_by_id = {}
        for item in items:
            changes = {field: item[field] for field in fields if field in item}
            if changes:
                try:
                    validate_layout_values(changes, page=page)
                except ValidationError as exc:
                    return ErrorResponse(msg=str(exc.detail), code=400, status=400)
                changes_by_id[item["id"]] = changes

        if not changes_by_id:
            return DetailResponse(data={"updated": 0}, msg="没有需要保存的布局")

        with transaction.atomic():
            revision = _create_layout_revision(page, request, request.data.get("note"))
            now = timezone.now()
            for inst_id, changes in changes_by_id.items():
                PortalWidgetInstance.objects.filter(id=inst_id, page=page).update(
                    **changes, update_datetime=now
                )
            PortalPage.objects.filter(id=page.id).update(update_datetime=now)
            _write_portal_audit(
                request,
                action="layout_save",
                target_type="page",
                target_id=page.code,
                summary=f"保存门户排版：{page.name}",
                page=page,
                before={"page_version": revision.page_version, "items": revision.items},
                after={"items": _layout_snapshot_items(page)},
            )

        invalidate_portal_template(page.id)
        page.refresh_from_db()
        return DetailResponse(
            data={
                "updated": len(changes_by_id),
                "revision_id": revision.id,
                "page_version": _portal_page_version(page),
            },
            msg="布局已保存",
        )


# ==================== 用户端 ====================


def _merged_chrome(widget_type, chrome):
    default_chrome = (
        widget_type.get("default_chrome")
        if isinstance(widget_type, dict)
        else widget_type.default_chrome
    )
    merged = dict(default_chrome) if isinstance(default_chrome, dict) else {}
    if isinstance(chrome, dict):
        merged.update(chrome)
    return merged


def _personalization_required(chrome):
    return isinstance(chrome, dict) and chrome.get("personalizationRequired") is True


class PortalHomeView(APIView):
    """首页结构接口：模板实例 → 个人覆盖（隐藏/位置）→ 个人自助组件，合并输出。

    未登录：只返回全员可见的模板实例（无个人层）。
    前端拿不到本接口数据时回退静态首页（00 规划 §4.3 降级）。
    """

    permission_classes = []
    renderer_classes = [JSONRenderer]

    def get(self, request):
        code = request.query_params.get("code", "home")
        preview = request.query_params.get("preview") == "draft"
        user = request.user if getattr(request.user, "is_authenticated", False) else None
        is_home = code in {"home", _draft_page_code("home")}
        if code == "home":
            page = _managed_pages(code).first()
            preview = False
        elif code.endswith(DRAFT_SUFFIX):
            live_code = code.removesuffix(DRAFT_SUFFIX)
            can_preview = user and (
                user.is_staff if is_home else has_api_permission(user, "/api/portal/pages/ensure-draft/", "POST")
            )
            if not preview or not can_preview or not _managed_pages(live_code).exists():
                return ErrorResponse(msg="门户页面不存在或无权预览", code=403, status=403)
            page = PortalPage.objects.filter(code=code, status=1).first()
        else:
            page = visible_topics(user).filter(code=code).first() if is_topic_code(code) else None
            if page is None:
                return ErrorResponse(msg="专题未发布、已停用或无权访问", code=403, status=403)
            preview = False
        if page is None:
            return DetailResponse(data=None, msg=f"页面 {code} 未配置或已停用")

        rollout = evaluate_home_rollout(page, user=user, preview=preview) if is_home else {"use_engine": True, "fallback_enabled": False}
        if not rollout["use_engine"]:
            return DetailResponse(
                data={
                    "page": None,
                    "widgets": [],
                    "degraded": {"suppressedTemplateCount": 0, "userWidgetCount": 0, "userWidgets": []},
                    "rollout": rollout,
                },
                msg="当前用户未进入门户引擎灰度范围",
            )

        template = get_portal_template(page)
        instances = visible_template_instances(user, template)

        overrides = {}
        if is_home and user is not None and not preview:
            visible_instance_ids = [item["id"] for item in instances]
            overrides = {
                o.instance_id: o
                for o in PortalUserLayout.objects.filter(user=user, instance_id__in=visible_instance_ids)
            }

        widgets = []
        hidden_widgets = []
        suppressed_template_count = 0
        legacy_contract_count = 0
        invalid_contract_count = 0
        for inst in instances:
            wt = inst["widget_type"]
            if wt["status"] != 1:  # 类型下架后存量实例不渲染（数据保留）
                suppressed_template_count += 1
                continue
            ov = overrides.get(inst["id"])
            required = _personalization_required(inst["chrome"])
            if ov is not None and ov.hidden and not required:
                hidden_widgets.append({
                    "id": inst["id"], "title": inst["title"], "source": "template",
                    "layout": {"slot": ov.slot or inst["slot"]},
                })
                continue
            resolved = runtime_from_template(inst, preview=preview)
            legacy_contract_count += resolved["runtime"]["state"] == "legacy"
            invalid_contract_count += resolved["runtime"]["state"] == "invalid"
            widgets.append({
                "id": inst["id"],
                "source": "template",
                "required": required,
                "type": resolved["type"],
                "title": inst["title"],
                "chrome": _merged_chrome(resolved, inst["chrome"]),
                "config": resolved["config"],
                "runtime": resolved["runtime"],
                "dataAdapter": inst["data_adapter"],
                "placeholder": inst["status"] == 2,
                "layout": {
                    "slot": (ov.slot if ov and ov.slot else inst["slot"]),
                    "sort": (ov.sort if ov and ov.sort is not None else inst["sort"]),
                    "x": (ov.x if ov and ov.x is not None else inst["x"]),
                    "y": (ov.y if ov and ov.y is not None else inst["y"]),
                    "w": (ov.w if ov and ov.w is not None else inst["w"]),
                    "h": (ov.h if ov and ov.h is not None else inst["h"]),
                },
            })

        suppressed_user_widgets = []
        if is_home and user is not None and not preview:
            for uw in PortalUserWidget.objects.filter(user=user).select_related("widget_type"):
                if uw.widget_type.status != 1 or uw.widget_type.is_deleted:
                    suppressed_user_widgets.append({
                        "id": uw.id,
                        "title": uw.title,
                        "widgetType": uw.widget_type.code,
                        "reason": "组件类型已下架，数据保留，重新上架后自动恢复",
                    })
                    continue
                resolved = runtime_payload(uw.widget_type, uw.bound_contract, uw.config)
                legacy_contract_count += resolved["runtime"]["state"] == "legacy"
                invalid_contract_count += resolved["runtime"]["state"] == "invalid"
                widgets.append({
                    "id": f"u{uw.id}",
                    "source": "user",
                    "type": resolved["type"],
                    "title": uw.title,
                    "chrome": _merged_chrome(resolved, uw.chrome),
                    "config": resolved["config"],
                    "runtime": resolved["runtime"],
                    "dataAdapter": "",
                    "placeholder": False,
                    "layout": {"slot": uw.slot, "sort": uw.sort, "x": uw.x, "y": uw.y, "w": uw.w, "h": uw.h},
                })

        data = {
            "rollout": rollout,
            "page": {
                **template["page"],
                "version": _portal_page_version(page),
                "preview": preview,
            },
            "widgets": widgets,
            "hiddenWidgets": hidden_widgets,
            "degraded": {
                "legacyContractCount": legacy_contract_count,
                "invalidContractCount": invalid_contract_count,
                "suppressedTemplateCount": suppressed_template_count,
                "userWidgetCount": len(suppressed_user_widgets),
                "userWidgets": suppressed_user_widgets,
            },
        }
        return DetailResponse(data=data)


class PortalTopicNavigationView(APIView):
    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    def get(self, request):
        return DetailResponse(data=list(visible_topics(request.user).values("code", "name")))


class PortalUserLayoutView(APIView):
    """个人布局覆盖保存（阶段 2.5 个人编辑态用，接口先行）。

    POST /api/portal/user-layout/  {
        "overrides":[{"instance":1,"slot":"left","sort":2,...,"hidden":false}],
        "user_widgets":[{"id":2,"slot":"right","sort":1}],
        "add_widgets":[{"widget_type":3,"title":"个人应用","slot":"right","sort":2}],
        "remove_widgets":[4]
    }
    - 每条 upsert 一条 (user, instance) 覆盖记录；hidden=true 表示个人移除；
    - 所有位置、隐藏、新增和移除在同一事务提交；
    - {"reset": true} 清空本人全部覆盖 + 个人组件（恢复默认布局）。
    """

    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    @transaction.atomic
    def post(self, request):
        if not isinstance(request.data, dict):
            return ErrorResponse(msg="个人布局格式不合法", code=400, status=400)
        if request.data.get("page_code", "home") != "home":
            return ErrorResponse(msg="仅首页支持个人布局", code=400, status=400)
        page = PortalPage.objects.select_for_update().filter(code="home", status=1).first()
        if page is None:
            return ErrorResponse(msg="门户页面不存在或已停用", code=404, status=404)

        expected_version = request.data.get("page_version")
        current_version = _portal_page_version(page)
        if expected_version and expected_version != current_version:
            return ErrorResponse(
                data={"page_version": current_version},
                msg="管理员模板已更新，请刷新首页后重新保存个人布局",
                code=409,
                status=409,
            )

        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        if request.data.get("reset"):
            deleted_layout = PortalUserLayout.objects.filter(user=request.user).delete()
            deleted_widget = PortalUserWidget.objects.filter(user=request.user).delete()
            return DetailResponse(
                data={"layout_cleared": deleted_layout[0], "widget_cleared": deleted_widget[0]},
                msg="已恢复默认布局",
            )

        overrides = request.data.get("overrides", [])
        if not isinstance(overrides, list) or len(overrides) > MAX_LAYOUT_ITEMS:
            return ErrorResponse(
                msg=f"一次最多保存 {MAX_LAYOUT_ITEMS} 个个人布局项",
                code=400,
                status=400,
            )

        fields = ("slot", "sort", "x", "y", "w", "h", "hidden")
        visible = dict(visible_widget_instances(request.user, page).values_list("id", "chrome"))
        validated_overrides = []
        for it in overrides:
            if not isinstance(it, dict):
                return ErrorResponse(msg="个人布局项格式不合法", code=400, status=400)
            inst_id = it.get("instance")
            if not inst_id:
                continue
            if type(inst_id) is not int or inst_id not in visible:
                return ErrorResponse(
                    msg="不能修改当前用户不可见的门户组件",
                    code=403,
                    status=403,
                )
            defaults = {f: it[f] for f in fields if f in it}
            if defaults.get("hidden") and _personalization_required(visible[inst_id]):
                return ErrorResponse(msg="全局必显卡片不能隐藏", code=400, status=400)
            try:
                validate_layout_values(defaults, page=page)
            except ValidationError as exc:
                return ErrorResponse(
                    data=exc.detail,
                    msg="个人布局参数不合法",
                    code=400,
                    status=400,
                )
            validated_overrides.append((inst_id, defaults))

        user_widgets = request.data.get("user_widgets", [])
        if not isinstance(user_widgets, list) or len(user_widgets) > MAX_LAYOUT_ITEMS:
            return ErrorResponse(
                msg=f"一次最多保存 {MAX_LAYOUT_ITEMS} 个个人组件位置",
                code=400,
                status=400,
            )

        user_widget_fields = ("slot", "sort", "x", "y", "w", "h")
        validated_user_widgets = []
        user_widget_ids = []
        for item in user_widgets:
            if not isinstance(item, dict):
                return ErrorResponse(msg="个人组件位置项格式不合法", code=400, status=400)
            widget_id = item.get("id")
            if isinstance(widget_id, bool) or not isinstance(widget_id, int) or widget_id <= 0:
                return ErrorResponse(msg="个人组件位置项缺少合法 id", code=400, status=400)
            if widget_id in user_widget_ids:
                return ErrorResponse(msg="个人组件位置项不能重复", code=400, status=400)
            defaults = {f: item[f] for f in user_widget_fields if f in item}
            if not defaults:
                return ErrorResponse(msg="个人组件位置项不能为空", code=400, status=400)
            try:
                validate_layout_values(defaults, page=page)
            except ValidationError as exc:
                return ErrorResponse(
                    data=exc.detail,
                    msg="个人组件位置参数不合法",
                    code=400,
                    status=400,
                )
            user_widget_ids.append(widget_id)
            validated_user_widgets.append((widget_id, defaults))

        remove_ids = request.data.get("remove_widgets", [])
        additions = request.data.get("add_widgets", [])
        if (
            not isinstance(remove_ids, list) or len(remove_ids) > MAX_LAYOUT_ITEMS
            or any(type(item) is not int or item <= 0 for item in remove_ids)
            or len(remove_ids) != len(set(remove_ids)) or set(user_widget_ids).intersection(remove_ids)
            or not isinstance(additions, list) or len(additions) > MAX_LAYOUT_ITEMS
            or any(not isinstance(item, dict) for item in additions)
        ):
            return ErrorResponse(msg="个人组件变更格式不合法", code=400, status=400)

        affected_ids = set(user_widget_ids).union(remove_ids)
        locked_widgets = {
            widget.id: widget for widget in PortalUserWidget.objects.select_for_update().filter(
                user=request.user, id__in=affected_ids
            )
        }
        if set(locked_widgets) != affected_ids:
            return ErrorResponse(
                msg="只能修改自己的个人组件或组件不存在",
                code=403,
                status=403,
            )

        for widget_id in remove_ids:
            locked_widgets[widget_id].delete()
        allowed_fields = ("widget_type", "title", "slot", "sort", "x", "y", "w", "h")
        for item in additions:
            serializer = PortalUserWidgetCreateUpdateSerializer(
                data={field: item[field] for field in allowed_fields if field in item},
                context={"request": request},
            )
            if not serializer.is_valid():
                transaction.set_rollback(True)
                return ErrorResponse(data=serializer.errors, msg="无法添加组件，请检查是否已下架或达到上限", code=400, status=400)
            serializer.save(user=request.user)
        for inst_id, defaults in validated_overrides:
            PortalUserLayout.objects.update_or_create(user=request.user, instance_id=inst_id, defaults=defaults)
        for widget_id, defaults in validated_user_widgets:
            widget = locked_widgets[widget_id]
            for field, value in defaults.items():
                setattr(widget, field, value)
            widget.save(update_fields=[*defaults.keys(), "update_datetime"])
        return DetailResponse(
            data={"saved": len(validated_overrides), "user_widgets_updated": len(validated_user_widgets)},
            msg="布局已保存",
        )


class PortalUserWidgetViewSet(SoftDeleteViewSet):
    """个人自助组件管理（只动自己的；管理员实例走 PortalWidgetInstanceViewSet）。"""

    serializer_class = PortalUserWidgetSerializer
    create_serializer_class = PortalUserWidgetCreateUpdateSerializer
    update_serializer_class = PortalUserWidgetCreateUpdateSerializer
    filterset_fields = ["widget_type"]
    renderer_classes = [JSONRenderer]
    permission_classes = [IsAuthenticated]
    extra_filter_class = []  # 已按 user 过滤，不再叠部门权限

    def get_queryset(self):
        if self.request.user.is_superuser:
            return PortalUserWidget.objects.select_related("widget_type", "user").all()
        return PortalUserWidget.objects.filter(user=self.request.user).select_related("widget_type")

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        return super().create(request, *args, **kwargs)

    @action(detail=True, methods=["post"], url_path="config")
    def save_config(self, request, pk=None):
        """个人组件配置保存（自助编辑用，如 app-shortcuts 的 appIds 排序/增删）。

        不用 PATCH：dvadmin DataLevelPermissionsFilter 的 methodList 不含 PATCH 会直接
        ValueError；PUT 全量又要前端回传全部字段。专用动作最干净。
        """
        obj = self.get_object()
        if not isinstance(request.data, dict):
            return ErrorResponse(msg="组件配置必须是对象", code=400, status=400)
        if not request.user.is_superuser and obj.user_id != request.user.id:
            return ErrorResponse(msg="只能修改自己的组件")
        try:
            binding = existing_or_current(obj.widget_type, obj.bound_contract)
            obj.config = validate_contract_config(binding, request.data.get("config", {}), user_scope=True)
            obj.bound_contract = binding
        except ValidationError as exc:
            return ErrorResponse(
                data=exc.detail,
                msg="组件配置不合法",
                code=400,
                status=400,
            )
        obj.save(update_fields=["config", "bound_contract", "update_datetime"])
        return DetailResponse(data={"id": obj.id, "config": obj.config}, msg="配置已保存")
