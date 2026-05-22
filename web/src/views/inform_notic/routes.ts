import type { RouteRecordRaw } from 'vue-router';

/**
 * 与后台菜单里配置的「路由地址」保持一致（例如 path 填 /notice_inbox）。
 * 收件箱列表、返回按钮使用此 path，需与菜单 web_path 一致。
 */
export const NOTICE_INBOX_PATH = '/notice_inbox';
export const NOTICE_MANAGE_PATH = '/notice_manage';
export const NOTICE_CATEGORY_PATH = '/notice_category';

/**
 * 收件箱通知详情（独立页）。由前端在加载动态菜单后追加注册，
 * 不依赖后台是否配置该 path，避免紧急通知「查看」与菜单 path 不一致时出现 404。
 */
export const NOTICE_INBOX_DETAIL_NAME = 'noticeInboxDetail';

/** 通知管理 — 查看详情（独立页），与收件箱详情一样由前端追加注册 */
export const NOTICE_MANAGE_DETAIL_NAME = 'noticeManageDetail';

/** 与详情页配套：当后台菜单 web_path 不是 /notice_inbox 时，由 backEnd 注入此路由，保证「返回」与弹窗入口可用 */
export const NOTICE_INBOX_LIST_FALLBACK_NAME = 'noticeInboxListFallback';

export const noticeInboxListFallbackRoute: RouteRecordRaw = {
	path: '/notice_inbox',
	name: NOTICE_INBOX_LIST_FALLBACK_NAME,
	component: () => import('/@/views/inform_notic/notice_inbox/index.vue'),
	meta: {
		title: '通知收件箱',
		isLink: '',
		isHide: true,
		isKeepAlive: true,
		isAffix: false,
		isIframe: false,
		icon: '',
		roles: ['admin'],
	},
};

export const noticeInboxDetailRoute: RouteRecordRaw = {
	path: '/notice_inbox/detail/:noticeId',
	name: NOTICE_INBOX_DETAIL_NAME,
	component: () => import('/@/views/inform_notic/notice_inbox/detail.vue'),
	meta: {
		title: '通知详情',
		isLink: '',
		isHide: true,
		isKeepAlive: false,
		isAffix: false,
		isIframe: false,
		icon: '',
		roles: ['admin'],
	},
};

export const noticeManageDetailRoute: RouteRecordRaw = {
	path: '/notice_manage/detail/:noticeId',
	name: NOTICE_MANAGE_DETAIL_NAME,
	component: () => import('/@/views/inform_notic/notice_manage/detail.vue'),
	meta: {
		title: '通知详情（管理）',
		isLink: '',
		isHide: true,
		isKeepAlive: false,
		isAffix: false,
		isIframe: false,
		icon: '',
		roles: ['admin'],
	},
};
