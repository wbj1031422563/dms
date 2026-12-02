from django.db import migrations


def seed_ragflow_chat_tool(apps, schema_editor):
    McpServer = apps.get_model("agent_registry", "McpServer")
    McpTool = apps.get_model("agent_registry", "McpTool")
    server = McpServer.objects.filter(server_code="ragflow.knowledge.readonly").first()
    if server is None:
        return

    McpTool.objects.get_or_create(
        server=server,
        tool_code="ragflow_chat_completion",
        defaults={
            "name": "RAGFlow 对话助手问答",
            "risk_level": "readonly",
            "status": "enabled",
            "allow_agent": True,
            "input_schema": {
                "type": "object",
                "required": ["chat_id", "question"],
                "properties": {
                    "chat_id": {"type": "string"},
                    "question": {"type": "string", "minLength": 1, "maxLength": 2000},
                    "quote": {"type": "boolean", "default": True},
                },
            },
            "description": "无历史写入地调用选定 RAGFlow 对话助手，返回回答和引用。",
        },
    )


class Migration(migrations.Migration):
    dependencies = [("agent_registry", "0006_seed_ragflow_document_tools")]
    operations = [migrations.RunPython(seed_ragflow_chat_tool, migrations.RunPython.noop)]
