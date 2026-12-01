"""Browser regression for personal layout drafts, app discovery and admin preview."""

import asyncio
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.async_api import async_playwright, expect

from qa_page_foundation import BASE, Fixtures, assert_layer_fits, context_for


OUT = Path(__file__).resolve().parents[1] / "qa-artifacts" / "portal-workspace"
LAYOUT = {"slots": [{"flag": "left", "size": "35%"}, {"flag": "center", "size": "65%"}]}
APPLICATIONS = [
    {"id": 11, "name": "研发资料库", "system_code": "PLM", "url": "https://example.test/plm", "release_state": "link"},
    {"id": 12, "name": "质量管理", "release_state": "building"},
]
SEARCH_BULLETIN = {"id": 42, "title": "研发流程手册", "publish_at": "2026-11-30T10:00:00+08:00"}


class WorkspaceFixtures(Fixtures):
    def __init__(self):
        super().__init__()
        self.widgets = [
            dict(id=1, title="研发公告", required=True, slot="left", sort=1),
            dict(id=2, title="研发资料", slot="left", sort=2),
            dict(id="u10", title="已有个人组件", slot="center", sort=1, source="user"),
        ]
        self.hidden = []
        self.personal_writes = []
        self.admin_writes = []
        self.card_updates = []
        self.conflict = False

    async def handle(self, route):
        request = route.request
        parsed = urlsplit(request.url)
        path = parsed.path.split("/api/", 1)[-1]
        query = parse_qs(parsed.query)
        if path == "system/menu/web_router/":
            data = [
                dict(id=1, parent=None, title="消息中心", web_path="/messageCenter", component_name="messageCenter",
                     component="/system/messageCenter/index", visible=True, cache=False, is_affix=False, is_iframe=False, link_url=""),
            ]
        elif path == "portal/home/":
            preview = query.get("preview") == ["draft"]
            rows = self.widgets
            if preview:
                items = self.admin_writes[-1]["items"]
                rows = [{
                    **row, **next(item for item in items if item["id"] == row["id"]),
                } for row in rows if row["id"] in (1, 2)]
            data = {
                "page": {"code": "home", "name": "研发门户首页", "version": "v2", "layoutConfig": LAYOUT, "preview": preview},
                "widgets": [{
                    **row,
                    "source": row.get("source", "template"),
                    "type": "sso-app-grid" if row["id"] == "u10" else "article-list",
                    "layout": {"slot": row["slot"], "sort": row["sort"]},
                    "config": {"dataSource": "inform_notic" if row["id"] == 1 else "inform_bulletin"},
                    "chrome": {"toolbar": {"refresh": True}},
                } for row in rows],
                "hiddenWidgets": self.hidden,
            }
        elif path in ("notice/inbox/", "bulletin/public/home/"):
            titles = (
                ["研发工作台试点通知", "资料归档安排"] if path == "notice/inbox/"
                else ["研发流程手册", "设计评审材料模板", "常用试验标准索引"]
            )
            data = [dict(id=i, notice=i, title=title, notice_title=title, publish_at="2026-11-30 10:00:00")
                    for i, title in enumerate(titles, 1)]
        elif path == "sso_app_links/public/":
            data = APPLICATIONS
        elif path == "portal/workspace/search/":
            term = query["q"][0].lower()
            data = {
                "apps": [app for app in APPLICATIONS if term in f"{app['name']} {app.get('system_code', '')}".lower()],
                "bulletins": [SEARCH_BULLETIN] if term in SEARCH_BULLETIN["title"] else [],
            }
        elif path == "bulletin/public/42/":
            data = {**SEARCH_BULLETIN, "content": "<p>研发流程手册示例正文</p>", "attachments": []}
        elif path == "portal/widget-types/market/":
            data = [dict(id=1, code="article-list", name="文章列表", default_slot="center", description="显示最新文章")]
        elif path == "portal/user-layout/":
            body = request.post_data_json
            if self.conflict:
                return await route.fulfill(status=409, json={"code": 409, "msg": "模板已更新", "data": {}})
            self.personal_writes.append(body)
            for item in body["overrides"]:
                if item["hidden"]:
                    card = next(row for row in self.widgets if row["id"] == item["instance"])
                    self.widgets.remove(card)
                    self.hidden.append({**card, "source": "template", "layout": {"slot": card["slot"]}})
            for item in body["add_widgets"]:
                self.widgets.append({**item, "id": "u11", "source": "user"})
            self.widgets = [row for row in self.widgets if row["id"] not in {f"u{item}" for item in body["remove_widgets"]}]
            data = {}
        elif path == "portal/pages/ensure-draft/":
            data = {"draft": dict(id=1, name="研发门户首页", layout_mode="slot", layout_config=LAYOUT),
                    "draft_version": "draft-v3", "published_version": "v2", "has_release": True}
        elif path == "portal/widget-instances/":
            data = [
                dict(id=1, page=1, title="研发公告", widget_type=1, slot="left", sort=1, scope_type=3, status=1, config={}, chrome={"personalizationRequired": True}),
                dict(id=2, page=1, title="研发资料", widget_type=1, slot="left", sort=2, scope_type=3, status=1, config={}),
            ]
        elif path == "portal/widget-instances/batch_layout/":
            self.admin_writes.append(request.post_data_json)
            data = {}
        elif path == "system/role/all_role/":
            data = [{"id": 15, "name": "研发工程师"}]
        elif path == "portal/widget-instances/2/" and request.method == "PUT":
            self.card_updates.append(request.post_data_json)
            data = request.post_data_json
        else:
            return await super().handle(route)
        await route.fulfill(status=200, json={"code": 2000, "msg": "测试数据", "data": data})


