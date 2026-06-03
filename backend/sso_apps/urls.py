from django.urls import path
from rest_framework.routers import SimpleRouter
from sso_apps.views import SsoAppLinkViewSet

app_name = "sso_apps"

router = SimpleRouter()
router.register("api/sso_app_links", SsoAppLinkViewSet, basename="sso-app-links")

urlpatterns = router.urls
