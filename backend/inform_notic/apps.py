from django.apps import AppConfig


class InformNoticConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "inform_notic"

    def ready(self):
        from . import signals  # noqa: F401
