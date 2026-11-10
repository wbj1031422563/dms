"""通过真实门户配置弹窗验证 Schema 默认值、条件显隐及无效输入阻断。"""
import asyncio
import json
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import async_playwright, expect
from qa_page_foundation import BASE, Fixtures, context_for

SCHEMA = {
    'zero': {'type': 'int', 'label': '零值', 'min': 0, 'max': 10, 'default': 0, 'required': True},
    'enabled': {'type': 'bool', 'label': '关闭状态', 'default': False, 'required': True},
    'mode': {'type': 'enum', 'label': '模式', 'items': ['advanced', 'simple'], 'default': 'advanced', 'required': True},
    'child': {'type': 'string', 'label': '条件字段', 'required': True, 'visibleWhen': {'field': 'mode', 'equals': 'advanced'}},
    'ids': {'type': 'array', 'label': '整数数组', 'items': 'int', 'minItems': 1, 'maxItems': 2, 'default': [1], 'required': True},
    'payload': {'type': 'json', 'label': '对象参数', 'default': {'ok': True}, 'required': True},
}


class SchemaFixtures(Fixtures):
    def __init__(self):
        super().__init__()
        self.saved = []

    async def handle(self, route):
        if route.request.resource_type not in ('fetch', 'xhr'):
            return await route.continue_()
        path = urlsplit(route.request.url).path.split('/api/', 1)[-1]
        if path == 'portal/widget-types/':
            return await route.fulfill(json={'code': 2000, 'data': [dict(id=1, code='article-list', name='表单测试', category='info', status=1, config_schema=SCHEMA)]})
        if path == 'portal/widget-instances/1/' and route.request.method == 'PUT':
            self.saved.append(route.request.post_data_json)
            return await route.fulfill(json={'code': 2000, 'data': {}})
        return await super().handle(route)


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        fixtures = SchemaFixtures()
        context = await context_for(browser, fixtures)
        page = await context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        await page.goto(BASE + '/#/portal_admin', wait_until='networkidle')
        await page.get_by_role('tab', name='卡片实例', exact=True).click()
        await page.get_by_role('button', name='配置', exact=True).click()
        dialog = page.locator('.portal-admin__dialog--form:visible')
        field = lambda name: dialog.locator(f'[data-schema-field="{name}"]')
        await expect(field('child')).to_be_visible()
        await expect(field('ids').locator('input')).to_have_value('[1]')
        assert json.loads(await field('payload').locator('textarea').input_value()) == {'ok': True}
        await dialog.get_by_role('button', name='保存', exact=True).click()
        await expect(field('child')).to_contain_text('不能为空')
        assert not fixtures.saved
        await field('ids').locator('input').fill('[1,')
        await field('child').locator('input').fill('已填写')
        await expect(field('ids').locator('input')).to_have_value('[1,')
        await dialog.get_by_role('button', name='保存', exact=True).click()
        assert not fixtures.saved
        await field('ids').locator('input').fill('[true]')
        await dialog.get_by_role('button', name='保存', exact=True).click()
        await expect(field('ids')).to_contain_text('整数')
        assert not fixtures.saved
        await field('ids').locator('input').fill('[1,2]')
        await field('payload').locator('textarea').fill('{"ok":')
        await dialog.get_by_role('button', name='保存', exact=True).click()
        await expect(field('payload')).to_contain_text('JSON 对象')
        assert not fixtures.saved
        await field('payload').locator('textarea').fill('{"ok":true}')
        await dialog.get_by_role('button', name='保存', exact=True).click()
        await expect(dialog).to_have_count(0)
        config = fixtures.saved[-1]['config']
        assert config['zero'] == 0 and config['enabled'] is False and config['mode'] == 'advanced'
        assert config['ids'] == [1, 2] and config['payload'] == {'ok': True}
        assert not errors, errors
        output = Path(__file__).resolve().parents[1] / 'qa-artifacts/page-guide/schema-result.json'
        output.write_text(json.dumps({'mode': 'local_mock', 'default_values_saved': True, 'default_condition_visible': True, 'invalid_draft_preserved': True, 'invalid_input_blocked': True, 'errors': errors}), encoding='utf-8')
        print(output.read_text(encoding='utf-8'))
        await context.close()
        await browser.close()


if __name__ == '__main__':
    asyncio.run(main())
