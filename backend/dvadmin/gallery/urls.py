from django.urls import path
from rest_framework import routers

from dvadmin.gallery.views import (
    GalleryAlbumViewSet,
    GalleryDataQualityView,
    GalleryDataQualityRepairView,
    GalleryEnterpriseViewSet,
    GalleryFileServeView,
    GalleryImageViewSet,
    GalleryMachineTypeViewSet,
    GalleryPlatformViewSet,
    GalleryStorageConfigView,
    GalleryThemeViewSet,
)

router = routers.SimpleRouter()
router.register(r"enterprises", GalleryEnterpriseViewSet)
router.register(r"machine-types", GalleryMachineTypeViewSet)
router.register(r"platforms", GalleryPlatformViewSet)
router.register(r"themes", GalleryThemeViewSet)
router.register(r"albums", GalleryAlbumViewSet)
router.register(r"images", GalleryImageViewSet)

urlpatterns = router.urls + [
    path("data-quality/", GalleryDataQualityView.as_view()),
    path("data-quality/repair/", GalleryDataQualityRepairView.as_view()),
    path("storage-config/", GalleryStorageConfigView.as_view()),
    path("serve/<path:filepath>", GalleryFileServeView.as_view()),
]

