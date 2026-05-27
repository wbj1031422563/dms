import type { RouteRecordRaw } from 'vue-router';

export const PARTY_COMMITTEE_PUBLIC_PATH = '/party_committee_public';
export const PARTY_COMMITTEE_MANAGE_PATH = '/party_committee_manage';
export const PARTY_COMMITTEE_CATEGORY_PATH = '/party_committee_category';

export const PARTY_COMMITTEE_PUBLIC_LIST_FALLBACK_NAME = 'partyCommitteePublicListFallback';
export const PARTY_COMMITTEE_PUBLIC_DETAIL_NAME = 'partyCommitteePublicDetail';
export const PARTY_COMMITTEE_MANAGE_DETAIL_NAME = 'partyCommitteeManageDetail';

export const partyCommitteePublicListFallbackRoute: RouteRecordRaw = {
	path: '/party_committee_public',
	name: PARTY_COMMITTEE_PUBLIC_LIST_FALLBACK_NAME,
	component: () => import('/@/views/party_committee/committee_public/index.vue'),
	meta: {
		title: '党委信息宣传',
		isLink: '',
		isHide: true,
		isKeepAlive: true,
		isAffix: false,
		isIframe: false,
		icon: '',
		roles: ['admin'],
	},
};

export const partyCommitteePublicDetailRoute: RouteRecordRaw = {
	path: '/party_committee_public/detail/:itemId',
	name: PARTY_COMMITTEE_PUBLIC_DETAIL_NAME,
	component: () => import('/@/views/party_committee/committee_public/detail.vue'),
	meta: {
		title: '党委宣传详情',
		isLink: '',
		isHide: true,
		isKeepAlive: false,
		isAffix: false,
		isIframe: false,
		icon: '',
		roles: ['admin'],
	},
};

export const partyCommitteeManageDetailRoute: RouteRecordRaw = {
	path: '/party_committee_manage/detail/:itemId',
	name: PARTY_COMMITTEE_MANAGE_DETAIL_NAME,
	component: () => import('/@/views/party_committee/committee_manage/detail.vue'),
	meta: {
		title: '党委宣传详情（管理）',
		isLink: '',
		isHide: true,
		isKeepAlive: false,
		isAffix: false,
		isIframe: false,
		icon: '',
		roles: ['admin'],
	},
};

export function partyCommitteePublicDetailPath(itemId: string | number) {
	return `${PARTY_COMMITTEE_PUBLIC_PATH}/detail/${itemId}`;
}

export function partyCommitteeManageDetailPath(itemId: string | number) {
	return `${PARTY_COMMITTEE_MANAGE_PATH}/detail/${itemId}`;
}
