import { request } from '/@/utils/service';
import { PageQuery, AddReq, DelReq, EditReq, InfoReq } from '@fast-crud/fast-crud';

export const apiPrefix = '/api/biReportManage/';

export function GetList(query: PageQuery) {
	return request({
		url: apiPrefix,
		method: 'get',
		params: query,
	});
}

export function GetObj(id: InfoReq) {
	return request({
		url: apiPrefix + id + '/',
		method: 'get',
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
		url: apiPrefix + obj.id + '/',
		method: 'put',
		data: obj,
	});
}

export function DelObj(id: DelReq) {
	return request({
		url: apiPrefix + id + '/',
		method: 'delete',
		data: { id },
	});
}

export function GetAuthScope(
	id: number,
	params: { page?: number; limit?: number } = {}
) {
	return request({
		url: `${apiPrefix}${id}/auth_scope/`,
		method: 'get',
		params,
	});
}

export function RevokeAuth(
	id: number,
	data: { revoke_type: 'user' | 'role' | 'dept'; ids: number[] }
) {
	return request({
		url: `${apiPrefix}${id}/revoke_auth/`,
		method: 'post',
		data,
	});
}

export function GrantAuth(
	id: number,
	data:
		| { grant_type: 'user' | 'role' | 'dept'; ids: number[] }
		| { grant_type: 'is_all'; is_all: boolean }
) {
	return request({
		url: `${apiPrefix}${id}/grant_auth/`,
		method: 'post',
		data,
	});
}

export function GetAuthOptions(
	type: 'users' | 'roles' | 'depts',
	params: { search?: string; page?: number; limit?: number } = {}
) {
	return request({
		url: `${apiPrefix}auth_options/${type}/`,
		method: 'get',
		params,
	});
}

/** 推送：向当前报表全部授权用户发送消息/WebSocket */
export function PushReport(id: number) {
	return request({
		url: `${apiPrefix}${id}/push/`,
		method: 'post',
	});
}

/** 补推：仅向新增授权用户发送消息/WebSocket */
export function RePushReport(id: number) {
	return request({
		url: `${apiPrefix}${id}/re_push/`,
		method: 'post',
	});
}

/** 批量推送已启用报表 */
export function BatchPush(ids: number[]) {
	return request({
		url: `${apiPrefix}batch_push/`,
		method: 'post',
		data: { ids },
	});
}

/** 上传自定义图标 */
export function UploadIcon(file: File) {
	const formData = new FormData();
	formData.append("file", file);
	return request({
		url: `${apiPrefix}upload_icon/`,
		method: "post",
		data: formData,
		headers: { "Content-Type": "multipart/form-data" },
	});
}
