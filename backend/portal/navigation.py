"""门户菜单仅保存来源引用，每次展示时重新应用来源权限。"""
import re
from urllib.parse import urlsplit

from django.db import transaction
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.views import APIView

from dvadmin.system.menu_visibility import authorized_web_menus
from dvadmin.utils.json_response import DetailResponse, ErrorResponse
from dvadmin.utils.permission import has_api_permission
from portal.contracts import fingerprint
from portal.models import PortalAuditLog, PortalPage
from portal.topics import visible_topics
from sso_apps.visibility import visible_sso_apps

INTERNAL_PATH = re.compile(r"/[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*/?")


class NavigationReference(serializers.Serializer):
    kind = serializers.ChoiceField(choices=("topic", "menu", "app"))
    id = serializers.IntegerField(min_value=1, max_value=2**63 - 1)


class NavigationGroup(serializers.Serializer):
    name = serializers.CharField(max_length=40)
    placement = serializers.ChoiceField(choices=("menu", "shortcuts"))
    items = NavigationReference(many=True, allow_empty=False, max_length=20)


class NavigationUpdate(serializers.Serializer):
    version = serializers.RegexField(regex=r"^[a-f0-9]{64}$")
    groups = NavigationGroup(many=True, max_length=12, allow_null=True)

    def validate_groups(self, groups):
        if groups is None:
            return None
        seen_groups, seen_refs = set(), set()
        for group in groups:
            placement = group["placement"]
            group_key = (placement, group["name"].casefold())
            if group_key in seen_groups:
                raise serializers.ValidationError("同一位置的分组名称不能重复")
            seen_groups.add(group_key)
            for item in group["items"]:
                key = (placement, item["kind"], item["id"])
                if key in seen_refs:
                    raise serializers.ValidationError("同一位置不能重复引用入口")
                seen_refs.add(key)
        if len(seen_refs) > 100:
            raise serializers.ValidationError("最多配置 100 个入口")
        return groups


def _reference_catalog(user, references=None):
    """运行时只解析配置中的 ID，管理端提供当前用户可选的来源。"""
    topics = visible_topics(user)
    menus = authorized_web_menus(user).filter(visible=True, is_catalog=False, is_link=False, is_iframe=False).exclude(component="")
    apps = visible_sso_apps(user).exclude(release_state="building").exclude(release_state="sso", verification_status__in=["unverified", "testing", "expired"])
    if references is not None:
        topics = topics.filter(pk__in=references["topic"])
        menus = menus.filter(pk__in=references["menu"])
        apps = apps.filter(pk__in=references["app"])
    result = {}
    for pk, name, code in topics.values_list("pk", "name", "code"):
        result[("topic", pk)] = {"kind": "topic", "id": pk, "name": name, "code": code}
    for pk, name, path in menus.exclude(component__isnull=True).order_by("sort", "id").values_list("pk", "name", "web_path"):
        if INTERNAL_PATH.fullmatch(path or ""):
            result[("menu", pk)] = {"kind": "menu", "id": pk, "name": name, "path": path}
    for app in apps.values("id", "name", "url", "access_mode", "release_state", "verification_status", "iam_target_system_id"):
        try:
            address = urlsplit(app["url"].strip())
        except ValueError:
            continue
        if address.scheme in {"http", "https"} and address.hostname and not address.username and not address.password:
            result[("app", app["id"])] = {"kind": "app", "id": app["id"], "name": app["name"], "app": app}
    return result


def _stored_groups(config):
    if not isinstance(config, dict) or "groups" not in config:
        return None
    serializer = NavigationUpdate(data={"version": "0" * 64, "groups": config["groups"]})
    return serializer.validated_data["groups"] if serializer.is_valid() else []