async def test_employee(page, fixtures):
    await page.goto(f"{BASE}/#/portal-home")
    await expect(page.get_by_role("heading", name="研发门户首页")).to_be_visible()
    await expect(page.get_by_role("button", name="消息中心", exact=True)).to_be_visible()
    await expect(page.get_by_text("研发流程手册", exact=True)).to_be_visible()
    await page.screenshot(path=OUT / "home-desktop.png", animations="disabled")
    await page.get_by_role("button", name="消息中心", exact=True).click()
    await expect(page.get_by_role("tab", name="我的接收")).to_have_attribute("aria-selected", "true")
    await page.goto(f"{BASE}/#/portal-home")
    await page.get_by_role("button", name="工作台搜索").click()
    finder = page.get_by_role("dialog", name="工作台搜索")
    search = finder.get_by_role("textbox", name="搜索应用与资讯")
    await expect(search).to_be_focused()
    await search.fill("plm")
    await expect(finder.get_by_role("button", name="研发资料库")).to_be_visible()
    await expect(finder.get_by_role("button", name="质量管理")).to_have_count(0)
    await search.fill("质量")
    await expect(finder.get_by_role("button", name="质量管理 暂不可用")).to_be_disabled()
    await search.press("Escape")
    await expect(finder).to_have_count(0)
    await page.get_by_role("button", name="工作台搜索").click()
    await search.fill("研发")
    await expect(finder.get_by_role("button", name="研发资料库")).to_be_visible()
    await finder.get_by_role("button", name="研发流程手册").click()
    await expect(page.get_by_text("研发流程手册示例正文", exact=True)).to_be_visible()
    await page.goto(f"{BASE}/#/portal-home")
    await page.get_by_role("button", name="自定义", exact=True).click()
    await expect(page.get_by_text("全局必显")).to_be_visible()
    await expect(page.get_by_role("button", name="隐藏 研发公告")).to_have_count(0)
    await page.get_by_role("button", name="研发资料上移").press("Enter")
    personal_columns = page.locator(".portal-engine__column--edit")
    await expect(personal_columns.first.locator(".portal-engine__drag-item").first).to_contain_text("研发资料")
    personal_title = page.locator(".portal-engine__drag-title").filter(has_text="研发资料")
    await personal_title.drag_to(personal_columns.nth(1).locator(".portal-engine__drag-body"), target_position={"x": 32, "y": 48})
    await expect(personal_columns.nth(1).locator(".portal-engine__drag-title").filter(has_text="研发资料")).to_be_visible()
    await page.get_by_role("button", name="移除 已有个人组件").click()
    await page.get_by_role("button", name="隐藏 研发资料").click()
    await page.get_by_role("button", name="添加组件", exact=True).click()
    await page.get_by_role("button", name="添加 文章列表").click()
    assert not fixtures.personal_writes
    await page.get_by_role("button", name="取消", exact=True).click()
    await page.get_by_role("button", name="放弃改动").click()
    await expect(page.locator(".portal-card__title").get_by_text("已有个人组件")).to_be_visible()
    assert not fixtures.personal_writes

    await page.get_by_role("button", name="自定义", exact=True).click()
    await page.get_by_role("button", name="隐藏 研发资料").click()
    await page.get_by_role("button", name="移除 已有个人组件").click()
    await page.get_by_role("button", name="添加组件", exact=True).click()
    await page.get_by_role("button", name="添加 文章列表").click()
    await page.get_by_role("button", name="保存", exact=True).click()
    await expect(page.get_by_role("button", name="自定义", exact=True)).to_be_visible()
    assert fixtures.personal_writes[-1]["overrides"][0]["hidden"]
    assert fixtures.personal_writes[-1]["remove_widgets"] == [10]
    assert fixtures.personal_writes[-1]["add_widgets"][0]["widget_type"] == 1
    await page.get_by_role("button", name="自定义", exact=True).click()
    await expect(page.get_by_role("button", name="显示 研发资料")).to_be_visible()
    await page.get_by_role("button", name="显示 研发资料").click()
    fixtures.conflict = True
    await page.get_by_role("button", name="保存", exact=True).click()
    await expect(page.get_by_role("button", name="重新加载并重新编辑")).to_be_visible()
    await expect(page.get_by_role("button", name="隐藏 研发资料")).to_be_visible()
    await expect(page.get_by_text("Request failed with status code 409")).to_have_count(0)
    await expect(page.get_by_text("布局已保存", exact=True)).to_have_count(0)
    await page.set_viewport_size({"width": 390, "height": 844})
    await page.screenshot(path=OUT / "personal-mobile.png", animations="disabled")
    assert await page.evaluate("document.documentElement.scrollWidth === document.documentElement.clientWidth")
    await page.get_by_role("button", name="添加组件", exact=True).click()
    await assert_layer_fits(page, ".dms-page-dialog:visible")


