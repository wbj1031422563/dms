from rest_framework.routers import SimpleRouter

from tool_software.views import ToolSoftwareViewSet

router = SimpleRouter()
router.register("api/toolSoftwareManage", ToolSoftwareViewSet, basename="tool_software")

urlpatterns = [] + router.urls
