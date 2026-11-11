"""门户维护浏览器回归，使用模拟 API 验证页面路由和提交对象。"""
import asyncio
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.async_api import async_playwright, expect

from qa_page_foundation import BASE, Fixtures, assert_layer_fits, context_for

OUT = Path(__file__).resolve().parents[1] / "qa-artifacts" / "portal-topics"
TOPIC = "research-topic"


class TopicFixtures(Fixtures):
    def __init__(self):
        super().__init__()
        self.created = False
        self.published = False
        self.settings = {"scope_type": 3, "target_role": [], "target_dept": [], "status": 1}
        self.writes = []

    async def handle(self, route):
        request = route.request
        parsed = urlsplit(request.url)
        path = parsed.path.split("/api/", 1)[-1]
        query = parse_qs(parsed.query)
        topic = dict(id=8, code=TOPIC, name="研发专题", has_release=self.published, **self.settings)
        layout = {"slots": [{"flag": "center", "size": "100%"}]}
        status, code = 200, 2000
        if path == "portal/pages/topics/":
            if request.method == "POST":
                self.writes.append((path, request.post_data_json))
                self.created = True
                data = topic
            else:
                data = [topic] if self.created else []
        elif path == "portal/pages/ensure-draft/":
            name = request.post_data_json["page_code"]
            data = dict(draft=dict(id=8 if name == TOPIC else 1, name="研发专题" if name == TOPIC else "研发门户首页",
                                   code=name + "__draft", layout_config=layout, layout_mode="slot"), draft_version=f"draft-{name}",
                        published_version=f"formal-{name}", has_release=name == "home" or self.published)
        elif path == "portal/widget-instances/":
            page_id = int(query["page_id"][0])
            data = [dict(id=page_id, page=page_id, title="专题卡片" if page_id == 8 else "首页卡片",
                         widget_type=1, slot="center", sort=1, scope_type=3, status=1, config={})]
        elif path == "portal/pages/publish-review/":
            assert request.post_data_json["page_code"] == TOPIC
            data = dict(review_token="a" * 64, draft_version=f"draft-{TOPIC}", items=[], errors=[], warnings=[],
                        summary={"instances": 1, "binding_changes": 1, "deleted": 0})
        elif path == "portal/pages/publish-draft/":
            self.writes.append((path, request.post_data_json))
            self.published = True
            data = {"release_id": 8}
        elif path == "portal/pages/releases/":
            assert query["page_code"] == [TOPIC]
            data = [dict(id=8, version=1, contract_state="bound", note="专题发布")]
        elif path == "portal/pages/rollback-release/":
            self.writes.append((path, request.post_data_json))
            data = {"release_id": 9, "version": 2}
        elif path == "portal/pages/8/topic-settings/":
            self.settings.update(request.post_data_json)
            data = {**topic, **self.settings}
        elif path == "system/role/all_role/":
            data = [{"id": 11, "name": "专题查看角色"}]
        elif path == "portal/navigation/":
            data = {"groups": [{"name": "专题门户", "placement": "menu", "items": [
                {"kind": "topic", "id": 8, "code": TOPIC, "name": "研发专题"},
            ]}] if self.published else []}
        elif path == "portal/home/":
            page_code = query.get("code", ["home"])[0]
            preview = query.get("preview") == ["draft"]
            if page_code == TOPIC and not self.published:
                status, code, data = 403, 403, None
            else:
                data = dict(page=dict(name="研发专题" if page_code.startswith(TOPIC) else "研发门户首页",
                                      code=page_code, preview=preview, layoutConfig=layout), widgets=[])
        else:
            return await super().handle(route)
        await route.fulfill(status=status, json={"code": code, "msg": "专题测试数据", "data": data})


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        fixtures = TopicFixtures()
        context = await context_for(browser, fixtures)
        page = await context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        dialog = page.locator(".dms-page-dialog:visible")
        await page.goto(f"{BASE}/#/portal_admin", wait_until="networkidle")
        await expect(page.get_by_text("首页卡片", exact=True).first).to_be_visible()
        await page.get_by_role("button", name="门户维护", exact=True).click()
        await dialog.get_by_role("button", name="复制", exact=True).click()
        form = page.get_by_role("dialog", name="复制正式页面")
        await form.get_by_role("textbox", name="页面名称").fill("研发专题")
        await form.get_by_role("textbox", name="页面标识").fill(TOPIC)
        await form.get_by_role("button", name="创建草稿").click()
        await expect(page.get_by_role("tab", name="专题排版")).to_be_visible()
        await expect(page.get_by_text("专题卡片", exact=True).first).to_be_visible()
        await page.get_by_role("button", name="预览草稿", exact=True).click()
        await expect(page).to_have_url(re.compile(r"/portal-page/research-topic\?preview=draft$"))
        await expect(page.get_by_text("管理员草稿预览", exact=True)).to_be_visible()
        await expect(page.get_by_role("button", name="自定义", exact=True)).to_have_count(0)
        await page.get_by_role("button", name="返回门户维护", exact=True).click()
        await expect(page.get_by_text("专题卡片", exact=True).first).to_be_visible()
        await page.get_by_role("button", name="发布草稿", exact=True).click()
        await dialog.get_by_role("button", name="确认发布", exact=True).click()
        await expect(dialog).to_have_count(0)
        await page.get_by_role("button", name="发布历史", exact=True).click()
        await dialog.get_by_role("button", name="回滚", exact=True).click()
        await page.locator(".el-message-box:visible").get_by_role("button", name="回滚", exact=True).click()
        await expect(dialog).to_have_count(0)
        row = dialog.get_by_role("row").filter(has_text="研发专题")
        for width in (1280, 390):
            await page.set_viewport_size({"width": width, "height": 800})
            await expect(page.get_by_role("tab", name="专题排版")).to_be_visible()
            await page.get_by_role("button", name="门户维护", exact=True).click()
            await expect(row.get_by_text("已发布")).to_be_visible()
            await assert_layer_fits(page, ".dms-page-dialog:visible")
            await page.screenshot(path=OUT / f"catalog-{width}.png", animations="disabled")
            if width != 390:
                await page.keyboard.press("Escape")
                await expect(dialog).to_have_count(0)
        await row.get_by_role("button", name="范围与状态", exact=True).click()
        settings = page.get_by_role("dialog", name="专题范围与状态")
        await settings.get_by_role("combobox", name="可见范围").press("ArrowDown")
        await page.get_by_role("option", name="指定角色", exact=True).click()
        await settings.get_by_role("combobox", name="可见对象").press("ArrowDown")
        await page.get_by_role("option", name="专题查看角色", exact=True).click()
        await settings.get_by_role("combobox", name="可见对象").press("Escape")
        await expect(settings.get_by_role("combobox", name="可见对象")).to_have_attribute("aria-expanded", "false")
        await expect(settings.get_by_role("button", name="保存设置", exact=True)).to_be_in_viewport()
        await page.screenshot(path=OUT / "settings-390.png", animations="disabled")
        await settings.get_by_role("button", name="保存设置", exact=True).click()
        await expect(settings).to_have_count(0)
        assert fixtures.settings["target_role"] == [11]
        await row.get_by_role("button", name="查看正式页", exact=True).click()
        await expect(page).to_have_url(re.compile(r"/portal-page/research-topic$"))
        await expect(page.locator(".portal-engine__bar-title")).to_have_text("研发专题")
        await expect(page.get_by_role("button", name="自定义", exact=True)).to_have_count(0)
        await page.get_by_role("button", name="返回门户首页", exact=True).click()
        await expect(page.get_by_role("button", name="自定义", exact=True)).to_be_visible()
        await page.get_by_role("button", name="专题门户", exact=True).click()
        await page.get_by_role("menuitem", name="研发专题", exact=True).click()
        await expect(page).to_have_url(re.compile(r"/portal-page/research-topic$"))
        assert [body.get("page_code") for _, body in fixtures.writes] == [None, TOPIC, TOPIC], fixtures.writes
        assert fixtures.writes[0][1] == {"name": "研发专题", "code": TOPIC, "copy_from": "home"}
        assert not errors, errors
        (OUT / "result.json").write_text(json.dumps({"status": "passed", "viewport_widths": [1280, 390], "page_errors": errors}), encoding="utf-8")
        await browser.close()
        print("Portal topic browser regression passed.")


if __name__ == "__main__":
    asyncio.run(main())
