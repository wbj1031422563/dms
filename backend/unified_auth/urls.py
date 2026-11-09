from django.urls import path

from .views import AuthAuthenticateView, AuthConfigView, AuthLogoutView, AuthSessionView


urlpatterns = [
    path("api/auth/config/", AuthConfigView.as_view(), name="unified-auth-config"),
    path("api/auth/authenticate/", AuthAuthenticateView.as_view(), name="unified-auth-authenticate"),
    path("api/auth/logout/", AuthLogoutView.as_view(), name="unified-auth-logout"),
    path("api/auth/session/", AuthSessionView.as_view(), name="unified-auth-session"),
]
