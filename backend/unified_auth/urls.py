from django.urls import path

from .views import AuthAuthenticateView, AuthConfigView


urlpatterns = [
    path("api/auth/config/", AuthConfigView.as_view(), name="unified-auth-config"),
    path("api/auth/authenticate/", AuthAuthenticateView.as_view(), name="unified-auth-authenticate"),
]
