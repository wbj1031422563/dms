"""门户多卡片分页、刷新隔离与通知切换；接口全部 mock，不依赖 IAM。"""
import asyncio
import json
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.async_api import async_playwright, expect

from qa_page_foundation import BASE, Fixtures, context_for

OUT = Path(__file__).resolve().parents[1] / 'qa-artifacts' / 'portal-articles'
PATHS = {'notice': 'notice/inbox/', 'news': 'bulletin/public/home/', 'tips': 'daily_tips/home/'}


class ArticleFixtures(Fixtures):
    def __init__(self):
        super().__init__()
        self.feed_calls = Counter()
        self.failed_feeds = set()
        self.delayed = {}
        self.legacy = False
        self.repeated = False
        self.news_total = 23
        self.denied = False

    async def handle(self, route):
        if route.request.resource_type not in ('fetch', 'xhr'):
            return await route.continue_()
        parsed = urlsplit(route.request.url)
        path = parsed.path.split('/api/', 1)[-1]
        query = parse_qs(parsed.query)
        if path == 'portal/home/':
            self.feed_calls['home'] += 1
            widgets = []
            for i, title, source, slot, count, height, compact in [
                (11, '通知公告', 'inform_notic', 'left', 8, 240, True),
                (12, '资讯快报', 'inform_bulletin', 'center', 8, 120, True),
                (13, '日常贴士', 'daily_tips', 'right', 5, 240, False),
                (14, '另一份资讯', 'inform_bulletin', 'center', 3, 200, True),
            ]:
                widgets.append(dict(id=i, title=title, type='article-list', layout={'slot': slot, 'sort': i}, config={'dataSource': source, 'count': count, 'maxHeight': height, 'compact': compact}, chrome={'showHeader': True, 'toolbar': {'refresh': True, 'more': True}}))
            return await route.fulfill(json={'code': 2000, 'data': {'page': {'name': '测试门户', 'code': 'home', 'version': 'v2', 'layoutConfig': {'slots': [{'flag': 'left', 'size': '30%'}, {'flag': 'center', 'size': '40%'}, {'flag': 'right', 'size': '30%'}]}}, 'widgets': widgets}})
        if path not in PATHS.values():
            return await super().handle(route)
        source = next(key for key, value in PATHS.items() if value == path)
        page = int(query.get('page', ['1'])[0])
        limit = int(query.get('limit', ['8'])[0])
        category = 'all'
        if source == 'notice':
            category = 'read' if query.get('read_status') == ['read'] else 'urgent' if query.get('notice_type') == ['urgent'] else 'normal'
        self.feed_calls[(source, limit)] += 1
        await asyncio.sleep(self.delayed.get((source, page, category), 0.02))
        if self.denied and source == 'tips':
            return await route.fulfill(status=403, json={'code': 403, 'msg': '测试权限不足'})
        if (source, page) in self.failed_feeds:
            return await route.fulfill(json={'code': 4000, 'msg': '测试请求失败'})
        total = self.news_total if source == 'news' else 11 if source == 'tips' else {'urgent': 10, 'normal': 5, 'read': 2}[category]
        offset = 0 if self.repeated and source == 'news' else (page - 1) * limit
        rows = [dict(id=i, notice=i if source == 'notice' else None, title=f'{source}-{category}-{i}', notice_title=f'通知-{category}-{i}', notice_type='urgent' if category == 'urgent' else 'normal', read_status='read' if category == 'read' else 'unread', publish_at='2026-11-10 10:00:00') for i in range(offset + 1, min(total, offset + limit) + 1)]
        body = {'code': 2000, 'data': rows}
        if not (self.legacy and source == 'news'):
            body.update(page=page, limit=limit, total=total, is_next=page * limit < total)
        await route.fulfill(json=body)


