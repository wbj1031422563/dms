/**
 * 「更多」按钮行为表（按 WidgetType code 分发）。
 *
 * 旧首页各卡片的"更多"不是静态链接：BI/工具软件是动态菜单搜索（权限内找到菜单路由才跳），
 * 党委是固定公开页。引擎 PortalCard 的 toolbar.more 统一上抛，这里按类型复刻旧行为。
 * 优先级：实例 config.moreHref（后台可配）> 本表类型行为。
 */
import type { Router, RouteRecordName, RouteRecordNormalized } from 'vue-router';
import { ElMessage } from 'element-plus';
import { PARTY_COMMITTEE_PUBLIC_PATH } from '/@/views/party_committee/routes';
import { NOTICE_INBOX_PATH } from '/@/views/inform_notic/routes';
import { BULLETIN_PUBLIC_PATH } from '/@/views/inform_bulletin/routes';
import { DAILY_TIPS_CENTER_PATH } from '/@/views/daily_tips/routes';

/** 通用菜单搜索：按打分在已注册路由里找最佳目标（原样自旧首页 findMenuTarget） */
function findMenuTarget(router: Router, scoreFn: (hay: string) => number): { name?: RouteRecordName; path: string } | null {
	let best: { r: RouteRecordNormalized; score: number } | null = null;
	for (const r of router.getRoutes()) {
		const name = String(r.name ?? '');
		let fullPath = '';
		try {
			if (r.name != null && String(r.name) !== '') {
				fullPath = router.resolve({ name: r.name as RouteRecordName }).path;
			}
		} catch {
			fullPath = '';
		}
		if (!fullPath) {
			const p = r.path || '';
			fullPath = p.startsWith('/') ? p : p ? `/${p}` : '';
		}
		const title = String((r.meta as { title?: string })?.title ?? '');
		const hay = `${name}\n${fullPath}\n${title}`;
		const sc = scoreFn(hay);
		if (sc <= 0) continue;
		let score = sc;
		if (r.redirect != null) score -= 12;
		if (!best || score > best.score) best = { r, score };
	}
	if (!best) return null;
	const r = best.r;
	let path = '';
	try {
		if (r.name != null && String(r.name) !== '') {
			path = router.resolve({ name: r.name as RouteRecordName }).path;
		}
	} catch {
		path = '';
	}
	if (!path) {
		const p = r.path || '';
		path = p.startsWith('/') ? p : p ? `/${p}` : '';
	}
	return { name: r.name, path };
}

function pushTarget(router: Router, t: { name?: RouteRecordName; path: string } | null, warnMsg: string) {
	if (!t || (!t.name && !t.path)) {
		ElMessage.warning(warnMsg);
		return;
	}
	if (t.name != null && String(t.name) !== '') {
		router.push({ name: t.name as RouteRecordName }).catch(() => {});
		return;
	}
	router.push(t.path).catch(() => {});
}

/** BI 报表「更多」：找 BI 报表查看菜单（旧首页 goBiReportMore 原样） */
function goBiReportMore(router: Router) {
	const t = findMenuTarget(router, (hay) => {
		if (/biReportViewer|bi_report\/biReportViewer/i.test(hay)) return 100;
		if (/BI报表|bi报表|报表查看/i.test(hay)) return 72;
		return 0;
	});
	pushTarget(router, t, '未找到 BI 报表菜单，请在后台配置菜单与权限');
}

/** 工具软件「更多」：找工具软件管理菜单（旧首页 goToolSoftwareManage 原样） */
function goToolSoftwareManage(router: Router) {
	const t = findMenuTarget(router, (hay) => {
		if (/toolSoftwareManage/i.test(hay) || /tool_software\/index/i.test(hay)) return 100;
		if (/toolSoftware|工具软件/i.test(hay)) return 72;
		return 0;
	});
	pushTarget(router, t, '未找到工具软件管理菜单，请在后台配置菜单与权限');
}

/** 党委「更多」：固定公开页（旧首页 goPartyBulletinMore 原样） */
function goPartyMore(router: Router) {
	router.push({ path: PARTY_COMMITTEE_PUBLIC_PATH }).catch(() => {});
}

/** 文章列表「更多」：按 dataSource 走旧首页三条路径 */
function goArticleMore(router: Router, widget?: { config?: { dataSource?: string } }) {
	const ds = widget?.config?.dataSource || 'inform_notic';
	if (ds === 'inform_bulletin') {
		router.push({ path: BULLETIN_PUBLIC_PATH }).catch(() => {});
		return;
	}
	if (ds === 'daily_tips') {
		router.push({ path: DAILY_TIPS_CENTER_PATH }).catch(() => {});
		return;
	}
	router.push({ path: NOTICE_INBOX_PATH }).catch(() => {});
}

export const widgetMoreHandlers: Record<string, (router: Router, widget?: any) => void> = {
	'bi-report-list': goBiReportMore,
	'tool-download-list': goToolSoftwareManage,
	'party-carousel': goPartyMore,
	'article-list': goArticleMore,
};
