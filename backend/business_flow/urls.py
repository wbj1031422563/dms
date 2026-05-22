from rest_framework.routers import SimpleRouter

from business_flow.modules.office_supplies.views import (
    OfficeSupplyRequisitionViewSet,
    OfficeSupplyViewSet,
)

router = SimpleRouter()
router.register(
    "api/office-supplies/catalog",
    OfficeSupplyViewSet,
    basename="office-supply-catalog",
)
router.register(
    "api/office-supplies/requisitions",
    OfficeSupplyRequisitionViewSet,
    basename="office-supply-requisition",
)

urlpatterns = router.urls
