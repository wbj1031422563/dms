from django.urls import path

from .views import IntrospectView, IssueTicketView, SsoTicketExchangeView

urlpatterns = [
    path("api/internal-sso/issue-ticket/", IssueTicketView.as_view(), name="internal_sso_issue_ticket"),
    path("api/internal-sso/introspect/", IntrospectView.as_view(), name="internal_sso_introspect"),
    path("api/internal-sso/sso-ticket-exchange/", SsoTicketExchangeView.as_view(), name="internal_sso_ticket_exchange"),
]
