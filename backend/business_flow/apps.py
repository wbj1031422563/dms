from django.apps import AppConfig


class BusinessFlowConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "business_flow"

    def ready(self):
        import business_flow.signals  # noqa: F401
