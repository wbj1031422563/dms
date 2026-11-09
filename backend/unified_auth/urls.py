from django.urls import path

from .views import AuthConfigView


urlpatterns = [
    path("api/auth/config/", AuthConfigView.as_view(), name="unified-auth-config"),
]
