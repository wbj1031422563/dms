"""门户菜单编辑与导航浏览器回归，使用本地模拟接口。"""
import asyncio
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.async_api import async_playwright, expect

from qa_page_foundation import BASE, Fixtures, assert_layer_fits, context_for

OUT = Path(__file__).resolve().parents[1] / "qa-artifacts" / "portal-navigation"
TOPIC = {"kind": "topic", "id": 21, "name": "研发专题", "code": "research"}
MENU = {"kind": "menu", "id": 41, "name": "产品图库", "path": "/gallery"}
APP = {"kind": "app", "id": 61, "name": "研发应用", "app": {"name": "研发应用", "url": "https://example.test/app", "release_state": "link"}}
OPTIONS = [TOPIC, MENU, APP]


class NavigationFixtures(Fixtures):
    def __init__(self):
        super().__init__()
        self.groups = [{"name": "专题门户", "placement": "menu", "items": [{"kind": "topic", "id": 21}]}]
        self.saved = []

    async def handle(self, route):
        request = route.request
        parsed = urlsplit(request.url)
        path = parsed.path.split("/api/", 1)[-1]
        if path == "portal/navigation-settings/":
            if request.method == "PUT":
                self.saved.append(request.post_data_json)
                self.groups = request.post_data_json["groups"]
            data = {"version": ("b" if self.saved else "a") * 64, "configured": bool(self.saved), "groups": self.groups,
                    "options": [{key: item[key] for key in ("kind", "id", "name")} for item in OPTIONS]}
        elif path == "portal/navigation/":
            data = {"groups": [{**group, "items": [
                next(item for item in OPTIONS if item["kind"] == ref["kind"] and item["id"] == ref["id"]) for ref in group["items"]
            ]} for group in self.groups]}
        elif path == "portal/home/":
            code = parse_qs(parsed.query).get("code", ["home"])[0]
            data = {"page": {"code": code, "name": "研发专题" if code == "research" else "研发门户首页",
                             "layoutConfig": {"slots": [{"flag": "center", "size": "100%"}]}}, "widgets": []}
        else:
            return await super().handle(route)
        await route.fulfill(json={"code": 2000, "data": data})


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        fixtures = NavigationFixtures()
        context = await context_for(browser, fixtures)
        await context.add_init_script("window.open = (...args) => { window.qaOpened = args; };")
        page = await context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        await page.goto(f"{BASE}/#/portal_admin", wait_until="networkidle")
        await page.set_viewport_size({"width": 390, "height": 800})
        await page.get_by_role("button", name="门户菜单", exact=True).click()
        dialog = page.get_by_role("dialog", name="门户菜单", exact=True)
        await dialog.get_by_role("textbox", name="分组 1 名称").fill("研发导航")
        await dialog.get_by_role("combobox", name="分组 1 添加入口").fill("产品图库")
        await page.get_by_role("option", name="系统菜单 · 产品图库").click()
        await dialog.get_by_role("button", name="上移", exact=True).last.click()
        await dialog.get_by_role("button", name="添加分组", exact=True).click()
        await dialog.get_by_role("textbox", name="分组 2 名称").fill("常用应用")
        await dialog.get_by_role("combobox", name="分组 2 位置").press("ArrowDown")
        await page.get_by_role("option", name="快捷区", exact=True).click()
        await dialog.get_by_role("combobox", name="分组 2 添加入口").fill("研发应用")
        await page.get_by_role("option", name="应用 · 研发应用").click()
        await assert_layer_fits(page, ".dms-page-dialog:visible")
        save = dialog.get_by_role("button", name="保存菜单", exact=True)
        await expect(save).to_be_in_viewport()
        await page.screenshot(path=OUT / "editor-390.png", animations="disabled")
        await save.click()
        await expect(dialog).to_have_count(0)
        assert fixtures.saved == [{"version": "a" * 64, "groups": [
            {"name": "研发导航", "placement": "menu", "items": [{"kind": "menu", "id": 41}, {"kind": "topic", "id": 21}]},
            {"name": "常用应用", "placement": "shortcuts", "items": [{"kind": "app", "id": 61}]},
        ]}], fixtures.saved
        await page.goto(f"{BASE}/#/portal-home", wait_until="networkidle")
        await page.get_by_role("button", name="研发应用", exact=True).click()
        assert await page.evaluate("window.qaOpened") == ["https://example.test/app", "_blank", "noopener,noreferrer"]
        await page.get_by_role("button", name="研发导航", exact=True).click()
        await expect(page.get_by_role("menuitem", name="产品图库", exact=True)).to_be_visible()
        await page.screenshot(path=OUT / "navigation-390.png", animations="disabled")
        await page.get_by_role("menuitem", name="产品图库", exact=True).click()
        await expect(page).to_have_url(re.compile(r"/gallery$"))
        await page.goto(f"{BASE}/#/portal-home", wait_until="networkidle")
        await page.get_by_role("button", name="研发导航", exact=True).click()
        await page.get_by_role("menuitem", name="研发专题", exact=True).click()
        await expect(page).to_have_url(re.compile(r"/portal-page/research$"))
        assert not errors, errors
        (OUT / "result.json").write_text(json.dumps({"status": "passed", "width": 390, "page_errors": errors}), encoding="utf-8")
        await browser.close()
        print("Portal navigation browser regression passed.")


if __name__ == "__main__":
    asyncio.run(main())
