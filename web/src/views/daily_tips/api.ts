import { request } from '/@/utils/service';

const prefix = '/api/daily_tips/';
const categoryPrefix = '/api/daily_tips/categories/';

export function dailyTipsCategories(params?: Record<string, any>) {
	return request({
		url: categoryPrefix,
		method: 'get',
		params: { active_only: 1, ...(params || {}) },
	});
}

export function dailyTipsCategoryCreate(data: Record<string, any>) {
	return request({ url: categoryPrefix, method: 'post', data });
}

export function dailyTipsCategoryUpdate(data: Record<string, any>) {
	return request({ url: categoryPrefix + data.id + '/', method: 'put', data });
}

export function dailyTipsCategoryDelete(id: number | string) {
	return request({ url: categoryPrefix + id + '/', method: 'delete', data: { id } });
}

export function dailyTipsHome(params?: { limit?: number; page?: number }) {
	return request({
		url: prefix + 'home/',
		method: 'get',
		params: params || {},
	});
}

export function dailyTipsGetList(query: Record<string, any>) {
	return request({
		url: prefix,
		method: 'get',
		params: query,
	});
}

export function dailyTipsGetDetail(id: number | string) {
	return request({
		url: prefix + id + '/',
		method: 'get',
	});
}

export function dailyTipsCreate(data: Record<string, any>) {
	return request({
		url: prefix,
		method: 'post',
		data,
	});
}

export function dailyTipsUpdate(data: Record<string, any>) {
	return request({
		url: prefix + data.id + '/',
		method: 'put',
		data,
	});
}

export function dailyTipsDelete(id: number | string) {
	return request({
		url: prefix + id + '/',
		method: 'delete',
		data: { id },
	});
}

export function dailyTipsBatchDelete(keys: (string | number)[]) {
	return request({
		url: prefix + 'multiple_delete/',
		method: 'delete',
		data: { keys },
	});
}

export function dailyTipsPublish(id: number | string) {
	return request({
		url: prefix + id + '/publish/',
		method: 'post',
		data: {},
	});
}

export function dailyTipsOffline(id: number | string) {
	return request({
		url: prefix + id + '/offline/',
		method: 'post',
		data: {},
	});
}

export function dailyTipsBatchPublish(ids: (number | string)[], target_data?: Record<string, any>) {
	return request({
		url: prefix + 'batch_publish/',
		method: 'post',
		data: { ids, target_data },
	});
}

export function dailyTipsRePush(id: number | string, data: Record<string, any>) {
	return request({
		url: prefix + id + '/re_push/',
		method: 'post',
		data,
	});
}

export function dailyTipsUploadAttachment(data: FormData) {
	return request({
		url: prefix + 'upload_attachment/',
		method: 'post',
		timeout: 120000,
		headers: { 'Content-Type': 'multipart/form-data' },
		data,
	});
}

export function dailyTipsAttachmentPreview(attachmentId: number | string) {
	return request({
		url: prefix + `attachments/preview/${attachmentId}/`,
		method: 'get',
	});
}
