from django.urls import path
from rest_framework.routers import SimpleRouter

from portal.views import (
    PortalHomeView,
    PortalAuditLogViewSet,
    PortalPageViewSet,
    PortalTopicNavigationView,
    PortalUserLayoutView,
    PortalUserWidgetViewSet,
    PortalWidgetInstanceViewSet,
    PortalWidgetTypeViewSet,
)
from portal.telemetry import PortalTelemetryView
from portal.rollout import PortalHomeRolloutView
from portal.navigation import PortalNavigationSettingsView, PortalNavigationView
from portal.workspace_search import PortalWorkspaceSearchView
from portal.task_center import PortalTaskCenterView
from portal.promotions import (
    PromotionActiveView,
    PromotionAdminView,
    PromotionAssetCatalogView,
    PromotionEventView,
    PromotionImageLinkView,
    PromotionImageView,
    PromotionStateView,
    PromotionUploadView,
)

app_name = "portal"

router = SimpleRouter()
router.register("api/portal/pages", PortalPageViewSet, basename="portal-pages")
router.register("api/portal/audit-logs", PortalAuditLogViewSet, basename="portal-audit-logs")
router.register("api/portal/widget-types", PortalWidgetTypeViewSet, basename="portal-widget-types")
router.register("api/portal/widget-instances", PortalWidgetInstanceViewSet, basename="portal-widget-instances")
router.register("api/portal/user-widgets", PortalUserWidgetViewSet, basename="portal-user-widgets")

urlpatterns = [
    path("api/portal/home/", PortalHomeView.as_view(), name="portal-home"),
    path("api/portal/workspace/search/", PortalWorkspaceSearchView.as_view(), name="portal-workspace-search"),
    path("api/portal/task-center/", PortalTaskCenterView.as_view(), name="portal-task-center"),
    path("api/portal/topic-navigation/", PortalTopicNavigationView.as_view(), name="portal-topic-navigation"),
    path("api/portal/navigation/", PortalNavigationView.as_view(), name="portal-navigation"),
    path("api/portal/navigation-settings/", PortalNavigationSettingsView.as_view(), name="portal-navigation-settings"),
    path("api/portal/promotions/active/", PromotionActiveView.as_view()),
    path("api/portal/promotions/assets/", PromotionAssetCatalogView.as_view()),
    path("api/portal/promotions/manage/", PromotionAdminView.as_view()),
    path("api/portal/promotions/manage/<int:pk>/", PromotionAdminView.as_view()),
    path("api/portal/promotions/<int:pk>/publish/", PromotionStateView.as_view(), {"operation": "publish"}),
    path("api/portal/promotions/<int:pk>/disable/", PromotionStateView.as_view(), {"operation": "disable"}),
    path("api/portal/promotions/<int:pk>/events/", PromotionEventView.as_view()),
    path("api/portal/promotions/<int:pk>/images/", PromotionUploadView.as_view()),
    path("api/portal/promotions/<int:pk>/images/link/", PromotionImageLinkView.as_view()),
    path("api/portal/promotions/<int:pk>/images/<int:image_id>/", PromotionImageView.as_view()),
    path("api/portal/user-layout/", PortalUserLayoutView.as_view(), name="portal-user-layout"),
    path("api/portal/telemetry/", PortalTelemetryView.as_view(), name="portal-telemetry"),
    path("api/portal/home-rollout/", PortalHomeRolloutView.as_view(), name="portal-home-rollout"),
] + router.urls
