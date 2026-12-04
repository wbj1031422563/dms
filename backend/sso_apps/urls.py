from django.urls import path
from rest_framework.routers import SimpleRouter
from sso_apps.capability_views import SsoAppCapabilityViewSet
from sso_apps.views import SsoAppLinkViewSet

app_name = "sso_apps"

router = SimpleRouter()
router.register("api/sso_app_links", SsoAppLinkViewSet, basename="sso-app-links")
router.register("api/sso_capabilities", SsoAppCapabilityViewSet, basename="sso-capabilities")

urlpatterns = router.urls
