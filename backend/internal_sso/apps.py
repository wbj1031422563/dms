from django.apps import AppConfig


class InternalSsoConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "internal_sso"
    verbose_name = "内部多系统 SSO"
