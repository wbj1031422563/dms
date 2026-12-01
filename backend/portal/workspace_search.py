"""Permission-scoped discovery of employee workspace resources."""

from django.db.models import Q
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.views import APIView, exception_handler

from dvadmin.utils.json_response import DetailResponse
from inform_bulletin.models import BulletinItem
from inform_bulletin.visibility import visible_bulletins
from sso_apps.models import SsoAppLink
from sso_apps.visibility import visible_sso_apps


RESULTS_PER_KIND = 8
APP_LAUNCH_FIELDS = (
    "id", "name", "system_code", "url", "access_mode",
    "release_state", "verification_status", "iam_target_system_id",
)


def _workspace_payload(apps, bulletins):
    return {
        "apps": list(apps.values(*APP_LAUNCH_FIELDS)[:RESULTS_PER_KIND]),
        "bulletins": list(
            bulletins.order_by("-weight", "-publish_at", "-id")
            .values("id", "title", "publish_at")[:RESULTS_PER_KIND]
        ),
    }


def browse_workspace(user, scope="all"):
    """Return visible workspace resources without requiring a search keyword."""
    if not user or not user.is_authenticated:
        return {"apps": [], "bulletins": []}
    apps = visible_sso_apps(user) if scope in {"all", "apps"} else SsoAppLink.objects.none()
    bulletins = visible_bulletins(user) if scope in {"all", "bulletins"} else BulletinItem.objects.none()
    return _workspace_payload(apps, bulletins)


def search_workspace(user, keyword):
    if not user or not user.is_authenticated or not keyword.strip():
        return {"apps": [], "bulletins": []}

    apps = visible_sso_apps(user)
    bulletins = visible_bulletins(user)
    for term in keyword.split():
        apps = apps.filter(Q(name__icontains=term) | Q(system_code__icontains=term))
        bulletins = bulletins.filter(title__icontains=term)

    return _workspace_payload(apps, bulletins)


class WorkspaceSearchQuery(serializers.Serializer):
    q = serializers.CharField(max_length=80)


class PortalWorkspaceSearchView(APIView):
    permission_classes = [IsAuthenticated]
    renderer_classes = [JSONRenderer]

    def get_exception_handler(self):
        # Search clients use HTTP status codes for authentication and validation.
        return exception_handler

    def get(self, request):
        query = WorkspaceSearchQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        response = DetailResponse(data=search_workspace(request.user, query.validated_data["q"]))
        response["Cache-Control"] = "private, no-store"
        return response
