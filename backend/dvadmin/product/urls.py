from rest_framework import routers

from dvadmin.product.views import (
    ProductAssetViewSet,
    ProductVersionViewSet,
    ProductViewSet,
    ProductViewTypeViewSet,
)

router = routers.SimpleRouter()
router.register(r"products", ProductViewSet)
router.register(r"versions", ProductVersionViewSet)
router.register(r"view-types", ProductViewTypeViewSet)
router.register(r"assets", ProductAssetViewSet)

urlpatterns = router.urls
