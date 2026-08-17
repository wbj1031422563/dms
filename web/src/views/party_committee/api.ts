import { request } from '/@/utils/service';

const adminItemsPrefix = '/api/party_committee/admin/items/';
const adminCategoriesPrefix = '/api/party_committee/admin/categories/';
const publicPrefix = '/api/party_committee/public/';

export function partyCommitteeAdminGetList(query: Record<string, any>) {
	return request({
		url: adminItemsPrefix,
		method: 'get',
		params: query,
	});
}

export function partyCommitteeAdminGetDetail(id: number | string) {
	return request({
		url: adminItemsPrefix + id + '/',
		method: 'get',
	});
}

export function partyCommitteeAdminCreate(data: Record<string, any>) {
	return request({
		url: adminItemsPrefix,
		method: 'post',
		data,
	});
}

export function partyCommitteeAdminUpdate(data: Record<string, any>) {
	return request({
		url: adminItemsPrefix + data.id + '/',
		method: 'put',
		data,
	});
}

export function partyCommitteeAdminDelete(id: number | string) {
	return request({
		url: adminItemsPrefix + id + '/',
		method: 'delete',
		data: { id },
	});
}

export function partyCommitteeAdminBatchDelete(keys: (string | number)[]) {
	return request({
		url: adminItemsPrefix + 'multiple_delete/',
		method: 'delete',
		data: { keys },
	});
}

export function partyCommitteeAdminPublish(id: number | string, data?: Record<string, any>) {
	return request({
		url: adminItemsPrefix + id + '/publish/',
		method: 'post',
		data: data || {},
	});
}

export function partyCommitteeAdminBatchPublish(ids: (number | string)[]) {
	return request({
		url: adminItemsPrefix + 'batch_publish/',
		method: 'post',
		data: { ids },
	});
}

export function partyCommitteeAdminRePush(id: number | string, data: Record<string, any>) {
	return request({
		url: adminItemsPrefix + id + '/re_push/',
		method: 'post',
		data,
	});
}

export function partyCommitteeAdminOffline(id: number | string) {
	return request({
		url: adminItemsPrefix + id + '/offline/',
		method: 'post',
		data: {},
	});
}

export function partyCommitteeAdminArchive(id: number | string) {
	return request({
		url: adminItemsPrefix + id + '/archive/',
		method: 'post',
		data: {},
	});
}

export function partyCommitteeAdminUploadCover(data: FormData) {
	return request({
		url: adminItemsPrefix + 'upload_cover_image/',
		method: 'post',
		timeout: 120000,
		headers: { 'Content-Type': 'multipart/form-data' },
		data,
	});
}

export function partyCommitteeAdminUploadAttachment(data: FormData) {
	return request({
		url: adminItemsPrefix + 'upload_attachment/',
		method: 'post',
		timeout: 120000,
		headers: { 'Content-Type': 'multipart/form-data' },
		data,
	});
}

export function partyCommitteePublicAttachmentPreview(attachmentId: number | string) {
	return request({
		url: publicPrefix + `attachments/preview/${attachmentId}/`,
		method: 'get',
	});
}

export function partyCommitteeCategoryGetList(query: Record<string, any>) {
	return request({
		url: adminCategoriesPrefix,
		method: 'get',
		params: query,
	});
}

export function partyCommitteeCategoryCreate(data: Record<string, any>) {
	return request({
		url: adminCategoriesPrefix,
		method: 'post',
		data,
	});
}

export function partyCommitteeCategoryUpdate(data: Record<string, any>) {
	return request({
		url: adminCategoriesPrefix + data.id + '/',
		method: 'put',
		data,
	});
}

export function partyCommitteeCategoryDelete(id: number | string) {
	return request({
		url: adminCategoriesPrefix + id + '/',
		method: 'delete',
		data: { id },
	});
}

export function partyCommitteeCategoryBatchDelete(keys: (string | number)[]) {
	return request({
		url: adminCategoriesPrefix + 'multiple_delete/',
		method: 'delete',
		data: { keys },
	});
}

export function partyCommitteePublicHome(params?: { limit?: number }) {
	return request({
		url: publicPrefix + 'home/',
		method: 'get',
		params: params || {},
	});
}

export function partyCommitteePublicList(query: Record<string, any>) {
	return request({
		url: publicPrefix + 'list/',
		method: 'get',
		params: query,
	});
}

export function partyCommitteePublicGetDetail(id: number | string) {
	return request({
		url: publicPrefix + id + '/',
		method: 'get',
	});
}
