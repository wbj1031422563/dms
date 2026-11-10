"""公共页面组件的浏览器回归：只访问本地页面，业务请求全部使用测试数据。"""
import asyncio
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.async_api import async_playwright, expect

BASE = os.environ.get('DMS_QA_BASE_URL', 'http://127.0.0.1:8080')
OUT = Path(__file__).resolve().parents[1] / 'qa-artifacts' / 'page-foundation'
PERMISSIONS = [f'noticeManage:{name}' for name in ['Create', 'Update', 'Delete', 'Publish', 'Revoke', 'RePush', 'Archive', 'ReadStats', 'BatchDelete', 'BatchPublish']]


class Fixtures:
    def __init__(self):
        self.failed = set()
        self.requests = []
        self.permissions = PERMISSIONS
        self.delay = 0

    async def handle(self, route):
        request = route.request
        if request.resource_type not in ('fetch', 'xhr'):
            return await route.continue_()
        parsed = urlsplit(request.url)
        path = parsed.path.split('/api/', 1)[-1]
        query = parse_qs(parsed.query)
        self.requests.append((path, query))
        if path in self.failed:
            return await route.fulfill(status=200, json={'code': 4000, 'msg': '测试请求失败', 'data': None})
        total = None
        if path == 'system/menu/web_router/':
            data = [dict(id=i, parent=None, title=title, web_path=url, component_name=name, component=component, visible=True, cache=False, is_affix=False, is_iframe=False, link_url='', icon='Platform') for i, (title, url, name, component) in enumerate([
                ('门户管理中心', '/portal_admin', 'portalAdmin', '/portalAdmin/index'),
                ('产品图库', '/gallery', 'gallery', '/gallery/index'),
                ('通知管理', '/notice_manage', 'noticeManage', '/inform_notic/notice_manage/index'),
            ], 1)]
        elif path == 'system/user/user_info/':
            data = dict(id=1, name='页面测试用户', roles=['admin'], avatar='', dept_info={'dept_id': 1, 'dept_name': '测试部门'}, role_info=[{'id': 1, 'name': '管理员'}], pwd_change_count=0, is_superuser=True)
        elif path == 'system/menu_button/menu_button_all_permission/':
            data = self.permissions
        elif path == 'portal/pages/ensure-draft/':
            await asyncio.sleep(self.delay)
            data = {'draft': dict(id=1, name='研发门户首页', code='home', layout_mode='slot', layout_config={'slots': [{'flag': 'center', 'size': '100%'}]}, version='draft-v3', status=1), 'draft_version': 'draft-v3', 'published_version': 'v2'}
        elif path == 'portal/home/':
            data = {'page': {'version': 'v2'}}
        elif path == 'portal/widget-types/':
            schema = {f'field{i}': {'type': 'int', 'label': f'配置字段 {i}', 'default': i, 'min': 0, 'max': 50} for i in range(12)}
            data = [dict(id=1, name='通知列表', code='article-list', category='info', description='测试长文本' * 30, status=1, allow_user_add=True, is_builtin=True, config_schema=schema)]
        elif path == 'portal/widget-instances/':
            data = [dict(id=1, page=1, title='通知列表', widget_type=1, widget_type_name='通知列表', slot='center', sort=1, scope_type=3, status=1, config={})]
        elif path == 'gallery/albums/':
            await asyncio.sleep(self.delay)
            data = [dict(id=1, name='产品资料相册', description='测试相册说明' * 25, image_count=3, cover_url='')]
        elif path == 'gallery/images/':
            text = query.get('search', [''])[0]
            await asyncio.sleep(0.8 if text == '旧请求' else 0.05)
            data = [] if text == '无结果' else [dict(id=1, title=text or '产品图片', tags='测试', album_name='产品资料相册', media_type='image', thumbnail_url='', image_url='')]
            total = len(data)
        elif path == 'notice/notices/':
            text = query.get('title', [''])[0]
            status = query.get('status', ['draft'])[0]
            await asyncio.sleep(0.8 if text == '旧请求' else max(0.05, self.delay))
            data = [] if text == '无结果' else [dict(id=1, title=text or '通知标题与长文本' * 15, status=status, notice_type='urgent', category_name='研发通知', publish_at='2026-11-10 10:00:00', create_datetime='2026-11-10 09:00:00')]
            total = len(data)
        elif path.endswith('/read_stats/'):
            data = {'total': 10, 'read': 6, 'unread': 4}
        else:
            data = []
        body = {'code': 2000, 'msg': '操作成功', 'data': data}
        if total is not None:
            body['total'] = total
        await route.fulfill(status=200, json=body)


