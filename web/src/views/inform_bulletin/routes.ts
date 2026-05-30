import type { RouteRecordRaw } from 'vue-router';

/**
 * 与后台菜单里配置的「路由地址（web_path）」保持一致。
 * 列表与详情由 `router/backEnd.ts` 按需注入兜底路由（与 `inform_notic` 一致），避免未配菜单或 path 不一致时首页「更多」与详情 404。
 */
export const BULLETIN_PUBLIC_PATH = '/bulletin_public';
export const BULLETIN_MANAGE_PATH = '/bulletin_manage';
export const BULLETIN_CATEGORY_PATH = '/bulletin_category';

/** 宣传栏列表（兜底路由 name，与通知 `NOTICE_INBOX_LIST_FALLBACK_NAME` 用法一致） */
export const BULLETIN_PUBLIC_LIST_FALLBACK_NAME = 'bulletinPublicListFallback';

/** 全员可读详情（独立页），首页与列表通过 `name` 跳转，不依赖菜单是否注册子路由 */
export const BULLETIN_PUBLIC_DETAIL_NAME = 'bulletinPublicDetail';

/** 资讯管理 — 查看详情（独立页），由 `backEnd` 追加注册，与 `noticeManageDetail` 一致，避免仅配列表菜单时 404 */
export const BULLETIN_MANAGE_DETAIL_NAME = 'bulletinManageDetail';

export const bulletinPublicListFallbackRoute: RouteRecordRaw = {
	path: '/bulletin_public',
	name: BULLETIN_PUBLIC_LIST_FALLBACK_NAME,
	component: () => import('/@/views/inform_bulletin/bulletin_public/index.vue'),
	meta: {
		title: '内部宣传栏',
		isLink: '',
		isHide: true,
		isKeepAlive: true,
		isAffix: false,
		isIframe: false,
		icon: '',
		roles: ['admin'],
	},
};

export const bulletinPublicDetailRoute: RouteRecordRaw = {
	path: '/bulletin_public/detail/:bulletinId',
	name: BULLETIN_PUBLIC_DETAIL_NAME,
	component: () => import('/@/views/inform_bulletin/bulletin_public/detail.vue'),
	meta: {
		title: '宣传详情',
		isLink: '',
		isHide: true,
		isKeepAlive: false,
		isAffix: false,
		isIframe: false,
		icon: '',
		roles: ['admin'],
	},
};

export const bulletinManageDetailRoute: RouteRecordRaw = {
	path: '/bulletin_manage/detail/:bulletinId',
	name: BULLETIN_MANAGE_DETAIL_NAME,
	component: () => import('/@/views/inform_bulletin/bulletin_manage/detail.vue'),
	meta: {
		title: '宣传详情（管理）',
		isLink: '',
		isHide: true,
		isKeepAlive: false,
		isAffix: false,
		isIframe: false,
		icon: '',
		roles: ['admin'],
	},
};

/** 与菜单 path 对齐时的详情 path（外链、文档等场景可用） */
export function bulletinPublicDetailPath(bulletinId: string | number) {
	return `${BULLETIN_PUBLIC_PATH}/detail/${bulletinId}`;
}

/** 维护端详情 path */
export function bulletinManageDetailPath(bulletinId: string | number) {
	return `${BULLETIN_MANAGE_PATH}/detail/${bulletinId}`;
}
