from rest_framework.routers import SimpleRouter

from bi_report.views import BiReportViewSet

router = SimpleRouter()
router.register("api/biReportManage", BiReportViewSet, basename="bi_report")

urlpatterns = [] + router.urls
