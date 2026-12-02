from django.db import migrations


def seed_ragflow_document_tools(apps, schema_editor):
    McpServer = apps.get_model("agent_registry", "McpServer")
    McpTool = apps.get_model("agent_registry", "McpTool")
    server = McpServer.objects.filter(server_code="ragflow.knowledge.readonly").first()
    if server is None:
        return

    readonly_tools = (
        (
            "ragflow_list_documents",
            "RAGFlow 文档目录",
            {
                "type": "object",
                "required": ["dataset_id"],
                "properties": {
                    "dataset_id": {"type": "string"},
                    "page": {"type": "integer", "minimum": 1, "default": 1},
                    "page_size": {"type": "integer", "minimum": 1, "maximum": 100, "default": 100},
                },
            },
            "查看选定 RAGFlow 知识库中的文档目录和解析状态。",
        ),
        (
            "ragflow_list_document_chunks",
            "RAGFlow 文档片段预览",
            {
                "type": "object",
                "required": ["dataset_id", "document_id"],
                "properties": {
                    "dataset_id": {"type": "string"},
                    "document_id": {"type": "string"},
                    "page": {"type": "integer", "minimum": 1, "default": 1},
                    "page_size": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
                    "keywords": {"type": "string"},
                    "chunk_id": {"type": "string"},
                    "available": {"type": "boolean"},
                },
            },
            "只读预览选定 RAGFlow 文档的解析片段和引用位置，不修改文档。",
        ),
    )
    for tool_code, name, input_schema, description in readonly_tools:
        McpTool.objects.get_or_create(
            server=server,
            tool_code=tool_code,
            defaults={
                "name": name,
                "risk_level": "readonly",
                "status": "enabled",
                "allow_agent": True,
                "input_schema": input_schema,
                "description": description,
            },
        )


class Migration(migrations.Migration):
    dependencies = [("agent_registry", "0005_mcptool_allow_agent")]
    operations = [migrations.RunPython(seed_ragflow_document_tools, migrations.RunPython.noop)]
