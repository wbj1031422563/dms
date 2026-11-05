import { request } from '/@/utils/service';

/** dvadmin 列表：data 可能是数组，也可能包在 data/results 里。 */
export function unwrapList(res: any): any[] {
	const data = res?.data;
	if (Array.isArray(data)) return data;
	if (Array.isArray(data?.data)) return data.data;
	if (Array.isArray(data?.results)) return data.results;
	return [];
}

export function listPortalPages() {
	return request({ url: '/api/portal/pages/', method: 'get', params: { limit: 1000 } });
}

export function listWidgetTypes() {
	return request({ url: '/api/portal/widget-types/', method: 'get', params: { limit: 1000 } });
}

export function updateWidgetType(id: number, data: Record<string, unknown>) {
	return request({ url: `/api/portal/widget-types/${id}/`, method: 'put', data });
}

export function listWidgetInstances() {
	// 不用 query.page 过滤：与 dvadmin 分页参数 page 撞名，会把「第几页」当成页面 FK。
	return request({
		url: '/api/portal/widget-instances/',
		method: 'get',
		params: { limit: 1000 },
	});
}

export function createWidgetInstance(data: Record<string, unknown>) {
	return request({ url: '/api/portal/widget-instances/', method: 'post', data });
}

export function updateWidgetInstance(id: number, data: Record<string, unknown>) {
	return request({ url: `/api/portal/widget-instances/${id}/`, method: 'put', data });
}

export function deleteWidgetInstance(id: number) {
	return request({ url: `/api/portal/widget-instances/${id}/`, method: 'delete' });
}

export function batchLayout(items: Array<Record<string, unknown>>) {
	return request({ url: '/api/portal/widget-instances/batch_layout/', method: 'put', data: { items } });
}
