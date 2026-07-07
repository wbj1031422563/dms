import type { RouteRecordRaw } from 'vue-router';

/** 智析看板 iframe 嵌入页（通过报表 ID 加载，地址栏不暴露真实第三方 URL） */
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
