import { request, downloadFile } from '/@/utils/service';
import type { PageQuery, UserPageQuery } from '@fast-crud/fast-crud';

export const apiPrefix = '/api/office-supplies/catalog/';

export function GetList(query: PageQuery) {
	return request({
		url: apiPrefix,
		method: 'get',
		params: query,
	});
}

export function GetObj(id: number | string) {
	return request({
		url: apiPrefix + id + '/',
		method: 'get',
	});
}

export function AddObj(data: Record<string, unknown>) {
	return request({
		url: apiPrefix,
		method: 'post',
		data,
	});
}

export function UpdateObj(data: Record<string, unknown> & { id: number | string }) {
	return request({
		url: apiPrefix + data.id + '/',
		method: 'put',
		data,
	});
}

export function DelObj(id: number | string) {
	return request({
		url: apiPrefix + id + '/',
		method: 'delete',
		data: { id },
	});
}

export function BatchDelete(keys: (number | string)[]) {
	return request({
		url: apiPrefix + 'multiple_delete/',
		method: 'delete',
		data: { keys },
	});
}

export function exportData(params: UserPageQuery) {
	return downloadFile({
		url: apiPrefix + 'export_data/',
		params,
		method: 'get',
	});
}
