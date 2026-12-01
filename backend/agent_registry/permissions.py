from django.db.models import Q
from rest_framework.permissions import BasePermission


class AgentRegistryAdminPermission(BasePermission):
    message = "只有智能能力管理员可以管理 Agent 和 MCP"

    def has_permission(self, request, view):
        user = request.user
        if not getattr(user, "is_authenticated", False):
            return False
        if getattr(user, "is_superuser", False) or getattr(user, "is_staff", False):
            return True
        try:
            return user.role.filter(
                Q(key__in=("admin", "administrator")) | Q(name__in=("管理员", "系统管理员"))
            ).exists()
        except (AttributeError, TypeError):
            return False