async def context_for(browser, fixtures):
    context = await browser.new_context(viewport={'width': 1280, 'height': 900})
    await context.add_cookies([{'name': 'token', 'value': 'qa-token', 'url': BASE}])
    await context.add_init_script("sessionStorage.setItem('userInfo', JSON.stringify({id:1,name:'页面测试用户',roles:['admin'],is_superuser:true}));sessionStorage.setItem('BtnPermission', " + json.dumps(json.dumps({'data': fixtures.permissions})) + ');')
    await context.route('**/api/**', fixtures.handle)
    # 本地 mock 验证不依赖外部统计脚本，避免离线/慢网阻塞 networkidle。
    await context.route('https://hm.baidu.com/**', lambda route: route.fulfill(status=200, body=''))
    return context


async def assert_fits(page, label):
    await expect(page.locator('.loading-next')).to_have_count(0)
    await page.screenshot(path=str(OUT / f'{label}.png'), full_page=True, animations='disabled')
    widths = await page.evaluate('({content:document.documentElement.scrollWidth, viewport:document.documentElement.clientWidth})')
    assert widths['content'] == widths['viewport'], (label, widths)


async def assert_layer_fits(page, selector):
    # 等待 Element Plus 打开动画结束，再核对最终边界。
    await page.wait_for_function('el => { const b=el.getBoundingClientRect(); return b.width>0 && b.x>=0 && b.y>=0 && b.right<=innerWidth+1 && b.bottom<=innerHeight+1; }', arg=await page.locator(selector).element_handle())
    box = await page.locator(selector).bounding_box()
    viewport = page.viewport_size
    assert box and box['x'] >= 0 and box['y'] >= 0 and box['x'] + box['width'] <= viewport['width'] + 1 and box['y'] + box['height'] <= viewport['height'] + 1, box


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        fixtures = Fixtures()
        context = await context_for(browser, fixtures)
        page = await context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append({'url': page.url, 'message': str(error), 'stack': error.stack}))
        for route, title in [('portal_admin', '门户管理中心'), ('gallery', '产品图库'), ('notice_manage', '通知管理')]:
            await page.goto(f'{BASE}/#/{route}', wait_until='networkidle')
            await expect(page.get_by_role('heading', name=title, exact=True)).to_be_visible()
            for width in [1280, 600, 390]:
                await page.set_viewport_size({'width': width, 'height': 900})
                await assert_fits(page, f'{route}-{width}')
                if route == 'notice_manage' and width < 768:
                    assert not await page.locator('.notice-manage-table .el-table__body-wrapper td.is-fixed-column--right').count()

        # 所有失败状态提供可见重试，恢复后回到真实内容。
        await page.set_viewport_size({'width': 1280, 'height': 900})
        fixtures.delay = 0.8
        for route in ['portal_admin', 'gallery']:
            await page.goto(f'{BASE}/#/{route}', wait_until='domcontentloaded')
            await expect(page.locator('.dms-page-state[data-state="loading"]')).to_be_visible()
            await expect(page.locator('.dms-page-state[data-state="loading"]')).to_have_count(0)
        fixtures.delay = 0
        for route, path, retry, heading in [
            ('portal_admin', 'portal/pages/ensure-draft/', '重新加载', '门户配置加载失败'),
            ('gallery', 'gallery/albums/', '重新加载相册', '相册加载失败'),
            ('notice_manage', 'notice/notices/', '重新加载通知', '通知列表加载失败'),
        ]:
            fixtures.failed.add(path)
            await page.goto(f'{BASE}/#/{route}', wait_until='networkidle')
            await expect(page.get_by_text(heading, exact=True)).to_be_visible()
            fixtures.failed.remove(path)
            await page.get_by_role('button', name=retry, exact=True).click()
            await expect(page.get_by_text(heading, exact=True)).to_have_count(0)
            await expect(page.locator('.dms-page-state[data-state="loading"]')).to_have_count(0)

        # 通知查询、空结果恢复、请求竞态和未授权操作。
        query = page.get_by_placeholder('请输入标题关键词')
        await query.fill('无结果')
        await page.get_by_role('button', name='查询', exact=True).click()
        await expect(page.get_by_text('没有匹配的通知', exact=True)).to_be_visible()
        await page.get_by_role('button', name='清空筛选', exact=True).click()
        await expect(query).to_have_value('')
        await expect(page.locator('.notice-manage-table .el-table__body-wrapper tbody tr')).to_have_count(1)
        await query.fill('旧请求')
        await page.get_by_role('button', name='查询', exact=True).click()
        await page.wait_for_timeout(100)
        await query.fill('新请求')
        await page.get_by_role('button', name='查询', exact=True).click()
        await expect(page.locator('.notice-manage-table')).to_contain_text('新请求')
        await page.wait_for_timeout(900)
        await expect(page.locator('.notice-manage-table')).not_to_contain_text('旧请求')
        for width in [600, 390]:
            await page.set_viewport_size({'width': width, 'height': 900})
            create = page.get_by_role('button', name='新建通知', exact=True)
            await create.focus()
            await page.keyboard.press('Enter')
            await expect(page.locator('.dms-page-drawer:visible')).to_be_visible()
            await assert_layer_fits(page, '.dms-page-drawer:visible')
            body = page.locator('.dms-page-drawer:visible .el-drawer__body')
            assert await body.evaluate('el => el.scrollHeight > el.clientHeight')
            await body.evaluate('el => el.scrollTop = el.scrollHeight')
            await expect(page.get_by_role('button', name='保存', exact=True)).to_be_in_viewport()
            await page.screenshot(path=str(OUT / f'notice-drawer-{width}.png'), full_page=True, animations='disabled')
            await page.keyboard.press('Escape')
            await expect(page.locator('.dms-page-drawer:visible')).to_have_count(0)

        # 图库筛选空态、图片请求失败及旧请求晚到。
        await page.goto(f'{BASE}/#/gallery', wait_until='networkidle')
        album_search = page.get_by_placeholder('搜索相册名称、描述...')
        await album_search.fill('无结果')
        await expect(page.get_by_text('没有匹配的相册', exact=True)).to_be_visible()
        await page.get_by_role('button', name='清空相册筛选').click()
        await expect(page.locator('.album-card')).to_have_count(1)
        await page.get_by_text('显示全部图片', exact=True).click()
        await expect(page.locator('.gallery-card')).to_have_count(1)
        fixtures.failed.add('gallery/images/')
        await page.get_by_role('button', name='刷新当前视图').click()
        await expect(page.get_by_text('图片加载失败', exact=True)).to_be_visible()
        fixtures.failed.remove('gallery/images/')
        await page.get_by_role('button', name='重新加载图片').click()
        await expect(page.locator('.gallery-card')).to_have_count(1)
        image_search = page.get_by_placeholder('搜索标题、描述、标签...')
        await image_search.fill('旧请求')
        await image_search.press('Enter')
        await page.wait_for_timeout(100)
        await image_search.fill('新请求')
        await image_search.press('Enter')
        await expect(page.locator('.gallery-card')).to_contain_text('新请求')
        await page.wait_for_timeout(900)
        await expect(page.locator('.gallery-card')).not_to_contain_text('旧请求')

        # 实际 Schema 弹窗走公共壳，验证窄屏、关闭和重新打开。
        await page.goto(f'{BASE}/#/portal_admin', wait_until='networkidle')
        await page.get_by_role('tab', name='组件库', exact=True).click()
        for width in [600, 390]:
            await page.set_viewport_size({'width': width, 'height': 900})
            await page.get_by_role('button', name='设计 Schema').click()
            await assert_layer_fits(page, '.dms-page-dialog:visible')
            body = page.locator('.dms-page-dialog:visible .el-dialog__body')
            assert await body.evaluate('el => el.scrollHeight > el.clientHeight')
            await body.evaluate('el => el.scrollTop = el.scrollHeight')
            await expect(page.get_by_role('button', name='保存 Schema', exact=True)).to_be_in_viewport()
            await page.screenshot(path=str(OUT / f'portal-schema-{width}.png'), full_page=True, animations='disabled')
            await page.keyboard.press('Escape')
            await expect(page.locator('.dms-page-dialog:visible')).to_have_count(0)
        assert not errors, errors
        await context.close()
        fixtures = Fixtures()
        fixtures.permissions = []
        context = await context_for(browser, fixtures)
        page = await context.new_page()
        await page.goto(f'{BASE}/#/notice_manage', wait_until='networkidle')
        await expect(page.get_by_role('button', name='新建通知', exact=True)).to_have_count(0)
        await expect(page.get_by_role('button', name='删除', exact=True)).to_have_count(0)
        await context.close()
        await browser.close()
        result = {'mode': 'local_mock', 'pages': 3, 'widths': [1280, 600, 390], 'loading_checks': 2, 'error_retry': 4, 'stale_response_checks': 2, 'permission_checks': 2, 'page_errors': errors, 'screenshots': str(OUT)}
        (OUT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    asyncio.run(main())
