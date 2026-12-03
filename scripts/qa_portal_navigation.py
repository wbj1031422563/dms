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
APP = {"kind": "app", "id": 61, "name": "研发应用"}
OPTIONS = [TOPIC, MENU, APP]


class NavigationFixtures(Fixtures):
    def __init__(self):
        super().__init__()
        self.groups = [{"name": "专题门户", "placement": "menu", "items": [{"kind": "topic", "id": 21}]}]
        self.saved = []
        self.app = {
            "name": APP["name"], "url": "https://example.test/app", "access_mode": "internal",
            "iam_target_system_id": "internal:qa_research", "release_state": "link", "verification_status": "expired",
        }
        self.issue_requests = []
        self.authorize_requests = []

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
            options = [TOPIC, MENU, {**APP, "app": self.app}]
            data = {"groups": [{**group, "items": [
                next(item for item in options if item["kind"] == ref["kind"] and item["id"] == ref["id"]) for ref in group["items"]
            ]} for group in self.groups]}
        elif path == "internal-sso/issue-ticket/":
            self.issue_requests.append(request.post_data_json)
            data = {"url": f"{BASE}/#/portal-home?qaSso=landed"}
        elif path == "internal-sso/authorize/":
            self.authorize_requests.append((request.post_data_json, request.headers.get("authorization")))
            state = request.post_data_json["state"]
            data = {"url": f"{BASE}/qa-sso-callback?ticket=mock-ticket&state={state}"}
        elif path == "auth/config/":
            data = {"default_provider": "local", "session": {"enabled": False}, "providers": [
                {"name": "local", "label": "本地账号", "enabled": True, "configured": True, "directions": ["login"]},
            ]}
        elif path == "login/" and request.method == "POST":
            data = {"access": "qa-standalone-token", "username": "qa-staff", "pwd_change_count": 0}
        elif path == "portal/home/":
            code = parse_qs(parsed.query).get("code", ["home"])[0]
            data = {"page": {"code": code, "name": "研发专题" if code == "research" else "研发门户首页",
                             "layoutConfig": {"slots": [{"flag": "center", "size": "100%"}]}}, "widgets": []}
        else:
            return await super().handle(route)
        await route.fulfill(json={"code": 2000, "data": data})


async def verify_standalone_entry(browser):
    fixtures = NavigationFixtures()
    context = await context_for(browser, fixtures)
    await context.clear_cookies()
    await context.route("**/qa-sso-callback?*", lambda route: route.fulfill(
        content_type="text/html; charset=utf-8", body="<h1>模拟子系统回调</h1>"
    ))
    page = await context.new_page()
    analytics_requests = []
    page.on("request", lambda req: analytics_requests.append(req.url) if urlsplit(req.url).hostname == "hm.baidu.com" else None)
    state = "qa-login-state-" + "a" * 29
    entry = f"{BASE}/#/internal-authorize?target=qa_research&state={state}"
    await page.goto(entry, wait_until="networkidle")
    login = parse_qs(urlsplit(page.url).fragment.split("?", 1)[1])
    assert login["redirect"] == ["/internal-authorize"]
    assert json.loads(login["params"][0]) == {"target": "qa_research", "state": state}
    assert not fixtures.authorize_requests

    form = page.locator(".login-content-form:visible")
    await form.locator("input[type=text]").first.fill("qa-staff")
    await form.locator("input[type=password]").fill("qa-fixture-password")
    await form.locator("button.login-content-submit").click()
    await expect(page.get_by_role("heading", name="模拟子系统回调")).to_be_visible(timeout=12000)
    assert parse_qs(urlsplit(page.url).query) == {"ticket": ["mock-ticket"], "state": [state]}
    assert fixtures.authorize_requests == [({"target": "qa_research", "state": state}, "JWT qa-standalone-token")]

    second_state = "b" * 43
    await page.goto(f"{BASE}/#/internal-authorize?target=qa_research&state={second_state}", wait_until="domcontentloaded")
    await expect(page.get_by_role("heading", name="模拟子系统回调")).to_be_visible()
    assert parse_qs(urlsplit(page.url).query)["state"] == [second_state]
    assert len(fixtures.authorize_requests) == 2
    assert not analytics_requests
    await page.goto(f"{BASE}/#/internal-authorize?target=qa_research&state=invalid", wait_until="networkidle")
    await expect(page.get_by_text("登录请求无效，请从子系统重新发起登录")).to_be_visible()
    assert len(fixtures.authorize_requests) == 2
    await context.close()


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
        assert not fixtures.issue_requests
        await page.get_by_role("button", name="研发导航", exact=True).click()
        await expect(page.get_by_role("menuitem", name="产品图库", exact=True)).to_be_visible()
        await page.screenshot(path=OUT / "navigation-390.png", animations="disabled")
        await page.get_by_role("menuitem", name="产品图库", exact=True).click()
        await expect(page).to_have_url(re.compile(r"/gallery$"))
        await page.goto(f"{BASE}/#/portal-home", wait_until="networkidle")
        await page.get_by_role("button", name="研发导航", exact=True).click()
        await page.get_by_role("menuitem", name="研发专题", exact=True).click()
        await expect(page).to_have_url(re.compile(r"/portal-page/research$"))
        fixtures.app.update(release_state="sso", verification_status="verified")
        await page.goto(f"{BASE}/#/portal-home", wait_until="networkidle")
        await page.get_by_role("button", name="研发应用", exact=True).click()
        await expect(page).to_have_url(re.compile(r"/portal-home\?qaSso=landed$"))
        assert [request["target"] for request in fixtures.issue_requests] == ["qa_research"]
        assert not errors, errors
        await context.close()
        await verify_standalone_entry(browser)
        (OUT / "result.json").write_text(json.dumps({"status": "passed", "width": 390, "standalone_entry": "browser_fixture", "page_errors": errors}), encoding="utf-8")
        await browser.close()
        print("Portal navigation browser regression passed.")


if __name__ == "__main__":
    asyncio.run(main())
