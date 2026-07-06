from rest_framework.routers import SimpleRouter

from feedback.views import FeedbackViewSet

router = SimpleRouter()
router.register("api/feedback", FeedbackViewSet, basename="feedback")

urlpatterns = router.urls
