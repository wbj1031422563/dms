from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True

    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]

    operations = [
        migrations.CreateModel(
            name="AgentDefinition",
            fields=[
                ("id", models.BigAutoField(help_text="Id", primary_key=True, serialize=False, verbose_name="Id")),
                ("description", models.CharField(blank=True, help_text="描述", max_length=255, null=True, verbose_name="描述")),
                ("modifier", models.CharField(blank=True, help_text="修改人", max_length=255, null=True, verbose_name="修改人")),
                ("dept_belong_id", models.CharField(blank=True, help_text="数据归属部门", max_length=255, null=True, verbose_name="数据归属部门")),
                ("update_datetime", models.DateTimeField(auto_now=True, help_text="修改时间", null=True, verbose_name="修改时间")),
                ("create_datetime", models.DateTimeField(auto_now_add=True, help_text="创建时间", null=True, verbose_name="创建时间")),
                ("code", models.CharField(db_index=True, max_length=64, unique=True, verbose_name="Agent 标识")),
                ("name", models.CharField(max_length=128, verbose_name="Agent 名称")),
                ("scene", models.CharField(db_index=True, max_length=64, verbose_name="业务场景")),
                ("status", models.CharField(choices=[("draft", "草稿"), ("testing", "测试中"), ("published", "已发布"), ("disabled", "已停用")], db_index=True, default="draft", max_length=16, verbose_name="状态")),
                ("route_code", models.CharField(blank=True, default="", max_length=96, verbose_name="业务路由")),
                ("route_version", models.CharField(blank=True, default="", max_length=32, verbose_name="路由版本")),
                ("provider", models.CharField(blank=True, default="", max_length=64, verbose_name="上游提供方")),
                ("stream_protocol", models.CharField(choices=[("sse", "SSE"), ("ndjson", "NDJSON"), ("websocket", "WebSocket"), ("internal", "内部事件")], default="sse", max_length=16, verbose_name="流式协议")),
                ("default_timeout_seconds", models.PositiveIntegerField(default=120, verbose_name="默认超时秒数")),
                ("tool_policy", models.JSONField(blank=True, default=dict, verbose_name="工具策略")),
                ("owner_name", models.CharField(blank=True, default="", max_length=64, verbose_name="负责人")),
                ("owner_department", models.CharField(blank=True, default="", max_length=128, verbose_name="责任部门")),
                ("is_enabled", models.BooleanField(default=True, verbose_name="是否启用")),
                ("creator", models.ForeignKey(db_constraint=False, help_text="创建人", null=True, on_delete=django.db.models.deletion.SET_NULL, related_query_name="creator_query", to=settings.AUTH_USER_MODEL, verbose_name="创建人")),
            ],
            options={"db_table": "dvadmin_agent_definition", "ordering": ("name", "id"), "verbose_name": "Agent 定义", "verbose_name_plural": "Agent 定义"},
        ),
        migrations.CreateModel(
            name="McpServer",
            fields=[
                ("id", models.BigAutoField(help_text="Id", primary_key=True, serialize=False, verbose_name="Id")),
                ("description", models.CharField(blank=True, help_text="描述", max_length=255, null=True, verbose_name="描述")),
                ("modifier", models.CharField(blank=True, help_text="修改人", max_length=255, null=True, verbose_name="修改人")),
                ("dept_belong_id", models.CharField(blank=True, help_text="数据归属部门", max_length=255, null=True, verbose_name="数据归属部门")),
                ("update_datetime", models.DateTimeField(auto_now=True, help_text="修改时间", null=True, verbose_name="修改时间")),
                ("create_datetime", models.DateTimeField(auto_now_add=True, help_text="创建时间", null=True, verbose_name="创建时间")),
                ("server_code", models.CharField(db_index=True, max_length=64, unique=True, verbose_name="MCP 标识")),
                ("name", models.CharField(max_length=128, verbose_name="MCP 服务名称")),
                ("transport", models.CharField(choices=[("streamable_http", "Streamable HTTP"), ("sse", "SSE"), ("stdio", "STDIO")], default="streamable_http", max_length=24, verbose_name="传输方式")),
                ("endpoint_url", models.CharField(blank=True, default="", max_length=512, verbose_name="服务地址")),
                ("auth_mode", models.CharField(choices=[("none", "无认证"), ("token", "Token"), ("oauth2", "OAuth2"), ("iam", "统一身份认证")], default="none", max_length=16, verbose_name="认证方式")),
                ("status", models.CharField(choices=[("draft", "草稿"), ("testing", "测试中"), ("active", "已启用"), ("disabled", "已停用")], db_index=True, default="draft", max_length=16, verbose_name="状态")),
                ("owner_name", models.CharField(blank=True, default="", max_length=64, verbose_name="负责人")),
                ("owner_department", models.CharField(blank=True, default="", max_length=128, verbose_name="责任部门")),
                ("health_status", models.CharField(choices=[("unknown", "待检查"), ("healthy", "正常"), ("unhealthy", "异常")], default="unknown", max_length=16, verbose_name="健康状态")),
                ("last_health_checked_at", models.DateTimeField(blank=True, null=True, verbose_name="最近检查时间")),
                ("creator", models.ForeignKey(db_constraint=False, help_text="创建人", null=True, on_delete=django.db.models.deletion.SET_NULL, related_query_name="creator_query", to=settings.AUTH_USER_MODEL, verbose_name="创建人")),
            ],
            options={"db_table": "dvadmin_mcp_server", "ordering": ("name", "id"), "verbose_name": "MCP 服务", "verbose_name_plural": "MCP 服务"},
        ),
        migrations.CreateModel(
            name="McpTool",
            fields=[
                ("id", models.BigAutoField(help_text="Id", primary_key=True, serialize=False, verbose_name="Id")),
                ("description", models.CharField(blank=True, help_text="描述", max_length=255, null=True, verbose_name="描述")),
                ("modifier", models.CharField(blank=True, help_text="修改人", max_length=255, null=True, verbose_name="修改人")),
                ("dept_belong_id", models.CharField(blank=True, help_text="数据归属部门", max_length=255, null=True, verbose_name="数据归属部门")),
                ("update_datetime", models.DateTimeField(auto_now=True, help_text="修改时间", null=True, verbose_name="修改时间")),
                ("create_datetime", models.DateTimeField(auto_now_add=True, help_text="创建时间", null=True, verbose_name="创建时间")),
                ("tool_code", models.CharField(max_length=96, verbose_name="工具标识")),
                ("name", models.CharField(max_length=128, verbose_name="工具名称")),
                ("risk_level", models.CharField(choices=[("readonly", "只读"), ("confirm", "需确认"), ("write", "业务写入")], default="readonly", max_length=16, verbose_name="风险等级")),
                ("status", models.CharField(choices=[("enabled", "已启用"), ("disabled", "已停用")], default="enabled", max_length=16, verbose_name="状态")),
                ("input_schema", models.JSONField(blank=True, default=dict, verbose_name="输入结构")),
                ("creator", models.ForeignKey(db_constraint=False, help_text="创建人", null=True, on_delete=django.db.models.deletion.SET_NULL, related_query_name="creator_query", to=settings.AUTH_USER_MODEL, verbose_name="创建人")),
                ("server", models.ForeignKey(db_constraint=False, on_delete=django.db.models.deletion.CASCADE, related_name="tools", to="agent_registry.mcpserver", verbose_name="所属 MCP")),
            ],
            options={"db_table": "dvadmin_mcp_tool", "ordering": ("server_id", "name", "id"), "verbose_name": "MCP 工具", "verbose_name_plural": "MCP 工具"},
        ),
        migrations.AddConstraint(
            model_name="mcptool",
            constraint=models.UniqueConstraint(fields=("server", "tool_code"), name="mcp_tool_server_code_unique"),
        ),
    ]
