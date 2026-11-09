"""门户组件实例可见范围过滤。

与 sso_apps 完全同一套规则（00 规划 §4.2"不另建权限体系"）：
- scope_type=3 全员可见；
- scope_type=2 按部门：选中部门及其下级可见（部门祖先链匹配，复用 sso_apps.visibility.user_org_ids，
  用户 dept（BIM 科室）与 section_dept（BIM 部门）两条链都参加）；
- scope_type=1 按角色：用户角色命中即可见。
超级管理员全量可见。
"""

from django.db.models import Q

from portal.models import PortalWidgetInstance
from sso_apps.visibility import user_org_ids


def visible_widget_instances(user, page):
    """某页面下当前用户可见的组件实例（启用 status=1 + 占位 status=2）。"""
    qs = PortalWidgetInstance.objects.filter(page=page, status__in=[1, 2]).select_related("widget_type")
    if user is not None and getattr(user, "is_authenticated", False) and getattr(user, "is_superuser", False):
        return qs.order_by("slot", "sort", "id")

    public_q = Q(scope_type=3)
    if user is None or not getattr(user, "is_authenticated", False):
        return qs.filter(public_q).order_by("slot", "sort", "id")

    org_ids = user_org_ids(user)
    role_ids = list(user.role.values_list("id", flat=True))
    visible_q = public_q
    if org_ids:
        visible_q |= Q(scope_type=2, target_dept__id__in=org_ids)
    if role_ids:
        visible_q |= Q(scope_type=1, target_role__id__in=role_ids)
    return qs.filter(visible_q).distinct().order_by("slot", "sort", "id")


def visible_template_instances(user, template):
    """仅在缓存的模板结构上做实时可见性计算，不缓存用户权限结果。"""

    instances = template.get("instances", [])
    if user is not None and getattr(user, "is_authenticated", False) and getattr(user, "is_superuser", False):
        return instances

    public_instances = [item for item in instances if item.get("scope_type") == 3]
    if user is None or not getattr(user, "is_authenticated", False):
        return public_instances

    org_ids = user_org_ids(user)
    role_ids = set(user.role.values_list("id", flat=True))
    visible = []
    for item in instances:
        scope_type = item.get("scope_type")
        if scope_type == 3:
            visible.append(item)
        elif scope_type == 2 and org_ids.intersection(item.get("target_dept_ids") or []):
            visible.append(item)
        elif scope_type == 1 and role_ids.intersection(item.get("target_role_ids") or []):
            visible.append(item)
    return visible
