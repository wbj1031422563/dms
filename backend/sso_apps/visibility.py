"""应用目录可见范围。

规则与党委/通知的按部门可见一致：选中某部门时，该部门及其下级人员可见。
用户身上有两个组织字段，两条链都参加匹配：
- dept：BIM 的科室（bm），没有科室时用部门兜底
- section_dept：BIM 的部门（sectionBm）
"""

from django.db.models import Q

from dvadmin.system.models import Dept
from sso_apps.models import SsoAppLink


def _ancestor_ids(start_id):
    ids = set()
    cur = start_id
    seen = set()
    while cur and cur not in seen:
        seen.add(cur)
        ids.add(cur)
        cur = Dept.objects.filter(id=cur).values_list("parent_id", flat=True).first()
    return ids


def user_org_ids(user):
    ids = set()
    if user is None:
        return ids
    ids |= _ancestor_ids(getattr(user, "dept_id", None))
    ids |= _ancestor_ids(getattr(user, "section_dept_id", None))
    return ids


def visible_sso_apps(user):
    """已启用、且当前用户有权在首页看到的应用。"""
    qs = SsoAppLink.objects.filter(is_enabled=True)
    if user is not None and getattr(user, "is_authenticated", False) and getattr(user, "is_superuser", False):
        return qs.order_by("sort", "id")

    public_q = Q(scope_type=3)
    if user is None or not getattr(user, "is_authenticated", False):
        return qs.filter(public_q).order_by("sort", "id")

    org_ids = user_org_ids(user)
    role_ids = list(user.role.values_list("id", flat=True))
    visible_q = public_q
    if org_ids:
        visible_q |= Q(scope_type=2, target_dept__id__in=org_ids)
    if role_ids:
        visible_q |= Q(scope_type=1, target_role__id__in=role_ids)
    return qs.filter(visible_q).distinct().order_by("sort", "id")
