from django.apps import AppConfig


class AiKnowledgeConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "ai_knowledge"

    def ready(self):
        # 注册同步信号（用户角色/部门变更 → 重写助手授权中间表）
        import ai_knowledge.signals  # noqa: F401
