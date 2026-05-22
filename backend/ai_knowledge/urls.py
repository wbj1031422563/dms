from rest_framework.routers import SimpleRouter

from ai_knowledge.views import AiAssistantViewSet

router = SimpleRouter()
router.register("api/aiAssistantManage", AiAssistantViewSet, basename="ai_assistant")

urlpatterns = [] + router.urls
