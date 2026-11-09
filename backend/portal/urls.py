from django.urls import path
from rest_framework.routers import SimpleRouter

from portal.views import (
    PortalHomeView,
    PortalAuditLogViewSet,
    PortalPageViewSet,
    PortalUserLayoutView,
    PortalUserWidgetViewSet,
    PortalWidgetInstanceViewSet,
    PortalWidgetTypeViewSet,
)
from portal.telemetry import PortalTelemetryView

app_name = "portal"

router = SimpleRouter()
router.register("api/portal/pages", PortalPageViewSet, basename="portal-pages")
router.register("api/portal/audit-logs", PortalAuditLogViewSet, basename="portal-audit-logs")
router.register("api/portal/widget-types", PortalWidgetTypeViewSet, basename="portal-widget-types")
router.register("api/portal/widget-instances", PortalWidgetInstanceViewSet, basename="portal-widget-instances")
router.register("api/portal/user-widgets", PortalUserWidgetViewSet, basename="portal-user-widgets")

urlpatterns = [
    path("api/portal/home/", PortalHomeView.as_view(), name="portal-home"),
    path("api/portal/user-layout/", PortalUserLayoutView.as_view(), name="portal-user-layout"),
    path("api/portal/telemetry/", PortalTelemetryView.as_view(), name="portal-telemetry"),
] + router.urls
