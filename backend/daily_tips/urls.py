from rest_framework.routers import SimpleRouter

from daily_tips.views import DailyTipCategoryViewSet, DailyTipViewSet, DutyScheduleViewSet

app_name = "daily_tips"

router = SimpleRouter()
router.register("api/daily_tips/categories", DailyTipCategoryViewSet, basename="daily-tip-category")
router.register("api/daily_tips", DailyTipViewSet, basename="daily-tips")
router.register("api/duty_schedules", DutyScheduleViewSet, basename="duty-schedules")

urlpatterns = router.urls
