"""
IAM 角色集成 Django App 配置
"""
from django.apps import AppConfig


class IamRoleIntegrationConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'iam_role_integration'
    verbose_name = 'IAM角色集成'

    def ready(self):
        # 导入信号处理器，使其在 Django 启动时注册
        import iam_role_integration.signals  # noqa: F401