def card(page, title):
    return page.locator('.portal-card').filter(has=page.locator('.portal-card__title', has_text=title)).first


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        f = ArticleFixtures()
        context = await context_for(browser, f)
        page = await context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        await page.goto(f'{BASE}/#/portal-home', wait_until='networkidle')
        news = card(page, '资讯快报')
        tips = card(page, '日常贴士')
        notices = card(page, '通知公告')
        await expect(news.locator('.article-list__item')).to_have_count(8)
        await expect(tips.locator('.article-list__item')).to_have_count(5)
        wrap = news.locator('.el-scrollbar__wrap')
        assert await wrap.evaluate('el => el.clientHeight === 120 && el.scrollHeight > el.clientHeight')
        compact_height = await news.locator('.article-list__item').first.evaluate('el=>el.getBoundingClientRect().height')
        normal_height = await tips.locator('.article-list__item').first.evaluate('el=>el.getBoundingClientRect().height')
        assert normal_height > compact_height

        # 第二页失败时保留首批内容，重试同一页；末页不再请求。
        f.failed_feeds.add(('news', 2))
        await news.get_by_role('button', name='加载更多', exact=True).click()
        await expect(news.get_by_text('后续内容加载失败，已加载内容仍可查看。')).to_be_visible()
        await expect(news.locator('.article-list__item')).to_have_count(8)
        f.failed_feeds.clear()
        await news.get_by_role('button', name='重试', exact=True).click()
        await expect(news.locator('.article-list__item')).to_have_count(16)
        await news.get_by_role('button', name='加载更多', exact=True).click()
        await expect(news.locator('.article-list__item')).to_have_count(23)
        await expect(news.get_by_role('button', name='加载更多', exact=True)).to_have_count(0)
        assert len(set(await news.locator('.article-list__item').all_text_contents())) == 23

        # 刷新仅请求目标实例：同来源的另一份资讯和门户配置都保持不动。
        before = f.feed_calls.copy()
        await wrap.evaluate('el => el.scrollTop = el.scrollHeight')
        refresh = news.get_by_role('button', name='刷新资讯快报', exact=True)
        await refresh.focus()
        await page.keyboard.press('Enter')
        await expect(news.locator('.article-list__item')).to_have_count(8)
        assert f.feed_calls[('news', 8)] == before[('news', 8)] + 1
        for key in ['home', ('news', 3), ('tips', 5), ('notice', 8)]:
            assert f.feed_calls[key] == before[key], (key, before, f.feed_calls)
        assert await wrap.evaluate('el => el.scrollTop === 0')

        # 追加尚未结束时刷新，旧追加响应不得混入新首批。
        f.delayed[('news', 2, 'all')] = 0.8
        await news.get_by_role('button', name='加载更多', exact=True).click()
        await page.wait_for_timeout(100)
        await refresh.click()
        await expect(news.locator('.article-list__item')).to_have_count(8)
        await page.wait_for_timeout(900)
        await expect(news.locator('.article-list__item')).to_have_count(8)
        f.delayed.clear()

        # 三类通知的参数与竞态。
        await expect(notices.locator('.article-list__item')).to_have_count(8)
        f.delayed[('notice', 1, 'normal')] = 0.8
        await notices.get_by_role('tab', name='普通未读', exact=True).click()
        await page.wait_for_timeout(80)
        await notices.get_by_role('tab', name='已读', exact=True).click()
        await expect(notices.locator('.article-list__item')).to_have_count(2)
        await page.wait_for_timeout(900)
        await expect(notices.locator('.article-list__item').first).to_contain_text('notice-read-')
        f.delayed.clear()

        # 初次加载失败/无权限不伪装成空列表。
        f.failed_feeds.add(('tips', 1))
        await tips.get_by_role('button', name='刷新日常贴士').click()
        await expect(tips.get_by_text('内容加载失败，请重试。')).to_be_visible()
        f.failed_feeds.clear()
        await tips.get_by_role('button', name='重试', exact=True).click()
        await expect(tips.locator('.article-list__item')).to_have_count(5)
        f.denied = True
        await tips.get_by_role('button', name='刷新日常贴士').click()
        await expect(tips.get_by_text('无权查看该内容，请联系管理员确认权限。')).to_be_visible()
        await expect(tips.get_by_role('button', name='重试', exact=True)).to_have_count(0)
        f.denied = False
        await tips.get_by_role('button', name='刷新日常贴士').click()
        await expect(tips.locator('.article-list__item')).to_have_count(5)

        while await page.locator('.el-message__closeBtn').count():
            await page.locator('.el-message__closeBtn').first.click()
        for width in [1280, 600, 390]:
            await page.set_viewport_size({'width': width, 'height': 900})
            await page.screenshot(path=str(OUT / f'articles-{width}.png'), full_page=True, animations='disabled')
            assert await page.evaluate('document.documentElement.scrollWidth === document.documentElement.clientWidth')
            assert await page.locator('.portal-engine__card').evaluate_all('els=>els.every(el=>{const b=el.getBoundingClientRect();return b.left>=0 && b.right<=innerWidth+1;})')

        # 总量很大时最多保留 200 条/20 页，余量进入完整列表。
        f.news_total = 1000
        await refresh.click()
        for i in range(19):
            await news.get_by_role('button', name='加载更多', exact=True).click()
            await expect(news.locator('.article-list__item')).to_have_count((i + 2) * 8)
        await expect(news.get_by_role('button', name='加载更多', exact=True)).to_have_count(0)
        await expect(news.get_by_role('button', name='查看完整列表')).to_be_visible()

        f.news_total = 23
        f.repeated = True
        await refresh.click()
        await expect(news.locator('.article-list__item')).to_have_count(8)
        await news.get_by_role('button', name='加载更多', exact=True).click()
        await expect(news.get_by_role('button', name='查看完整列表')).to_be_visible()
        await expect(news.locator('.article-list__item')).to_have_count(8)
        f.repeated = False
        f.legacy = True
        await refresh.click()
        await expect(news.get_by_role('button', name='查看完整列表')).to_be_visible()
        await expect(news.get_by_role('button', name='加载更多', exact=True)).to_have_count(0)
        assert not errors, errors
        result = {'mode': 'local_mock', 'cards': 4, 'widths': [1280, 600, 390], 'same_source_refresh_isolated': True, 'page_and_tab_races': True, 'errors': errors, 'limit_pages': 20, 'legacy_fallback': True}
        (OUT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(result, ensure_ascii=False))
        await context.close()
        await browser.close()


if __name__ == '__main__':
    asyncio.run(main())
