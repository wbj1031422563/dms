import { request } from '/@/utils/service';

export const apiPrefix = '/api/ProductBasic/';

export interface ProductBasicNode {
	id: number;
	node_code: string;
	node_name: string;
	description?: string | null;
	parent_id: number | null;
	sort_order: number;
	status: 0 | 1;
	node_level: number;
	path: string;
	children?: ProductBasicNode[];
}

export function getTree(params?: { keyword?: string; status?: '' | 0 | 1 }) {
	return request({
		url: apiPrefix + 'tree/',
		method: 'get',
		params: params || {},
	});
}

export function addNode(data: Partial<ProductBasicNode> & { node_code: string; node_name: string; parent_id?: number | null }) {
	return request({
		url: apiPrefix,
		method: 'post',
		data,
	});
}

export function updateNode(id: number, data: Partial<ProductBasicNode>) {
	return request({
		url: apiPrefix + id + '/',
		method: 'put',
		data,
	});
}

export function deleteNode(id: number) {
	return request({
		url: apiPrefix + id + '/',
		method: 'delete',
		data: { id },
	});
}