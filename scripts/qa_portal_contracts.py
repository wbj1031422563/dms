"""验证门户管理端和运行时的组件契约。浏览器只使用本地模拟业务接口。"""
import asyncio
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import async_playwright, expect

from qa_page_foundation import BASE, Fixtures, assert_layer_fits, context_for

OUT = Path(__file__).resolve().parents[1] / "qa-artifacts" / "portal-contracts"
DIALOG = ".dms-page-dialog:visible"


class ContractFixtures(Fixtures):
    def __init__(self):
        super().__init__()
        self.review_mode = "invalid"
        self.publish_attempts = []
        self.impact_mode = "blocking"
        self.type_attempts = []
        self.schema = {"count": {"type": "int", "default": 5, "min": 1, "max": 20, "userEditable": True}}
        self.feeds = []

    async def handle(self, route):
        request = route.request
        path = urlsplit(request.url).path.split("/api/", 1)[-1]
        status, code = 200, 2000
        if path == "portal/pages/publish-review/":
            errors = ["通知列表：显示条数超出范围"] if self.review_mode == "invalid" else []
            current = self.review_mode == "current"
            row = dict(id=1, title="通知列表", type="article-list", component_version=99 if self.review_mode == "unsupported" else 1,
                       revision="a" * 64, errors=errors, placeholder=False, deleted=False, enabled=True, runnable=True, contract_changed=True)
            data = dict(items=[None if self.review_mode == "malformed" else row], errors=errors, warnings=[],
                        review_token=("d" if current else "c") * 64, draft_version="draft-v4" if current else "draft-v3",
                        summary={"instances": 1, "binding_changes": 1, "deleted": 0})
        elif path == "portal/pages/publish-draft/":
            self.publish_attempts.append(request.post_data_json)
            await asyncio.sleep(0.3)
            data = {"release_id": 3}
            if len(self.publish_attempts) == 1:
                status, code = 409, 409
        elif path == "portal/widget-types/":
            data = [dict(id=1, name="通知列表", code="article-list", category="info", status=1, allow_user_add=True,
                         is_builtin=True, config_schema=self.schema, contract_revision="a" * 64, definition_version="v1")]
        elif path == "portal/widget-types/1/impact/":
            blocked = self.impact_mode == "blocking"
            current = self.impact_mode == "current"
            data = dict(counts=dict(bound_templates=2, legacy_templates=int(blocked), drafts=1, bound_personal=3, legacy_personal=0),
                        samples=[], blocking=["未绑定模板配置不兼容"] if blocked else [], blocking_count=int(blocked),
                        base_revision="a" * 64, contract_revision="b" * 64,
                        base_definition_version="v2" if current else "v1", impact_token=("e" if current else "c") * 64)
        elif path == "portal/widget-types/1/" and request.method == "PUT":
            self.type_attempts.append(request.post_data_json)
            data = {}
            if len(self.type_attempts) == 1:
                status, code = 409, 409
            else:
                self.schema = request.post_data_json["config_schema"]
        elif path == "portal/home/":
            widgets = []
            for i, (type_code, version, state) in enumerate([
                ("profile-card", 1, "bound"), ("article-list", 99, "bound"), ("article-list", None, "bound"),
                ("toString", 1, "bound"), ("article-list", 1, "invalid"),
            ], 1):
                runtime = dict(format=1, typeCode=type_code, state=state, revision="a" * 64)
                if version is not None:
                    runtime["componentVersion"] = version
                widgets.append(dict(id=i, type=type_code, title=f"测试组件 {i}", layout={"slot": "center", "sort": i},
                                    config={"dataSource": "inform_notic"}, chrome={"showHeader": True}, runtime=runtime))
            data = dict(page=dict(code="home", version="v2", layoutConfig={"slots": [{"flag": "center", "size": "100%"}]}), widgets=widgets)
        else:
            if path in {"notice/inbox/", "bulletin/public/home/", "daily_tips/home/"}:
                self.feeds.append(path)
            return await super().handle(route)
        await route.fulfill(status=status, json={"code": code, "data": data, "msg": "模拟数据" if status == 200 else "定义已变化，请重新检查"})


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        fixtures = ContractFixtures()
        context = await context_for(browser, fixtures)
        page = await context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        await page.goto(f"{BASE}/#/portal_admin", wait_until="networkidle")
        await page.get_by_role("button", name="发布草稿", exact=True).click()
        dialog = page.locator(DIALOG)
        confirm = dialog.get_by_role("button", name="确认发布", exact=True)
        recheck = dialog.get_by_role("button", name="重新检查", exact=True)
        await expect(dialog.get_by_text("存在 1 项问题，暂不能发布")).to_be_visible()
        await expect(confirm).to_be_disabled()
        fixtures.review_mode = "unsupported"
        await recheck.click()
        await expect(dialog.get_by_text("通知列表：当前前端未安装对应的组件运行版本")).to_be_visible()
        await expect(confirm).to_be_disabled()
        fixtures.review_mode = "malformed"
        await recheck.click()
        await expect(dialog.get_by_text("发布检查加载失败")).to_be_visible()
        await expect(confirm).to_be_disabled()
        assert not fixtures.publish_attempts

        fixtures.review_mode = "valid"
        await recheck.click()
        await expect(confirm).to_be_enabled()
        note = dialog.get_by_placeholder("发布说明（选填）")
        await note.fill("门户契约验证")
        for width in (1280, 600, 390):
            await page.set_viewport_size({"width": width, "height": 800})
            await assert_layer_fits(page, DIALOG)
            await expect(confirm).to_be_in_viewport()
            await page.screenshot(path=OUT / f"publish-{width}.png", animations="disabled")
        await confirm.click()
        await expect(dialog.get_by_text("检查后配置已变化，请重新检查并确认")).to_be_visible()
        await expect(confirm).to_be_disabled()
        fixtures.review_mode = "current"
        await recheck.click()
        await expect(note).to_have_value("门户契约验证")
        await confirm.click()
        await expect(dialog).to_have_count(0)
        assert len(fixtures.publish_attempts) == 2
        assert fixtures.publish_attempts[-1] == dict(page_code="home", draft_version="draft-v4", note="门户契约验证", review_token="d" * 64)

        await page.set_viewport_size({"width": 1280, "height": 900})
        await page.get_by_role("tab", name="组件库", exact=True).click()
        await page.get_by_role("button", name="设计 Schema", exact=True).click()
        default = dialog.get_by_placeholder("JSON 或数字").first
        impact = dialog.get_by_role("region", name="组件修改影响")
        check = dialog.get_by_role("button", name="检查影响", exact=True)
        save = dialog.get_by_role("button", name="保存 Schema", exact=True)
        await default.fill("10")
        await check.click()
        await expect(impact.get_by_text("未绑定模板配置不兼容")).to_be_visible()
        await save.click()
        assert not fixtures.type_attempts
        await default.fill("11")
        await expect(impact.get_by_text("候选定义已修改，请重新检查影响")).to_be_visible()
        fixtures.impact_mode = "valid"
        await check.click()
        await expect(impact).to_contain_text("个人组件 3 个")
        await expect(impact.get_by_text("未绑定模板配置不兼容")).to_have_count(0)
        await page.set_viewport_size({"width": 390, "height": 800})
        await assert_layer_fits(page, DIALOG)
        await expect(save).to_be_in_viewport()
        await impact.scroll_into_view_if_needed()
        await expect(page.locator(".el-message:visible, .el-notification:visible")).to_have_count(0, timeout=7000)
        await page.screenshot(path=OUT / "schema-390.png", animations="disabled")
        accept = page.locator(".el-message-box:visible").get_by_role("button", name=re.compile(r"^(确定|OK)$"))
        await save.click()
        await accept.click()
        await expect(impact.get_by_text("候选定义已修改，请重新检查影响")).to_be_visible()
        await expect(default).to_have_value("11")
        fixtures.impact_mode = "current"
        await save.click()
        await accept.click()
        await expect(dialog).to_have_count(0)
        assert len(fixtures.type_attempts) == 2
        change = fixtures.type_attempts[-1]
        assert set(change) == {"config_schema", "base_contract_revision", "base_definition_version", "impact_token"}
        assert change["config_schema"]["count"]["default"] == 11 and change["impact_token"] == "e" * 64
        assert change["base_definition_version"] == "v2"

        await page.goto(f"{BASE}/#/portal-home", wait_until="networkidle")
        await expect(page.locator(".profile-card")).to_be_visible()
        await expect(page.get_by_text("该卡片暂不可用", exact=True)).to_have_count(4)
        assert not fixtures.feeds, fixtures.feeds
        assert not errors, errors
        (OUT / "result.json").write_text(json.dumps({
            "status": "passed", "viewport_widths": [1280, 600, 390], "publish_attempts": 2,
            "type_update_attempts": 2, "isolated_cards": 4, "unexpected_feed_requests": fixtures.feeds, "page_errors": errors,
        }, indent=2), encoding="utf-8")
        await browser.close()
        print("Portal contract browser regression passed.")


if __name__ == "__main__":
    asyncio.run(main())
