"""任务中心页面的浏览器回归，接口使用受控测试数据。"""

import asyncio
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import async_playwright, expect

from qa_page_foundation import BASE, context_for


OUT = Path(__file__).resolve().parents[1] / "qa-artifacts" / "task-center"


class TaskFixtures:
    permissions = ["OfficeSupplyRequisition:Retrieve"]

    async def handle(self, route):
        request = route.request
        if request.resource_type not in ("fetch", "xhr"):
            return await route.continue_()
        path = urlsplit(request.url).path.split("/api/", 1)[-1]
        if path == "system/user/user_info/":
            data = {"id": 1, "name": "测试审批人", "roles": ["admin"], "is_superuser": True}
        elif path == "system/menu/web_router/":
            data = []
        elif path == "system/menu_button/menu_button_all_permission/":
            data = self.permissions
        elif path == "portal/task-center/":
            data = {
                "items": [
                    {
                        "id": "flow:12",
                        "task_type": "approval",
                        "source": "耗材领用审批",
                        "title": "李工发起的耗材领用审批",
                        "summary": "流程编号 SH20261201000012",
                        "status": "pending",
                        "status_label": "进行中",
                        "created_at": "2026-12-01T09:00:00+08:00",
                        "updated_at": "2026-12-01T09:30:00+08:00",
                        "completed_at": None,
                        "actor": {"id": 2, "name": "李工"},
                        "assignees": ["测试审批人"],
                        "target": {"kind": "flow_data", "id": 12, "label": "流程实例", "path": "/flowTodo", "query": {"flow_id": "12"}},
                        "flow_id": 12,
                        "can_handle": True,
                    },
                    {
                        "id": "business:office-supply:7",
                        "task_type": "business",
                        "source": "耗材领用",
                        "title": "耗材领用申请 SH20261201000007",
                        "summary": "研发样机测试",
                        "status": "draft",
                        "status_label": "待提交",
                        "created_at": "2026-11-30T09:00:00+08:00",
                        "updated_at": "2026-11-30T09:00:00+08:00",
                        "completed_at": None,
                        "actor": {"id": 1, "name": "测试审批人"},
                        "assignees": [],
                        "target": {"kind": "office_supply_requisition", "id": 7, "label": "耗材领用申请", "path": "/office_supply_requisition", "query": {"requisition_id": "7"}},
                        "flow_id": None,
                        "can_handle": False,
                    },
                ],
                "counts": {"pending": 1, "initiated": 1, "completed": 0},
                "tab": "pending",
                "offset": 0,
                "limit": 100,
                "has_more": False,
                "total": 2,
            }
        elif path.endswith("get_pre_change_content/"):
            data = {"form_data": {"流程编号": "SH20261201000012", "用途": "研发样机测试", "申请人": "李工"}}
        elif path.endswith("handle_pass/"):
            data = None
        elif path.endswith("handle_reject/"):
            data = None
        else:
            data = []
        await route.fulfill(status=200, json={"code": 2000, "msg": "测试数据", "data": data})


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        fixtures = TaskFixtures()
        context = await context_for(browser, fixtures)
        await context.route("**/api/**", fixtures.handle)
        page = await context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        await page.goto(f"{BASE}/#/task-center", wait_until="networkidle")
        await expect(page.get_by_role("heading", name="任务中心", exact=True)).to_be_visible()
        await expect(page.get_by_text("李工发起的耗材领用审批", exact=True)).to_be_visible()
        await expect(page.get_by_role("button", name="处理", exact=True)).to_be_visible()
        await page.get_by_role("button", name="处理", exact=True).click()
        await expect(page.locator(".task-center__drawer-head h2")).to_have_text("李工发起的耗材领用审批")
        await expect(page.locator(".task-center__detail-list dd").filter(has_text="研发样机测试")).to_be_visible()
        await page.get_by_role("button", name="关闭此对话框").click()
        await page.get_by_role("button", name="我发起的").click()
        await expect(page.get_by_text("耗材领用申请 SH20261201000007", exact=True)).to_be_visible()
        await page.set_viewport_size({"width": 390, "height": 844})
        await page.screenshot(path=OUT / "task-center-mobile.png", full_page=True)
        widths = await page.evaluate("({content: document.documentElement.scrollWidth, viewport: document.documentElement.clientWidth})")
        assert widths["content"] == widths["viewport"], widths
        assert not errors, errors
        await context.close()
        await browser.close()
    print("任务中心浏览器回归通过")


if __name__ == "__main__":
    asyncio.run(main())
