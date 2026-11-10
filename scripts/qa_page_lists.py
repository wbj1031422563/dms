"""公共列表契约回归：服务端分页、筛选提交、选择清理及末页收缩。"""
import asyncio
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.async_api import async_playwright, expect
from qa_page_foundation import BASE, context_for
from qa_page_guides import GuideFixtures

OUT = Path(__file__).resolve().parents[1] / 'qa-artifacts/page-lists'


class ListFixtures(GuideFixtures):
    def __init__(self):
        super().__init__()
        self.notice_ids = list(range(1, 22))
        self.guide_ids = list(range(1, 42))
        self.list_requests = []
        self.mutations = []
        self.failure = ''
        self.volatile_totals = []

    async def handle(self, route):
        req = route.request
        if req.resource_type not in ('fetch', 'xhr'):
            return await route.continue_()
        parsed = urlsplit(req.url)
        path = parsed.path.split('/api/', 1)[-1]
        if path == 'system/menu/web_router/':
            data = [dict(id=i, parent=None, title=title, web_path=url, component_name=name, component=component, visible=True, cache=False, is_affix=False, is_iframe=False, link_url='', icon='Platform') for i, (title, url, name, component) in enumerate([
                ('页面引导', '/page_guide', 'pageGuideAdmin', '/pageGuide/index'),
                ('通知管理', '/notice_manage', 'noticeManage', '/inform_notic/notice_manage/index'),
            ], 1)]
            return await route.fulfill(json={'code': 2000, 'data': data})
        if path == 'notice/notices/multiple_delete/' and req.method == 'DELETE':
            ids = req.post_data_json['keys']
            self.mutations.append(('delete', ids))
            self.notice_ids = [i for i in self.notice_ids if i not in ids]
            return await route.fulfill(json={'code': 2000, 'data': None})
        if path == 'notice/notices/batch_publish/':
            ids = req.post_data_json['ids']
            self.mutations.append(('publish', ids))
            await asyncio.sleep(0.5)
            return await route.fulfill(json={'code': 2000, 'data': {'published': ids[:1], 'failed': [{'id': i, 'reason': '缺少接收范围'} for i in ids[1:]]}})
        if path.startswith('page_guide/tours/') and req.method == 'DELETE':
            pk = int(path.rstrip('/').split('/')[-1])
            self.guide_ids.remove(pk)
            return await route.fulfill(json={'code': 2000, 'data': None})
        if path not in ('notice/notices/', 'page_guide/tours/') or req.method != 'GET':
            return await super().handle(route)
        query = parse_qs(parsed.query)
        self.list_requests.append((path, query))
        page, limit = int(query.get('page', ['1'])[0]), int(query.get('limit', ['10'])[0])
        text = query.get('title', query.get('search', ['']))[0]
        status = query.get('status', ['draft'])[0]
        ids = list(self.notice_ids if path.startswith('notice') else self.guide_ids)
        total = self.volatile_totals.pop(0) if self.volatile_totals else len(ids)
        ids = ids[:total]
        if text == '无结果':
            ids, total = [], 0
        failure = self.failure
        await asyncio.sleep(0.8 if text == '旧请求' else 0.04)
        if failure == 'business':
            return await route.fulfill(json={'code': 4000, 'msg': '测试请求失败'})
        if failure == 'malformed':
            return await route.fulfill(json={'code': 2000, 'data': {'unexpected': 'object'}})
        data = []
        for i in ids[(page - 1) * limit:page * limit]:
            if path.startswith('notice'):
                data.append(dict(id=i, title=f'{text or "通知"}-{i}', status=status, notice_type='normal', category_name='研发通知'))
            else:
                data.append({**self.tour(), 'id': i, 'name': f'{text or "引导"}-{i}', 'code': f'guide-{i}'})
        await route.fulfill(json={'code': 2000, 'data': data, 'total': total, 'page': page, 'limit': limit})


