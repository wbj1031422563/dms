"""引导配置、点选、跨页预览与用户播放的本地浏览器回归。"""
import asyncio
import copy
import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.async_api import async_playwright, expect

from qa_page_foundation import BASE, Fixtures, context_for

OUT = Path(__file__).resolve().parents[1] / 'qa-artifacts' / 'page-guide'


def step(target, route='', title='提示', follow_target=False):
    return dict(target=target, route=route, title=title, description='按提示完成操作', anchor_text='', anchor_src='', follow_target=follow_target)


class GuideFixtures(Fixtures):
    def __init__(self):
        super().__init__()
        self.mode = 'none'
        self.done = False
        self.records = []
        self.created = []
        self.writable = True
        self.conflict = False
        self.saved_steps = []
        self.revision = 'a' * 64
        self.start_path = '/page_guide'
        self.steps = [step('[data-guide="page-guide-create"]', '/page_guide', '创建入口'), step('.portal-admin .dms-page-header__title', '/portal_admin', '门户配置'), step('.portal-admin__overview', '', '配置概览')]

    def tour(self):
        return dict(id=1, name='跨页面测试', code='guide-test', route=self.start_path, sort=1, is_enabled=self.mode != 'none', steps=copy.deepcopy(self.steps), steps_count=len(self.steps), revision=self.revision, configuration_errors=[])

    async def handle(self, route):
        req = route.request
        if req.resource_type not in ('fetch', 'xhr'):
            return await route.continue_()
        parsed = urlsplit(req.url)
        path = parsed.path.split('/api/', 1)[-1]
        if path == 'portal/home/' and parse_qs(parsed.query).get('preview') == ['draft']:
            return await route.fulfill(json={'code': 2000, 'data': {'page': {'name': '研发门户草稿', 'code': 'home', 'preview': True}, 'widgets': []}})
        if path == 'system/menu/web_router/':
            data = [dict(id=i, parent=None, title=title, web_path=url, component_name=name, component=component, visible=True, cache=False, is_affix=False, is_iframe=False, link_url='', icon='Platform') for i, (title, url, name, component) in enumerate([
                ('页面引导', '/page_guide', 'pageGuideAdmin', '/pageGuide/index'),
                ('门户管理', '/portal_admin', 'portalAdmin', '/portalAdmin/index'),
            ], 1)]
            return await route.fulfill(json={'code': 2000, 'data': data})
        if not path.startswith('page_guide/tours/'):
            return await super().handle(route)
        data = None
        total = None
        if path.endswith('capabilities/'):
            data = {key: self.writable for key in ['create', 'edit', 'steps', 'reset', 'delete', 'preview']}
        elif path.endswith('active/'):
            current_path = parse_qs(parsed.query).get('path', [''])[0]
            data = self.tour() if self.mode != 'none' and not self.done and current_path == self.start_path else None
        elif path.endswith('complete/'):
            self.records.append(req.post_data_json)
            self.done = True
            data = req.post_data_json
        elif path.endswith('preview/') or path == 'page_guide/tours/1/':
            data = self.tour()
        elif path.endswith('save_steps/'):
            if self.conflict:
                return await route.fulfill(status=409, json={'code': 409, 'msg': '配置版本已变化'})
            self.steps = req.post_data_json['steps']
            self.saved_steps.append(copy.deepcopy(self.steps))
            self.revision = 'b' * 64
            data = self.tour()
        elif path == 'page_guide/tours/' and req.method == 'POST':
            self.created.append(req.post_data_json)
            data = {**self.tour(), **req.post_data_json, 'id': 2, 'steps': [], 'steps_count': 0}
        elif path == 'page_guide/tours/':
            q = parse_qs(parsed.query)
            data = [] if q.get('search') == ['无结果'] else [self.tour()]
            total = len(data)
        await route.fulfill(json={'code': 2000, 'data': data, **({'total': total} if total is not None else {})})


