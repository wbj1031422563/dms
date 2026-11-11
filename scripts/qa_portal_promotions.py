"""图文弹窗和自定义位置浏览器回归，模拟业务接口与图片响应。"""
import asyncio
import json
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image
from playwright.async_api import async_playwright, expect

from qa_page_foundation import BASE, Fixtures, assert_layer_fits, context_for

OUT = Path(__file__).resolve().parents[1] / "qa-artifacts" / "portal-promotions"


class PromotionFixtures(Fixtures):
    def __init__(self):
        super().__init__()
        self.draft = dict(title="研发培训", mode="dialog", position={"preset": "center", "x": 50, "y": 50, "width": 480},
                          blocks=[], pages=["home"], scope_type=3, target_ids=[], starts_at=None, ends_at=None, frequency="once", priority=50)
        self.images = []
        self.published = False
        self.events = []
        data = BytesIO()
        Image.new("RGB", (320, 140), (39, 75, 122)).save(data, "PNG")
        self.image = data.getvalue()

    def detail(self):
        return dict(id=9, draft=self.draft, version="a" * 64, enabled=self.published, published_version=int(self.published), images=self.images)

    async def handle(self, route):
        request = route.request
        path = urlsplit(request.url).path.split("/api/", 1)[-1]
        if path == "portal/promotions/manage/":
            if request.method == "POST":
                self.draft["title"] = request.post_data_json["title"]
                data = self.detail()
            else:
                data = {"items": [], "pages": [{"name": "研发门户首页", "code": "home"}]}
        elif path == "portal/promotions/manage/9/":
            self.draft = request.post_data_json["draft"]
            data = self.detail()
        elif path == "portal/promotions/9/images/":
            data = {"id": 7, "name": "培训.png"}
            self.images = [data]
        elif path == "portal/promotions/9/images/7/":
            return await route.fulfill(content_type="image/png", body=self.image)
        elif path == "portal/promotions/9/publish/":
            self.published = True
            data = self.detail()
        elif path == "portal/promotions/active/":
            data = dict(id=9, version=1, **self.draft) if self.published and "displayed" not in self.events else None
        elif path == "portal/promotions/9/events/":
            self.events.append(request.post_data_json["event"])
            data = {"accepted": True}
        elif path == "portal/home/":
            data = {"page": {"code": "home", "name": "研发门户首页", "layoutConfig": {"slots": [{"flag": "center", "size": "100%"}]}}, "widgets": []}
        else:
            return await super().handle(route)
        await route.fulfill(json={"code": 2000, "data": data})


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        fixtures = PromotionFixtures()
        context = await context_for(browser, fixtures)
        page = await context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        await page.goto(f"{BASE}/#/portal_admin", wait_until="networkidle")
        await page.get_by_role("button", name="门户运营", exact=True).click()
        await page.get_by_role("textbox", name="新投放名称").fill("研发培训")
        await page.get_by_role("button", name="新建投放", exact=True).click()
        manager = page.get_by_role("dialog", name="编辑门户投放")
        await manager.get_by_role("button", name="添加文字").click()
        editor = manager.get_by_role("textbox", name="投放文字")
        await editor.fill("欢迎参加培训")
        await editor.press("Control+a")
        await manager.get_by_role("button", name="加粗").click()
        await manager.locator(".ql-picker.ql-size .ql-picker-label").click()
        await manager.locator('.ql-picker.ql-size .ql-picker-item[data-value="huge"]').click()
        await manager.locator(".ql-picker.ql-color .ql-picker-label").click()
        await manager.locator('.ql-picker.ql-color .ql-picker-item[data-value="#e60000"]').click()
        await manager.get_by_role("button", name="添加图片").click()
        await manager.locator('input[type="file"]').set_input_files({"name": "培训.png", "mimeType": "image/png", "buffer": fixtures.image})
        await manager.get_by_role("textbox", name="图片说明").fill("培训海报")
        await manager.get_by_role("button", name="预览", exact=True).click()
        preview = page.get_by_role("dialog", name="预览 · 研发培训")
        await expect(preview.get_by_role("img", name="培训海报")).to_be_visible()
        styled = preview.get_by_text("欢迎参加培训", exact=True)
        await expect(styled).to_have_css("font-weight", "700")
        await expect(styled).to_have_css("color", "rgb(230, 0, 0)")
        assert await styled.evaluate("(el) => parseFloat(getComputedStyle(el).fontSize) > parseFloat(getComputedStyle(el.parentElement).fontSize)")
        await assert_layer_fits(page, ".portal-promotion-dialog:visible")
        await page.screenshot(path=OUT / "preview-1280.png", animations="disabled")
        await preview.get_by_role("button", name="关闭", exact=True).click()
        await expect(preview).to_have_count(0)
        assert not fixtures.events

        await manager.get_by_role("combobox", name="弹窗位置").press("ArrowDown")
        await page.get_by_role("option", name="自定义百分比").click()
        for name in ("水平位置", "垂直位置"):
            control = manager.get_by_role("spinbutton", name=name)
            await control.fill("100")
            await control.press("Tab")
        await manager.get_by_text("固定飘窗", exact=True).click()
        await manager.get_by_role("button", name="预览", exact=True).click()
        floating = page.get_by_role("complementary", name="预览 · 研发培训")
        await expect(floating).to_be_visible()
        await assert_layer_fits(page, ".portal-promotion-float")
        await floating.get_by_role("button", name="关闭").click()
        await manager.get_by_text("弹窗", exact=True).click()
        await manager.get_by_role("button", name="发布当前内容").click()
        await page.locator(".el-message-box:visible").get_by_role("button", name="发布", exact=True).click()
        await expect(page.get_by_text("投放已发布", exact=True)).to_be_visible()
        assert fixtures.draft["position"] == {"preset": "custom", "x": 100, "y": 100, "width": 480}

        await page.set_viewport_size({"width": 390, "height": 800})
        await page.goto(f"{BASE}/#/portal-home", wait_until="networkidle")
        live = page.get_by_role("dialog", name="研发培训", exact=True)
        await expect(live.get_by_role("img", name="培训海报")).to_be_visible()
        await assert_layer_fits(page, ".portal-promotion-dialog:visible")
        panel = page.locator(".portal-promotion-dialog:visible")
        await page.wait_for_function("el => Math.abs(innerHeight - el.getBoundingClientRect().bottom - 16) < 2", arg=await panel.element_handle())
        box = await panel.bounding_box()
        assert box and 8 <= 800 - box["y"] - box["height"] <= 32, box
        await expect(live.get_by_role("button", name="关闭", exact=True)).to_be_in_viewport()
        await page.screenshot(path=OUT / "published-390.png", animations="disabled")
        await live.get_by_role("button", name="关闭", exact=True).click()
        await expect(live).to_have_count(0)
        await page.reload(wait_until="networkidle")
        await expect(live).to_have_count(0)
        assert fixtures.events == ["displayed", "dismissed"], fixtures.events
        assert not errors, errors
        (OUT / "result.json").write_text(json.dumps({"status": "passed", "events": fixtures.events, "widths": [1280, 390]}), encoding="utf-8")
        await browser.close()
        print("Portal promotion browser regression passed.")


if __name__ == "__main__":
    asyncio.run(main())
