from django.urls import path

from .views import OaGetTicketView, OaSsoExchangeView

urlpatterns = [
    path("api/oa/getticket/", OaGetTicketView.as_view(), name="oa_get_ticket"),
    path("api/oa/sso-exchange/", OaSsoExchangeView.as_view(), name="oa_sso_exchange"),
]
