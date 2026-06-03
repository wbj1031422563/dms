from django.apps import AppConfig


class SsoAppsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "sso_apps"
    verbose_name = "单点登录快捷入口"
