import { request } from '/@/utils/service';
import { AddReq, DelReq, EditReq, PageQuery } from '@fast-crud/fast-crud';

export const apiPrefix = '/api/notice/audit-logs/';

export function GetList(query: PageQuery) {
	return request({
		url: apiPrefix,
		method: 'get',
		params: query,
	});
}

export function AddObj(obj: AddReq) {
	return request({
		url: apiPrefix,
		method: 'post',
		data: obj,
	});
}

export function UpdateObj(obj: EditReq) {
	return request({
		url: `${apiPrefix}${obj.id}/`,
		method: 'put',
		data: obj,
	});
}

export function DelObj(id: DelReq) {
	return request({
		url: `${apiPrefix}${id}/`,
		method: 'delete',
		data: { id },
	});
}

export function BatchDelete(keys: (string | number)[]) {
	return request({
		url: `${apiPrefix}multiple_delete/`,
		method: 'delete',
		data: { keys },
	});
}
