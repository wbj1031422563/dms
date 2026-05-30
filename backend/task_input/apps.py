from django.apps import AppConfig


class TaskInputConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "task_input"

    def ready(self):
        import task_input.signals  # noqa: F401