async def test_admin(page, fixtures):
    await page.goto(f"{BASE}/#/portal_admin")
    await expect(page.get_by_role("button", name="研发资料上移")).to_be_visible()
    await page.screenshot(path=OUT / "admin-desktop.png", animations="disabled")
    card = page.locator(".portal-admin__drag-item").filter(has_text="研发资料")
    await card.get_by_role("button", name="配置").click()
    form = page.get_by_role("dialog", name="配置卡片")
    await form.get_by_role("combobox", name="可见范围").press("ArrowDown")
    await page.get_by_role("option", name="按角色", exact=True).click()
    await form.get_by_role("combobox", name="可见角色").press("ArrowDown")
    await page.get_by_role("option", name="研发工程师", exact=True).click()
    await form.get_by_role("combobox", name="可见角色").press("Escape")
    await expect(page.get_by_role("option", name="研发工程师", exact=True)).to_be_hidden()
    await form.get_by_role("checkbox", name="全局必显").check()
    await form.get_by_role("button", name="保存", exact=True).click()
    await expect(form).to_have_count(0)
    assert fixtures.card_updates[-1]["target_role"] == [15]
    assert fixtures.card_updates[-1]["chrome"]["personalizationRequired"] is True
    admin_columns = page.locator(".portal-admin__column")
    heading = page.locator(".portal-admin__drag-heading").filter(has_text="研发资料")
    await heading.drag_to(admin_columns.nth(1).locator(".portal-admin__drag-body"), target_position={"x": 32, "y": 40})
    await expect(admin_columns.nth(1).locator(".portal-admin__drag-heading").filter(has_text="研发资料")).to_be_visible()
    await heading.drag_to(admin_columns.first.locator(".portal-admin__drag-item").first, target_position={"x": 36, "y": 12})
    await expect(admin_columns.first.locator(".portal-admin__drag-item").first).to_contain_text("研发资料")
    await expect(page.get_by_text("排版未保存", exact=True)).to_be_visible()
    await page.get_by_role("button", name="预览草稿").click()
    await expect(page.get_by_text("管理员草稿预览", exact=True)).to_be_visible()
    assert fixtures.admin_writes[-1]["items"][0]["id"] == 2
    await expect(page.locator(".portal-card__title").first).to_have_text("研发资料")
    await expect(page.get_by_role("button", name="自定义", exact=True)).to_have_count(0)


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        for test in (test_employee, test_admin):
            fixtures = WorkspaceFixtures()
            context = await context_for(browser, fixtures)
            await context.route("https://example.test/**", lambda route: route.fulfill(status=200, body="应用目标页"))
            page = await context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            await test(page, fixtures)
            assert not errors, errors
            await context.close()
        await browser.close()
    print("门户工作台浏览器回归通过")


if __name__ == "__main__":
    asyncio.run(main())
