import os
from urllib.parse import urlparse

from django.core.management.base import BaseCommand

from agent_registry.models import McpServer, McpTool


RAGFLOW_SERVER_CODE = "ragflow.knowledge.readonly"


TOOLS = (
    (
        "ragflow_retrieval",
        "RAGFlow 知识检索",
        {
            "type": "object",
            "required": ["question", "dataset_ids"],
            "properties": {
                "question": {"type": "string", "minLength": 1, "maxLength": 2000},
                "dataset_ids": {"type": "array", "items": {"type": "string"}, "maxItems": 20},
                "document_ids": {"type": "array", "items": {"type": "string"}, "maxItems": 20},
                "page": {"type": "integer", "minimum": 1, "default": 1},
                "page_size": {"type": "integer", "minimum": 1, "maximum": 100, "default": 6},
                "top_k": {"type": "integer", "minimum": 1, "maximum": 1024, "default": 64},
            },
        },
        "读取 RAGFlow 知识片段和引用，不修改知识库。",
    ),
    (
        "ragflow_list_datasets",
        "RAGFlow 知识库目录",
        {"type": "object", "properties": {"page": {"type": "integer", "minimum": 1}, "page_size": {"type": "integer", "minimum": 1, "maximum": 100}}},
        "读取当前 API Key 可见的 RAGFlow 知识库及解析状态。",
    ),
    (
        "ragflow_list_chats",
        "RAGFlow 对话助手目录",
        {"type": "object", "properties": {"page": {"type": "integer", "minimum": 1}, "page_size": {"type": "integer", "minimum": 1, "maximum": 100}}},
        "读取当前 API Key 可见的 RAGFlow 对话助手目录。",
    ),
    (
        "ragflow_list_documents",
        "RAGFlow 文档目录",
        {
            "type": "object",
            "required": ["dataset_id"],
            "properties": {
                "dataset_id": {"type": "string"},
                "page": {"type": "integer", "minimum": 1},
                "page_size": {"type": "integer", "minimum": 1, "maximum": 100},
                "keywords": {"type": "string", "maxLength": 200},
            },
        },
        "读取选定 RAGFlow 知识库的文档目录和解析状态。",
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
                "page": {"type": "integer", "minimum": 1},
                "page_size": {"type": "integer", "minimum": 1, "maximum": 100},
                "keywords": {"type": "string", "maxLength": 500},
            },
        },
        "只读预览 RAGFlow 文档解析片段和引用位置。",
    ),
    (
        "ragflow_chat_completion",
        "RAGFlow 对话助手问答",
        {
            "type": "object",
            "required": ["chat_id", "question"],
            "properties": {
                "chat_id": {"type": "string"},
                "question": {"type": "string", "minLength": 1, "maxLength": 2000},
            },
        },
        "调用 RAGFlow 对话助手进行不保存历史的只读问答，并返回引用。",
    ),
)


class Command(BaseCommand):
    help = "登记或更新 DMS 的 RAGFlow 只读 MCP 服务和工具目录"

    def add_arguments(self, parser):
        parser.add_argument(
            "--endpoint",
            default=os.getenv("DMS_RAGFLOW_MCP_ENDPOINT", "http://127.0.0.1:8200/mcp"),
            help="RAGFlow MCP 网关地址，默认读取 DMS_RAGFLOW_MCP_ENDPOINT",
        )
        parser.add_argument("--name", default="RAGFlow 知识只读 MCP", help="服务显示名称")
        parser.add_argument("--activate", action="store_true", help="登记后直接启用服务；默认保持 testing")

    def handle(self, *args, **options):
        endpoint = str(options["endpoint"] or "").strip()
        if not endpoint.startswith(("http://", "https://")):
            raise SystemExit("--endpoint must be an HTTP or HTTPS URL")
        server, created = McpServer.objects.update_or_create(
            server_code=RAGFLOW_SERVER_CODE,
            defaults={
                "name": str(options["name"] or "RAGFlow 知识只读 MCP")[:128],
                "transport": "streamable_http",
                "endpoint_url": endpoint,
                "auth_mode": "token",
                "status": "active" if options.get("activate") else "testing",
                "description": "RAGFlow 只读知识检索、目录和引用预览；网关不提供文档写入能力。",
            },
        )
        tools = []
        for tool_code, name, input_schema, description in TOOLS:
            tool, tool_created = McpTool.objects.get_or_create(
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
            tools.append((tool, tool_created))
        self.stdout.write(
            self.style.SUCCESS(
                f"RAGFlow MCP 已{'创建' if created else '更新'}：{server.server_code}，"
                f"状态={server.status}，工具={len(tools)}，endpoint_host={urlparse(endpoint).hostname or 'unknown'}"
            )
        )
        self.stdout.write("Token 映射变量：DMS_MCP_TOKEN_RAGFLOW_KNOWLEDGE_READONLY")
        self.stdout.write("说明：RAGFlow API Key 只配置在 MCP 网关环境变量 RAGFLOW_API_KEY，不写入 DMS 数据库。")
