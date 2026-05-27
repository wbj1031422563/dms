from rest_framework.routers import SimpleRouter

from party_committee.views import (
    PartyCommitteeAdminViewSet,
    PartyCommitteeCategoryViewSet,
    PartyCommitteePublicViewSet,
)

app_name = "party_committee"

router = SimpleRouter()
router.register(
    "api/party_committee/public",
    PartyCommitteePublicViewSet,
    basename="party-committee-public",
)
router.register(
    "api/party_committee/admin/items",
    PartyCommitteeAdminViewSet,
    basename="party-committee-admin",
)
router.register(
    "api/party_committee/admin/categories",
    PartyCommitteeCategoryViewSet,
    basename="party-committee-category",
)

urlpatterns = [] + router.urls
