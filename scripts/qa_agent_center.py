"""智能能力中心桌面、移动布局与登记表单回归。"""

import asyncio
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import async_playwright, expect

from qa_page_foundation import BASE, context_for


OUT = Path(__file__).resolve().parents[1] / "qa-artifacts" / "agent-center"


class AgentFixtures:
    permissions = ["AgentRegistry:Retrieve"]

    async def handle(self, route):
        request = route.request
        if request.resource_type not in ("fetch", "xhr"):
            return await route.continue_()
        path = urlsplit(request.url).path.split("/api/", 1)[-1]
        if path == "system/user/user_info/":
            data = {"id": 1, "name": "能力管理员", "roles": ["admin"], "is_superuser": True}
        elif path == "system/menu/web_router/":
            data = []
        elif path == "system/menu_button/menu_button_all_permission/":
            data = self.permissions
        elif path == "agent-registry/catalog/":
            data = {
                "summary": {"agents": 1, "published_agents": 1, "mcp_servers": 1, "enabled_tools": 2, "running_runs": 0},
                "agents": [{"id": 1, "code": "portal.search", "name": "门户问答助手", "scene": "portal.search", "status": "published", "route_code": "portal.search.default", "route_version": "v1", "provider": "internal", "stream_protocol": "sse", "default_timeout_seconds": 120, "owner_name": "平台组", "owner_department": "数字化部", "is_enabled": True, "description": "查询门户公开内容"}],
                "servers": [{"id": 1, "server_code": "portal-tools", "name": "门户查询工具", "transport": "streamable_http", "endpoint_host": "mcp.internal", "auth_mode": "iam", "status": "active", "owner_name": "平台组", "owner_department": "数字化部", "health_status": "healthy", "tool_count": 2, "tools": [{"id": 1, "server_id": 1, "tool_code": "portal.search", "name": "查询门户内容", "risk_level": "readonly", "status": "enabled", "description": "只读查询"}]}],
                "tools": [{"id": 1, "server_id": 1, "tool_code": "portal.search", "name": "查询门户内容", "risk_level": "readonly", "status": "enabled", "description": "只读查询"}, {"id": 2, "server_id": 1, "tool_code": "portal.form.preview", "name": "预览填报表单", "risk_level": "confirm", "status": "enabled", "description": "需确认"}],
                "policy": {"secrets_in_ui": False, "write_tools_require_confirmation": True, "streaming_runtime": "agent_runtime"},
            }
        else:
            data = None
        if request.method == "POST" and path.startswith("agent-registry/"):
            data = {"id": 2, "code": "demo.agent", "name": "演示 Agent", "scene": "demo", "status": "draft"}
        await route.fulfill(status=200, json={"code": 2000, "msg": "测试数据", "data": data})


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        fixtures = AgentFixtures()
        context = await context_for(browser, fixtures)
        page = await context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        await page.goto(f"{BASE}/#/agent-center", wait_until="networkidle")
        await expect(page.get_by_role("heading", name="智能能力中心", exact=True)).to_be_visible()
        await expect(page.get_by_text("门户问答助手", exact=True)).to_be_visible()
        await page.get_by_role("tab", name="MCP 服务", exact=True).click()
        await expect(page.get_by_text("门户查询工具", exact=True)).to_be_visible()
        await page.get_by_role("tab", name="工具目录", exact=True).click()
        await expect(page.get_by_text("预览填报表单", exact=True)).to_be_visible()
        await page.get_by_role("button", name="登记 Agent", exact=True).first.click()
        await expect(page.get_by_role("dialog", name="登记 Agent")).to_be_visible()
        await page.get_by_label("Agent 标识").fill("demo.agent")
        await page.get_by_label("名称").fill("演示 Agent")
        await page.get_by_label("业务场景").fill("demo")
        await page.get_by_role("button", name="保存登记", exact=True).click()
        await expect(page.get_by_role("dialog", name="登记 Agent")).to_have_count(0)
        await page.set_viewport_size({"width": 390, "height": 844})
        await page.screenshot(path=OUT / "agent-center-mobile.png", full_page=True)
        widths = await page.evaluate("({content: document.documentElement.scrollWidth, viewport: document.documentElement.clientWidth})")
        assert widths["content"] == widths["viewport"], widths
        assert not errors, errors
        await context.close()
        await browser.close()
    print("智能能力中心浏览器回归通过")


if __name__ == "__main__":
    asyncio.run(main())
