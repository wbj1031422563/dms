from rest_framework.routers import SimpleRouter

from inform_notic.views import (
    InboxViewSet,
    NoticeAuditLogViewSet,
    NoticeCategoryViewSet,
    NoticeViewSet,
)

app_name = "inform_notic"

router = SimpleRouter()
router.register("api/notice/notices", NoticeViewSet, basename="notice")
router.register("api/notice/inbox", InboxViewSet, basename="notice-inbox")
router.register(
    "api/notice/categories", NoticeCategoryViewSet, basename="notice-category"
)
router.register(
    "api/notice/audit-logs", NoticeAuditLogViewSet, basename="notice-audit-log"
)

urlpatterns = [] + router.urls
