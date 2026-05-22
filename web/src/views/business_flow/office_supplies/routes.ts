import type { RouteRecordRaw } from 'vue-router';

/** 与后台菜单「路由地址 web_path」保持一致，便于菜单与兜底路由对齐 */
export const OFFICE_SUPPLY_HUB_PATH = '/office_supply';
export const OFFICE_SUPPLY_CATALOG_PATH = '/office_supply_catalog';
export const OFFICE_SUPPLY_REQUISITION_PATH = '/office_supply_requisition';

export const OFFICE_SUPPLY_HUB_NAME = 'officeSupplyHub';

/** 耗材台账（管理维度）兜底 */
export const officeSupplyCatalogFallbackRoute: RouteRecordRaw = {
	path: OFFICE_SUPPLY_CATALOG_PATH,
	name: 'officeSupplyCatalog',
	component: () => import('/@/views/business_flow/office_supplies/catalog/index.vue'),
	meta: {
		title: '办公耗材台账',
		isLink: '',
		isHide: true,
		isKeepAlive: true,
		isAffix: false,
		isIframe: false,
		icon: '',
		roles: ['admin'],
	},
};

/** 领用申请（领用维度）兜底 */
export const officeSupplyRequisitionFallbackRoute: RouteRecordRaw = {
	path: OFFICE_SUPPLY_REQUISITION_PATH,
	name: 'officeSupplyRequisition',
	component: () => import('/@/views/business_flow/office_supplies/requisition/index.vue'),
	meta: {
		title: '耗材领用申请',
		isLink: '',
		isHide: true,
		isKeepAlive: true,
		isAffix: false,
		isIframe: false,
		icon: '',
		roles: ['admin'],
	},
};

/** 两维度入口（可选）；直接访问或菜单指向此 path */
export const officeSupplyHubFallbackRoute: RouteRecordRaw = {
	path: OFFICE_SUPPLY_HUB_PATH,
	name: OFFICE_SUPPLY_HUB_NAME,
	component: () => import('/@/views/business_flow/office_supplies/index.vue'),
	meta: {
		title: '办公耗材',
		isLink: '',
		isHide: true,
		isKeepAlive: false,
		isAffix: false,
		isIframe: false,
		icon: '',
		roles: ['admin'],
	},
};
