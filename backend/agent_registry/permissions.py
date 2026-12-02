from django.db.models import Q
from rest_framework.permissions import BasePermission


AGENT_REGISTRY_ADMIN_ROLE_KEYS = ("admin", "administrator")
AGENT_REGISTRY_ADMIN_ROLE_NAMES = ("管理员", "系统管理员")


def is_agent_registry_admin(user) -> bool:
    """Return the single source of truth for Agent/MCP governance access."""
    if not getattr(user, "is_authenticated", False):
        return False
    # Keep staff support for existing operational accounts while role access
    # remains limited to active governance roles.
    if getattr(user, "is_superuser", False) or getattr(user, "is_staff", False):
        return True
    try:
        return user.role.filter(status=True).filter(
            Q(key__in=AGENT_REGISTRY_ADMIN_ROLE_KEYS)
            | Q(name__in=AGENT_REGISTRY_ADMIN_ROLE_NAMES)
        ).exists()
    except (AttributeError, TypeError):
        return False


class AgentRegistryAdminPermission(BasePermission):
    message = "只有智能能力管理员可以管理 Agent 和 MCP"

    def has_permission(self, request, view):
        return is_agent_registry_admin(request.user)