def _default_groups(user):
    groups = []
    topic_items = [
        {"kind": "topic", "id": pk, "name": name, "code": code}
        for pk, name, code in visible_topics(user).values_list("pk", "name", "code")
    ]
    if topic_items:
        groups.append({"name": "专题门户", "placement": "menu", "items": topic_items})

    # 未配置首页导航时，恢复“整体门户”的默认功能菜单。只取当前用户
    # 已授权的叶子菜单，实际访问仍由前端动态路由和后端权限再次校验。
    menu_items = []
    menus = (
        authorized_web_menus(user)
        .filter(visible=True, is_catalog=False, is_link=False, is_iframe=False)
        .exclude(component="")
        .order_by("sort", "id")
    )
    for pk, name, path in menus.values_list("pk", "name", "web_path"):
        if INTERNAL_PATH.fullmatch(path or ""):
            menu_items.append({"kind": "menu", "id": pk, "name": name, "path": path})
    if menu_items:
        groups.append({"name": "快捷入口", "placement": "menu", "items": menu_items[:20]})
    return groups


class PortalNavigationView(APIView):
    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    def get(self, request):
        config = PortalPage.objects.filter(code="home").values_list("navigation_config", flat=True).first()
        groups = _stored_groups(config)
        if groups is None:
            return DetailResponse(data={"groups": _default_groups(request.user)})
        references = {kind: set() for kind in ("topic", "menu", "app")}
        for group in groups:
            for item in group["items"]:
                references[item["kind"]].add(item["id"])
        catalog = _reference_catalog(request.user, references)
        rendered = []
        for group in groups:
            items = [catalog[(item["kind"], item["id"])] for item in group["items"] if (item["kind"], item["id"]) in catalog]
            if items:
                rendered.append({**group, "items": items})
        return DetailResponse(data={"groups": rendered})


class PortalNavigationSettingsView(APIView):
    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    def _can_edit(self, request, page):
        return has_api_permission(request.user, f"/api/portal/pages/{page.pk}/", "PUT")

    def _data(self, page, user):
        groups = _stored_groups(page.navigation_config)
        return {
            "version": fingerprint(page.navigation_config),
            "configured": groups is not None,
            "groups": groups if groups is not None else [
                {**group, "items": [{"kind": item["kind"], "id": item["id"]} for item in group["items"][:20]]}
                for group in _default_groups(user)
            ],
            "options": [{key: item[key] for key in ("kind", "id", "name")} for item in _reference_catalog(user).values()],
        }

    def get(self, request):
        page = PortalPage.objects.filter(code="home").first()
        if page is None or not self._can_edit(request, page):
            return ErrorResponse(msg="无权维护门户菜单或首页未配置", code=403, status=403)
        return DetailResponse(data=self._data(page, request.user))

    @transaction.atomic
    def put(self, request):
        page = PortalPage.objects.select_for_update().filter(code="home").first()
        if page is None or not self._can_edit(request, page):
            return ErrorResponse(msg="无权维护门户菜单或首页未配置", code=403, status=403)
        serializer = NavigationUpdate(data=request.data)
        serializer.is_valid(raise_exception=True)
        if serializer.validated_data["version"] != fingerprint(page.navigation_config):
            return ErrorResponse(msg="门户菜单已被更新，请重新加载后保存", code=409, status=409)
        groups = serializer.validated_data["groups"]
        catalog = _reference_catalog(request.user) if groups else {}
        if any((item["kind"], item["id"]) not in catalog for group in (groups or []) for item in group["items"]):
            return ErrorResponse(msg="存在已失效或无权配置的入口，请检查后保存", code=400, status=400)
        before = page.navigation_config
        page.navigation_config = {} if groups is None else {"groups": groups}
        if before != page.navigation_config:
            page.save(update_fields=["navigation_config"])
            PortalAuditLog.objects.create(
                page=page, action="navigation_update", target_type="page", target_id=page.code,
                summary="更新门户菜单分组和顺序", before_data=before, after_data=page.navigation_config, creator=request.user,
            )
        return DetailResponse(data=self._data(page, request.user), msg="门户菜单已保存")
