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

export function ensurePortalDraft(pageCode = 'home') {
	return request({ url: '/api/portal/pages/ensure-draft/', method: 'post', data: { page_code: pageCode } });
}

export function listPortalReleases(pageCode = 'home') {
	return request({ url: '/api/portal/pages/releases/', method: 'get', params: { page_code: pageCode } });
}

export function publishPortalDraft(pageCode: string, draftVersion?: string, note?: string) {
	return request({
		url: '/api/portal/pages/publish-draft/',
		method: 'post',
		data: { page_code: pageCode, draft_version: draftVersion, note },
	});
}

export function rollbackPortalRelease(pageCode: string, releaseId: number, pageVersion?: string) {
	return request({
		url: '/api/portal/pages/rollback-release/',
		method: 'post',
		data: { page_code: pageCode, release_id: releaseId, page_version: pageVersion },
	});
}

export function getPortalHome() {
	return request({ url: '/api/portal/home/', method: 'get', params: { code: 'home' } });
}

export function getPortalHomeRollout() {
	return request({ url: '/api/portal/home-rollout/', method: 'get' });
}

export function updatePortalHomeRollout(data: Record<string, unknown>) {
	return request({ url: '/api/portal/home-rollout/', method: 'put', data });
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

export function batchLayout(
	items: Array<Record<string, unknown>>,
	options: { pageId?: number; pageVersion?: string; note?: string } = {}
) {
	return request({
		url: '/api/portal/widget-instances/batch_layout/',
		method: 'put',
		data: {
			items,
			page_id: options.pageId,
			page_version: options.pageVersion,
			note: options.note,
		},
	});
}

export function listLayoutRevisions(pageId: number) {
	return request({ url: `/api/portal/pages/${pageId}/layout-revisions/`, method: 'get' });
}

export function listPortalAuditLogs(params: Record<string, unknown> = {}) {
	return request({
		url: '/api/portal/audit-logs/',
		method: 'get',
		params: { limit: 100, ...params },
	});
}

export function rollbackLayout(pageId: number, revisionId: number, pageVersion?: string) {
	return request({
		url: `/api/portal/pages/${pageId}/rollback-layout/`,
		method: 'post',
		data: { revision_id: revisionId, page_version: pageVersion },
	});
}
