from rest_framework.routers import SimpleRouter

from inform_bulletin.views import (
    BulletinAdminViewSet,
    BulletinCategoryViewSet,
    BulletinPublicViewSet,
)

app_name = "inform_bulletin"

router = SimpleRouter()
router.register("api/bulletin/public", BulletinPublicViewSet, basename="bulletin-public")
router.register(
    "api/bulletin/admin/items", BulletinAdminViewSet, basename="bulletin-admin"
)
router.register(
    "api/bulletin/admin/categories",
    BulletinCategoryViewSet,
    basename="bulletin-category",
)

urlpatterns = [] + router.urls