async def open_page(browser, fixtures, url='/page_guide'):
    context = await context_for(browser, fixtures)
    # 内网 HTTP 可能没有 randomUUID，点选/预览仍须可用。
    await context.add_init_script("Object.defineProperty(window.crypto, 'randomUUID', {value: undefined})")
    page = await context.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    await page.goto(BASE + '/#' + url, wait_until='networkidle')
    await expect(page.locator('.loading-next')).to_have_count(0)
    return context, page, errors


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        f = GuideFixtures()
        context, page, errors = await open_page(browser, f)
        await expect(page.get_by_role('heading', name='页面引导管理', exact=True)).to_be_visible()
        # 路由控制字符校验改写后，全部 C0 字符仍须被拒绝。
        assert await page.evaluate("""async () => {
            const {guideRouteError} = await import('/src/utils/pageGuide.ts');
            return Array.from({length:32}, (_, code) => guideRouteError('/home' + String.fromCharCode(code))).every(Boolean)
                && !guideRouteError('/home') && !!guideRouteError('//outside') && !!guideRouteError('/home?token=1');
        }""")
        if '--inspect' in sys.argv:
            print(await page.get_by_role('button').all_text_contents())
            await page.screenshot(path=str(OUT / 'inspect.png'), full_page=True)
            await browser.close()
            return
        for width in [1280, 600, 390]:
            await page.set_viewport_size({'width': width, 'height': 900})
            await page.screenshot(path=str(OUT / f'admin-{width}.png'), full_page=True, animations='disabled')
            assert await page.evaluate('document.documentElement.scrollWidth === document.documentElement.clientWidth')
        await page.set_viewport_size({'width': 1280, 'height': 900})

        # 新消费者使用低代码表单，界面默认值在保存时真正写入。
        await page.get_by_role('button', name='新建引导', exact=True).click()
        await page.locator('[data-schema-field="name"] input').fill('新手引导')
        await page.locator('[data-schema-field="code"] input').fill('new-guide')
        await page.get_by_role('button', name='保存草稿', exact=True).click()
        await expect(page.locator('.dms-page-dialog:visible')).to_have_count(0)
        assert f.created[-1]['route'] == '*' and f.created[-1]['sort'] == 1

        await page.get_by_role('button', name='步骤', exact=True).click()
        target = page.get_by_placeholder('如 [data-guide=page-guide-create]').first
        await target.fill('[')
        await expect(page.get_by_role('button', name='保存步骤', exact=True)).to_be_disabled()
        await expect(page.get_by_text('第 1 步：CSS 选择器语法不正确')).to_be_visible()
        await target.fill('[data-guide="page-guide-create"]')
        await page.get_by_placeholder('步骤标题').first.fill('编辑后保留的文案')
        f.conflict = True
        await page.get_by_role('button', name='保存步骤', exact=True).click()
        await expect(page.get_by_placeholder('步骤标题').first).to_have_value('编辑后保留的文案')
        assert not f.saved_steps
        f.conflict = False
        await page.get_by_role('button', name='保存步骤', exact=True).click()
        await expect(page.get_by_role('button', name='步骤已保存', exact=True)).to_be_disabled()
        assert f.saved_steps[-1][0]['title'] == '编辑后保留的文案'

        # 点选使用会话和来源窗口校验，合并结果不覆盖原文案。
        await page.get_by_role('button', name='进入点选模式', exact=True).click()
        picker = page.frame_locator('iframe[title="引导区域点选页面"]')
        await expect(picker.get_by_role('region', name='引导区域点选')).to_be_visible()
        src = await page.locator('iframe[title="引导区域点选页面"]').get_attribute('src')
        session = parse_qs(urlsplit(src).fragment.split('?', 1)[1])['guideSession'][0]
        await page.evaluate("session=>window.dispatchEvent(new MessageEvent('message',{origin:location.origin,source:window,data:{type:'page-guide-picked',session,steps:[]}}))", session)
        await expect(page.locator('iframe[title="引导区域点选页面"]')).to_be_visible()
        await picker.locator('[data-guide="page-guide-list"]').click(position={'x': 8, 'y': 8})
        await picker.get_by_role('button', name='完成点选', exact=True).click()
        await expect(page.locator('iframe[title="引导区域点选页面"]')).to_have_count(0)
        await expect(page.locator('.pg-step-item')).to_have_count(4)
        await expect(page.get_by_placeholder('步骤标题').first).to_have_value('编辑后保留的文案')
        await page.get_by_role('button', name='保存步骤', exact=True).click()
        await expect(page.get_by_role('button', name='步骤已保存', exact=True)).to_be_disabled()

        # A → B → A 的预览始终不写完成记录，并支持返回上一页面。
        await page.get_by_role('button', name='预览已保存步骤', exact=True).click()
        preview = page.frame_locator('iframe[title="引导预览页面"]')
        try:
            await expect(preview.locator('.el-tour__content')).to_be_visible(timeout=8000)
        except Exception:
            print('preview-debug', json.dumps({'steps': f.steps, 'frames': [frame.url for frame in page.frames], 'problems': await preview.locator('.guide-runtime-panel').all_text_contents(), 'errors': errors}, ensure_ascii=False))
            await page.screenshot(path=str(OUT / 'preview-failure.png'), full_page=True)
            raise
        await preview.get_by_role('button', name='下一页面', exact=True).click()
        await expect(preview.get_by_role('button', name='上一页面', exact=True)).to_be_visible()
        await preview.get_by_role('button', name='上一页面', exact=True).click()
        await expect(preview.get_by_role('button', name='下一页面', exact=True)).to_be_visible()
        finished = False
        for _ in range(8):
            await expect(preview.locator('.el-tour__content:visible')).to_be_visible()
            final = preview.get_by_role('button', name='完成引导', exact=True)
            if await final.count():
                await final.click()
                finished = True
                break
            next_page = preview.get_by_role('button', name='下一页面', exact=True)
            await (next_page if await next_page.count() else preview.get_by_role('button', name='下一步', exact=True)).click()
            await page.wait_for_timeout(200)
        await expect(preview.locator('.el-tour__content:visible')).to_have_count(0)
        assert finished, '跨页预览必须实际播放到最后一步'
        assert not f.records
        assert not errors, errors
        await context.close()

        # 通过编辑器保存交互步骤，再点击真实的业务按钮。预览会话与业务查询参数同时保留。
        f = GuideFixtures()
        f.steps = [
            step('[data-guide="portal-preview-draft"]', '/portal_admin', '进入草稿'),
            step('.portal-engine__preview-tip', '/portal-home', '草稿页面'),
        ]
        context, page, errors = await open_page(browser, f)
        await page.get_by_role('button', name='步骤', exact=True).click()
        follow = page.get_by_text('点击高亮目标后继续', exact=True)
        await follow.last.click()
        await expect(page.get_by_role('button', name='保存步骤', exact=True)).to_be_disabled()
        await follow.last.click()
        await follow.first.click()
        await page.get_by_role('button', name='保存步骤', exact=True).click()
        await expect(page.get_by_role('button', name='步骤已保存', exact=True)).to_be_disabled()
        assert f.saved_steps[-1][0]['follow_target'] is True
        await page.get_by_role('button', name='预览已保存步骤', exact=True).click()
        preview = page.frame_locator('iframe[title="引导预览页面"]')
        await expect(preview.get_by_role('button', name='等待点击目标', exact=True)).to_be_disabled()
        await preview.locator('[data-guide="portal-preview-draft"]').click()
        await expect(preview.get_by_role('heading', name='草稿页面 · 页面 2 / 2')).to_be_visible()
        fragment = urlsplit(next(frame.url for frame in page.frames if '/portal-home?' in frame.url)).fragment
        query = parse_qs(fragment.split('?', 1)[1])
        assert query.get('preview') == ['draft'] and query.get('guidePreview') == ['1'] and query.get('guideSession')
        await preview.get_by_role('button', name='完成引导', exact=True).click()
        await expect(preview.locator('.el-tour__content:visible')).to_have_count(0)
        assert not f.records and not errors, (f.records, errors)
        await context.close()

        # 实际跳错页面会停住，返回后可重新点击，也可明确跳过并留下 skipped。
        f = GuideFixtures()
        f.mode = 'normal'
        f.start_path = '/portal_admin'
        f.steps = [
            step('.portal-admin .dms-page-header__title', '/portal_admin', '先了解门户管理'),
            step('[data-guide="portal-preview-draft"]', '/portal_admin', '进入草稿', follow_target=True),
            step('[data-guide="page-guide-create"]', '/page_guide', '配置的目的页'),
        ]
        context, page, errors = await open_page(browser, f, '/portal_admin')
        await page.get_by_role('button', name='下一步', exact=True).click()
        await expect(page.get_by_role('button', name='等待点击目标', exact=True)).to_be_disabled()
        target = page.locator('[data-guide="portal-preview-draft"]')
        await target.evaluate("button => button.addEventListener('click', event => event.stopImmediatePropagation(), {capture: true, once: true})")
        await target.click()
        await expect(page.locator('.guide-runtime-panel')).to_contain_text('点击后未打开配置的页面 /page_guide', timeout=8000)
        assert not f.records
        await page.get_by_role('button', name='返回并重试', exact=True).click()
        await expect(page.get_by_role('button', name='等待点击目标', exact=True)).to_be_disabled()
        await target.click()
        await expect(page.locator('.guide-runtime-panel')).to_contain_text('点击后进入了 /portal-home')
        assert not f.records
        await page.get_by_role('button', name='返回并重试', exact=True).click()
        await expect(page.get_by_role('button', name='等待点击目标', exact=True)).to_be_disabled()
        await page.get_by_role('button', name='跳过操作', exact=True).click()
        await expect(page.get_by_role('heading', name='配置的目的页 · 页面 2 / 2')).to_be_visible()
        async with page.expect_response(lambda response: '/tours/complete/' in response.url):
            await page.get_by_role('button', name='完成引导', exact=True).click()
        assert len(f.records) == 1 and f.records[0]['outcome'] == 'skipped'
        assert not errors, errors
        await context.close()

        # 普通播放关闭应结束整条流程，不能自动跳到下一页。
        f = GuideFixtures(); f.mode = 'normal'
        context, page, errors = await open_page(browser, f)
        await expect(page.locator('.el-tour__content')).to_be_visible()
        await page.set_viewport_size({'width': 390, 'height': 900})
        await page.screenshot(path=str(OUT / 'player-390.png'), full_page=True, animations='disabled')
        box = await page.locator('.el-tour__content').bounding_box()
        assert box and box['x'] >= 0 and box['x'] + box['width'] <= 391, box
        await page.locator('.el-tour__closebtn').click()
        await expect(page.locator('.el-tour__content:visible')).to_have_count(0)
        await page.wait_for_timeout(200)
        assert page.url.endswith('/page_guide')
        assert len(f.records) == 1 and f.records[0]['outcome'] == 'dismissed'
        assert not errors, errors
        await context.close()

        # 真正走完跨页流程，才记录完整完成。
        f = GuideFixtures(); f.mode = 'normal'
        context, page, errors = await open_page(browser, f)
        await page.get_by_role('button', name='下一页面', exact=True).click()
        await page.get_by_role('button', name='下一步', exact=True).click()
        await page.get_by_role('button', name='完成引导', exact=True).click()
        await page.wait_for_timeout(200)
        assert len(f.records) == 1 and f.records[0]['outcome'] == 'completed'
        assert not errors, errors
        await context.close()

        # 失效选择器不抛全局错误、不自动完成；明确跳过记录为 skipped。
        f = GuideFixtures(); f.mode = 'normal'; f.steps = [step('[', '/page_guide', '失效目标')]
        context, page, errors = await open_page(browser, f)
        await expect(page.locator('.guide-runtime-panel')).to_be_visible(timeout=8000)
        assert not f.records
        await page.get_by_role('button', name='跳过失效步骤', exact=True).click()
        await page.wait_for_timeout(150)
        assert len(f.records) == 1 and f.records[0]['outcome'] == 'skipped'
        assert not errors, errors
        await context.close()

        # 延迟出现的目标可以明确重试恢复；失败期间不写记录。
        f = GuideFixtures(); f.mode = 'normal'; f.steps = [step('#late-guide', '/page_guide', '延迟区域')]
        context, page, errors = await open_page(browser, f)
        await expect(page.locator('.guide-runtime-panel')).to_be_visible(timeout=8000)
        assert not f.records
        await page.evaluate("""() => {
            const target = document.createElement('button');
            target.id = 'late-guide'; target.textContent = '稍后加载的区域';
            target.style.cssText = 'position:fixed;top:100px;left:100px;width:150px;height:40px';
            document.body.append(target);
        }""")
        await page.get_by_role('button', name='重新定位', exact=True).click()
        await expect(page.locator('.el-tour__content')).to_be_visible()
        await page.get_by_role('button', name='完成引导', exact=True).click()
        await page.wait_for_timeout(150)
        assert len(f.records) == 1 and f.records[0]['outcome'] == 'completed'
        assert not errors, errors
        await context.close()

        # 下一路由未登记时留在原页，可正常结束，不写 completed。
        f = GuideFixtures(); f.mode = 'normal'; f.steps[1]['route'] = '/not-registered-system'
        context, page, errors = await open_page(browser, f)
        await page.get_by_role('button', name='下一页面', exact=True).click()
        await expect(page.locator('.guide-runtime-panel')).to_contain_text('未登记或当前账号无权访问')
        assert page.url.endswith('/page_guide') and not f.records
        await page.get_by_role('button', name='结束引导', exact=True).click()
        await page.wait_for_timeout(150)
        assert f.records[-1]['outcome'] == 'dismissed'
        assert not errors, errors
        await context.close()
        f = GuideFixtures(); f.writable = False
        context, page, errors = await open_page(browser, f)
        await expect(page.get_by_role('button', name='新建引导', exact=True)).to_have_count(0)
        await expect(page.get_by_role('button', name='重新推送', exact=True)).to_be_disabled()
        await expect(page.get_by_role('button', name='删除', exact=True)).to_be_disabled()
        assert not errors, errors
        await context.close()
        await browser.close()
        result = {'mode': 'local_mock', 'widths': [1280, 600, 390], 'preview_cross_page_records': 0, 'normal_outcomes': ['dismissed', 'completed', 'skipped'], 'unregistered_route_stops': True, 'picker_source_checked': True, 'target_click_keeps_query': True, 'wrong_destination_recovery': True}
        (OUT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    asyncio.run(main())
