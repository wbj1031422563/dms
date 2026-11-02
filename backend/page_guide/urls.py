from rest_framework.routers import SimpleRouter

from page_guide.views import PageGuideTourViewSet

app_name = "page_guide"

router = SimpleRouter()
router.register("api/page_guide/tours", PageGuideTourViewSet, basename="page-guide-tour")

urlpatterns = router.urls
