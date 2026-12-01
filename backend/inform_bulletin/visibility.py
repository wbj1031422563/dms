"""Shared audience rules for published employee-facing bulletins."""

from django.db.models import Q
from django.utils import timezone

from dvadmin.system.models import Dept
from inform_bulletin.models import BulletinItem


def visible_bulletins(user):
    published = BulletinItem.objects.filter(status="published", is_deleted=False).filter(
        Q(expire_at__isnull=True) | Q(expire_at__gt=timezone.now())
    ).select_related("category")
    if not user or not user.is_authenticated:
        return published.none()
    if user.is_superuser:
        return published

    ancestor_ids = set()
    department = getattr(user, "dept_id", None)
    while department and department not in ancestor_ids:
        ancestor_ids.add(department)
        department = Dept.objects.filter(id=department, status=True).values_list("parent_id", flat=True).first()

    audience = Q(scope_type__isnull=True) | Q(scope_type=2)
    audience |= Q(scope_type__in=(0, 3), target_user__id=user.id)
    audience |= Q(scope_type__in=(1, 3), target_dept__id__in=ancestor_ids)
    return published.filter(audience).distinct()
