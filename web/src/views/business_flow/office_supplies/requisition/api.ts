import { request, downloadFile } from '/@/utils/service';

export const apiPrefix = '/api/office-supplies/requisitions/';

export function GetList(params: Record<string, unknown>) {
	return request({
		url: apiPrefix,
		method: 'get',
		params,
	});
}

export function GetDetail(id: number | string) {
	return request({
		url: apiPrefix + id + '/',
		method: 'get',
	});
}

export function Create(data: Record<string, unknown>) {
	return request({
		url: apiPrefix,
		method: 'post',
		data,
	});
}

export function Update(id: number | string, data: Record<string, unknown>) {
	return request({
		url: apiPrefix + id + '/',
		method: 'put',
		data,
	});
}

export function Remove(id: number | string) {
	return request({
		url: apiPrefix + id + '/',
		method: 'delete',
		data: { id },
	});
}

export function Submit(id: number | string) {
	return request({
		url: apiPrefix + id + '/submit/',
		method: 'post',
		data: {},
	});
}

/** 审批中由发起人撤销 */
export function Cancel(id: number | string) {
	return request({
		url: apiPrefix + id + '/cancel/',
		method: 'post',
		data: {},
	});
}

/** 导出当前筛选下的申请单（含明细行，一条明细一行） */
export function exportRequisitions(params: Record<string, unknown>) {
	return downloadFile({
		url: apiPrefix + 'export_data/',
		params,
		method: 'get',
	});
}

export type CatalogOptionParams = {
	limit?: number;
	/** 耗材分类：系统字典 office_supply_category 的 value */
	category?: string | number | null;
	/** 名称/品牌/规格模糊 */
	search?: string;
	/** 逗号分隔 id，编辑回显时合并进结果 */
	ids?: string;
};

/** 耗材下拉：支持分类 + 关键字级联筛选（仅需登录） */
export function GetCatalogOptions(params: CatalogOptionParams = {}) {
	const q: Record<string, unknown> = {
		limit: params.limit ?? 80,
	};
	if (params.category != null && params.category !== '') {
		q.category = String(params.category);
	}
	if (params.search?.trim()) q.search = params.search.trim();
	if (params.ids?.trim()) q.ids = params.ids.trim();
	return request({
		url: '/api/office-supplies/catalog/options/',
		method: 'get',
		params: q,
	});
}
