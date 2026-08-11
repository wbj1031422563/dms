import type { RouteRecordRaw } from 'vue-router';

export const DAILY_TIPS_CENTER_PATH = '/daily_tips/center';
export const DAILY_TIPS_MANAGE_PATH = '/daily_tips/manage';
export const DAILY_TIPS_CENTER_LIST_FALLBACK_NAME = 'dailyTipsCenterListFallback';
export const DAILY_TIPS_CENTER_DETAIL_NAME = 'dailyTipsCenterDetail';
export const DAILY_TIPS_MANAGE_DETAIL_NAME = 'dailyTipsManageDetail';

export const dailyTipsCenterListFallbackRoute: RouteRecordRaw = {
	path: DAILY_TIPS_CENTER_PATH,
	name: DAILY_TIPS_CENTER_LIST_FALLBACK_NAME,
	component: () => import('/@/views/daily_tips/center/index.vue'),
	meta: {
		title: '贴士中心',
		isLink: '',
		isHide: true,
		isKeepAlive: true,
		isAffix: false,
		isIframe: false,
		icon: '',
		roles: ['admin'],
	},
};

export const dailyTipsCenterDetailRoute: RouteRecordRaw = {
	path: '/daily_tips/center/detail/:tipId',
	name: DAILY_TIPS_CENTER_DETAIL_NAME,
	component: () => import('/@/views/daily_tips/center/detail.vue'),
	meta: {
		title: '贴士详情',
		isLink: '',
		isHide: true,
		isKeepAlive: false,
		isAffix: false,
		isIframe: false,
		icon: '',
		roles: ['admin'],
	},
};

export const dailyTipsManageDetailRoute: RouteRecordRaw = {
	path: '/daily_tips/manage/detail/:tipId',
	name: DAILY_TIPS_MANAGE_DETAIL_NAME,
	component: () => import('/@/views/daily_tips/manage/detail.vue'),
	meta: {
		title: '贴士编辑',
		isLink: '',
		isHide: true,
		isKeepAlive: false,
		isAffix: false,
		isIframe: false,
		icon: '',
		roles: ['admin'],
	},
};

/** 领导值班排班管理 */
export const DUTY_SCHEDULE_PATH = '/daily_tips/duty_schedule';
export const DUTY_SCHEDULE_NAME = 'dutyScheduleManage';

export const dutyScheduleRoute: RouteRecordRaw = {
	path: DUTY_SCHEDULE_PATH,
	name: DUTY_SCHEDULE_NAME,
	component: () => import('/@/views/daily_tips/duty_schedule/index.vue'),
	meta: {
		title: '值班排班',
		isLink: '',
		isHide: false,
		isKeepAlive: true,
		isAffix: false,
		isIframe: false,
		icon: 'Calendar',
		roles: ['admin'],
	},
};

export function dailyTipsCenterDetailPath(tipId: string | number) {
	return `/daily_tips/center/detail/${tipId}`;
}
