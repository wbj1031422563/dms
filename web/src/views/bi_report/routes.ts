import type { RouteRecordRaw } from 'vue-router';

/** 智析看板 iframe 嵌入页（通过报表 ID 加载，新标签页打开，地址栏不暴露真实第三方 URL） */
export const BI_REPORT_EMBED_VIEW_NAME = 'biReportEmbedView';

export const biReportEmbedViewRoute: RouteRecordRaw = {
	path: '/bi_report/view/:reportId',
	name: BI_REPORT_EMBED_VIEW_NAME,
	component: () => import('/@/views/bi_report/biReportViewer/embed.vue'),
	meta: {
		title: '智析看板',
		isLink: '',
		isHide: true,
		isKeepAlive: false,
		isAffix: false,
		isIframe: false,
		icon: '',
		roles: ['admin'],
	},
};

export function biReportEmbedViewPath(reportId: string | number) {
	return `/bi_report/view/${reportId}`;
}

/** 生成智析看板嵌入页完整地址（hash 路由，不暴露第三方 iframe_url） */
export function biReportEmbedViewHref(reportId: string | number) {
	const { origin, pathname } = window.location;
	return `${origin}${pathname}#${biReportEmbedViewPath(reportId)}`;
}

/** 在新标签页打开智析看板（通过报表 ID 加载，地址栏仅显示 /bi_report/view/:id） */
export function openBiReportEmbedInNewTab(reportId: string | number) {
	window.open(biReportEmbedViewHref(reportId), '_blank', 'noopener,noreferrer');
}
