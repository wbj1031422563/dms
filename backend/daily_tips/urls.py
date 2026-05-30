from rest_framework.routers import SimpleRouter

from daily_tips.views import DailyTipCategoryViewSet, DailyTipViewSet

app_name = "daily_tips"

router = SimpleRouter()
router.register("api/daily_tips/categories", DailyTipCategoryViewSet, basename="daily-tip-category")
router.register("api/daily_tips", DailyTipViewSet, basename="daily-tips")

urlpatterns = router.urls
