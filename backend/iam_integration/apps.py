from tabnanny import verbose
from django.apps import AppConfig


class IamIntegrationConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "iam_integration"
    verbose_name = "IAM统一身份认证集成"
