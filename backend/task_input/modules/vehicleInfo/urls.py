from rest_framework.routers import SimpleRouter

from task_input.modules.vehicleInfo.views import VehicleBasicViewSet

router = SimpleRouter()
router.register("api/VehicleBasic", VehicleBasicViewSet)

urlpatterns = []
urlpatterns += router.urls