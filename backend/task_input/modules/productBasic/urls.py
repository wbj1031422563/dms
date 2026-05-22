from rest_framework.routers import SimpleRouter

from task_input.modules.productBasic.views import ProductBasicViewSet

router = SimpleRouter()
router.register("api/ProductBasic", ProductBasicViewSet)

urlpatterns = []
urlpatterns += router.urls
