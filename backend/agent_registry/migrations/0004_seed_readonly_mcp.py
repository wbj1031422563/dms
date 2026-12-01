from django.db import migrations


def seed_readonly_mcp(apps, schema_editor):
    McpServer = apps.get_model("agent_registry", "McpServer")
    McpTool = apps.get_model("agent_registry", "McpTool")
    server, _ = McpServer.objects.get_or_create(
        server_code="dms.portal.readonly",
        defaults={
            "name": "DMS 门户只读 MCP",
            "transport": "streamable_http",
            "endpoint_url": "http://127.0.0.1:8100/mcp",
            "auth_mode": "iam",
            "status": "testing",
            "health_status": "unknown",
            "description": "DMS 内部只读能力适配器；业务写入仍由 Agent Runtime 和流程动作控制。",
        },
    )
    readonly_tools = (
        ("dms_portal_search", "门户内容查询", {"type": "object", "required": ["query"]}, "查询当前用户可见的门户应用和公告。"),
        ("dms_task_center_list", "任务中心查询", {"type": "object", "properties": {"tab": {"type": "string"}}}, "查询当前用户可见的待办、已办和发起事项。"),
        ("dms_source_registry_list", "统一能力目录查询", {"type": "object"}, "查询 SSO、系统能力和已登记的统一入口。"),
        ("dms_capability_probe", "Agent 能力探测", {"type": "object", "properties": {"mode": {"type": "string"}}}, "只读盘点当前用户可用的 Agent、MCP 和内建能力。"),
        ("dms_office_supply_catalog_lookup", "耗材目录查询", {"type": "object", "properties": {"query": {"type": "string"}}}, "查询在用耗材、规格、单位和库存摘要。"),
        ("dms_office_supply_requisition_list", "耗材申请查询", {"type": "object", "properties": {"scope": {"type": "string"}}}, "查询当前用户有权查看的耗材领用申请。"),
    )
    for tool_code, name, input_schema, description in readonly_tools:
        McpTool.objects.get_or_create(
            server=server,
            tool_code=tool_code,
            defaults={
                "name": name,
                "risk_level": "readonly",
                "status": "enabled",
                "input_schema": input_schema,
                "description": description,
            },
        )


class Migration(migrations.Migration):
    dependencies = [("agent_registry", "0003_processaction_bindings")]
    operations = [migrations.RunPython(seed_readonly_mcp, migrations.RunPython.noop)]