async def open_page(browser, fixtures, path):
    context = await context_for(browser, fixtures)
    page = await context.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    await page.goto(BASE + '/#' + path, wait_until='networkidle')
    await expect(page.locator('.loading-next')).to_have_count(0)
    return context, page, errors


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        f = ListFixtures()
        context, page, errors = await open_page(browser, f, '/notice_manage')
        table = page.locator('.notice-manage-table')
        rows = table.locator('.el-table__body-wrapper tbody tr')
        nav = page.get_by_role('navigation', name='通知分页')
        query = page.get_by_placeholder('请输入标题关键词')
        await expect(rows).to_have_count(10)
        await rows.first.locator('.el-checkbox').click()
        await expect(page.get_by_text('已选 1 条（仅当前页）', exact=True)).to_be_visible()
        await query.fill('未提交')
        await expect(page.get_by_text('筛选条件已修改，点击查询后生效')).to_be_visible()
        await nav.locator('.btn-next').click()
        await expect(rows.first).to_contain_text('通知-11')
        assert 'title' not in f.list_requests[-1][1]
        await expect(page.get_by_text('已选 0 条（仅当前页）', exact=True)).to_be_visible()
        assert not await table.locator('.el-checkbox.is-checked').count()
        await page.get_by_role('button', name='刷新', exact=True).click()
        await expect(nav.locator('.number.is-active')).to_have_text('2')
        await page.wait_for_timeout(150)
        assert 'title' not in f.list_requests[-1][1]
        await page.get_by_role('button', name='查询', exact=True).click()
        await expect(rows.first).to_contain_text('未提交-1')
        await expect(nav.locator('.number.is-active')).to_have_text('1')
        await nav.locator('.btn-next').click()
        await expect(rows.first).to_contain_text('未提交-11')
        before = len(f.list_requests)
        await nav.locator('.el-select').click()
        await page.get_by_role('option', name='20 条/页', exact=True).click()
        await expect(rows).to_have_count(20)
        await page.wait_for_timeout(150)
        assert len(f.list_requests) - before == 1
        assert f.list_requests[-1][1]['page'] == ['1']
        await page.get_by_role('button', name='重置', exact=True).click()
        await expect(rows.first).to_contain_text('通知-1')
        await nav.locator('.btn-next').click()
        await expect(rows).to_have_count(1)
        await rows.first.locator('.el-checkbox').click()
        await page.get_by_role('button', name='批量删除', exact=True).click()
        await page.locator('.el-message-box:visible').get_by_role('button', name=re.compile('^(确定|OK)$')).click()
        await expect(rows).to_have_count(20)
        await expect(nav.locator('.number.is-active')).to_have_text('1')
        assert f.mutations[-1] == ('delete', [21])
        assert [q['page'] for _, q in f.list_requests[-2:]] == [['2'], ['1']]
        for i in (0, 1):
            await rows.nth(i).locator('.el-checkbox').click()
        await page.get_by_role('button', name='批量发布', exact=True).click()
        await page.locator('.el-message-box:visible').get_by_role('button', name=re.compile('^(确定|OK)$')).click()
        await expect(page.get_by_role('button', name='批量发布', exact=True)).to_be_disabled()
        await expect(rows.first.get_by_role('button', name='删除', exact=True)).to_be_disabled()
        await expect(page.get_by_role('alert').filter(has_text='缺少接收范围')).to_be_visible()
        await expect(page.get_by_text('已选 0 条（仅当前页）', exact=True)).to_be_visible()
        assert f.mutations[-1] == ('publish', [1, 2])
        await rows.first.locator('.el-checkbox').click()
        before = len(f.mutations)
        await page.get_by_role('button', name='批量删除', exact=True).click()
        await page.locator('.el-message-box:visible').get_by_role('button', name=re.compile('^(取消|Cancel)$')).click()
        assert len(f.mutations) == before
        await expect(page.get_by_text('已选 1 条（仅当前页）', exact=True)).to_be_visible()
        await page.get_by_role('button', name='清空选择', exact=True).click()
        for failure in ('business', 'malformed'):
            f.failure = failure
            await page.get_by_role('button', name='刷新', exact=True).click()
            await expect(page.get_by_text('通知列表加载失败', exact=True)).to_be_visible()
            await expect(nav).to_contain_text('总数暂不可用')
            f.failure = ''
            await page.get_by_role('button', name='重新加载通知', exact=True).click()
            await expect(rows).to_have_count(20)
        await query.fill('旧请求')
        await page.get_by_role('button', name='查询', exact=True).click()
        await query.fill('新请求')
        await page.get_by_role('button', name='查询', exact=True).click()
        await expect(rows.first).to_contain_text('新请求-1')
        await page.wait_for_timeout(900)
        await expect(rows.first).to_contain_text('新请求-1')
        await page.get_by_role('tab', name='已发布', exact=True).click()
        await expect(rows.first.get_by_role('button', name='阅读统计', exact=True)).to_be_visible()
        await page.wait_for_timeout(3300)  # 等待刻意触发的接口错误 toast 自然消失。
        for width in (1280, 600, 390):
            await page.set_viewport_size({'width': width, 'height': 900})
            await page.wait_for_load_state('networkidle')
            # 既有移动布局可能重建路由组件，确认截图中的表格已完成加载。
            await page.get_by_role('tab', name='已发布', exact=True).click()
            await expect(rows.first.get_by_role('button', name='阅读统计', exact=True)).to_be_visible()
            await page.screenshot(path=str(OUT / f'notice-{width}.png'), full_page=True, animations='disabled')
            assert await page.evaluate('document.documentElement.scrollWidth === document.documentElement.clientWidth')
            box = await nav.bounding_box()
            assert box and box['x'] >= 0 and box['x'] + box['width'] <= width + 1, box
            actions = rows.first.locator('.dms-page-table-actions')
            bounds = await actions.bounding_box()
            for button in await actions.get_by_role('button').all():
                box = await button.bounding_box()
                assert box and bounds and box['x'] >= bounds['x'] - 1 and box['x'] + box['width'] <= bounds['x'] + bounds['width'] + 1
        await nav.scroll_into_view_if_needed()
        await page.screenshot(path=str(OUT / 'notice-pagination-390.png'), animations='disabled')
        assert not errors, errors
        await context.close()

        f = ListFixtures()
        context, page, errors = await open_page(browser, f, '/page_guide')
        rows = page.locator('.pg-table .el-table__body-wrapper tbody tr')
        nav = page.get_by_role('navigation', name='引导分页')
        await expect(rows).to_have_count(20)
        for _ in range(2):
            await nav.locator('.btn-next').click()
            await page.wait_for_timeout(150)
        await expect(rows).to_have_count(1)
        await rows.first.get_by_role('button', name='删除', exact=True).click()
        await page.locator('.el-message-box:visible').get_by_role('button', name=re.compile('^(确定|OK)$')).click()
        await expect(rows).to_have_count(20)
        await expect(nav.locator('.number.is-active')).to_have_text('2')
        assert [q['page'] for _, q in f.list_requests[-2:]] == [['3'], ['2']]
        await nav.locator('.el-select').click()
        await page.get_by_role('option', name='10 条/页', exact=True).click()
        await expect(rows).to_have_count(10)
        for _ in range(2):
            await nav.locator('.btn-next').click()
            await page.wait_for_timeout(150)
        f.volatile_totals = [20, 0]
        before = len(f.list_requests)
        await page.get_by_role('button', name='刷新', exact=True).click()
        await expect(page.get_by_text('引导列表加载失败', exact=True)).to_be_visible()
        await page.wait_for_timeout(200)
        assert len(f.list_requests) - before == 2
        await page.get_by_role('button', name='重新加载', exact=True).click()
        await expect(rows).to_have_count(10)
        await expect(nav.locator('.number.is-active')).to_have_text('2')
        assert not errors, errors
        await context.close()
        await browser.close()
        result = {'mode': 'local_mock', 'consumers': 2, 'widths': [1280, 600, 390], 'applied_filters': True, 'single_size_request': True, 'last_page_recovery': True, 'selection_cleared': True, 'batch_partial_and_cancel': True, 'malformed_response_rejected': True, 'stale_response_ignored': True, 'bounded_correction': 2, 'page_errors': []}
        (OUT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    asyncio.run(main())
