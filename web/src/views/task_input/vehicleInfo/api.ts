import { request } from '/@/utils/service';

export const apiPrefix = '/api/VehicleBasic/';

export interface VehicleModuleItem {
	id?: number;
	module_name: string;
	module_param: string;
	param_value: string;
}

export interface VehicleBasicItem {
	id: number;
	product_type: string;
	platform: string;
	model_type: string;
	dispatch_number: string;
	dimension: string;
	weight: string | number;
	axle_load: string;
	wheel_load: string;
	center: string;
	description?: string | null;
	modules?: VehicleModuleItem[];
}

export interface VehicleListQuery {
	page?: number;
	limit?: number;
	search?: string;
}

export function getVehicleList(params: VehicleListQuery) {
	return request({
		url: apiPrefix,
		method: 'get',
		params,
	});
}

export function getVehicleDetail(id: number) {
	return request({
		url: `${apiPrefix}${id}/`,
		method: 'get',
	});
}

export function createVehicle(data: Partial<VehicleBasicItem>) {
	return request({
		url: apiPrefix,
		method: 'post',
		data,
	});
}

export function updateVehicle(id: number, data: Partial<VehicleBasicItem>) {
	return request({
		url: `${apiPrefix}${id}/`,
		method: 'put',
		data,
	});
}

export function deleteVehicle(id: number) {
	return request({
		url: `${apiPrefix}${id}/`,
		method: 'delete',
		data: { id },
	});
}
