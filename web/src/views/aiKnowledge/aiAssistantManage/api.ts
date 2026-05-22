import { request } from '/@/utils/service';
import { PageQuery, AddReq, DelReq, EditReq, InfoReq } from '@fast-crud/fast-crud';

export const apiPrefix = '/api/aiAssistantManage/';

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

/** 授权详情：角色、部门、展开用户（分页） */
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
