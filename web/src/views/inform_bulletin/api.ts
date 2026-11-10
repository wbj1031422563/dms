import { request } from '/@/utils/service';

const adminItemsPrefix = '/api/bulletin/admin/items/';
const adminCategoriesPrefix = '/api/bulletin/admin/categories/';
const publicPrefix = '/api/bulletin/public/';

// ---------- 宣传条目（管理端） ----------

export function bulletinAdminGetList(query: Record<string, any>) {
	return request({
		url: adminItemsPrefix,
		method: 'get',
		params: query,
	});
}

export function bulletinAdminGetDetail(id: number | string) {
	return request({
		url: adminItemsPrefix + id + '/',
		method: 'get',
	});
}

export function bulletinAdminCreate(data: Record<string, any>) {
	return request({
		url: adminItemsPrefix,
		method: 'post',
		data,
	});
}

export function bulletinAdminUpdate(data: Record<string, any>) {
	return request({
		url: adminItemsPrefix + data.id + '/',
		method: 'put',
		data,
	});
}

export function bulletinAdminDelete(id: number | string) {
	return request({
		url: adminItemsPrefix + id + '/',
		method: 'delete',
		data: { id },
	});
}

export function bulletinAdminBatchDelete(keys: (string | number)[]) {
	return request({
		url: adminItemsPrefix + 'multiple_delete/',
		method: 'delete',
		data: { keys },
	});
}

export function bulletinAdminPublish(id: number | string) {
	return request({
		url: adminItemsPrefix + id + '/publish/',
		method: 'post',
		data: {},
	});
}

export function bulletinAdminOffline(id: number | string) {
	return request({
		url: adminItemsPrefix + id + '/offline/',
		method: 'post',
		data: {},
	});
}

export function bulletinAdminArchive(id: number | string) {
	return request({
		url: adminItemsPrefix + id + '/archive/',
		method: 'post',
		data: {},
	});
}

/** 封面图上传：返回 file_url（存主表 cover）、url（浏览器可访问，仅展示） */
export function bulletinAdminUploadCover(data: FormData) {
	return request({
		url: adminItemsPrefix + 'upload_cover_image/',
		method: 'post',
		timeout: 120000,
		data,
	});
}

/** 正文插图 / 视频上传 */
export function bulletinAdminUploadEditorMedia(data: FormData) {
	return request({
		url: adminItemsPrefix + 'upload_editor_image/',
		method: 'post',
		timeout: 300000,
		data,
	});
}

export function bulletinAdminUploadAttachment(data: FormData) {
	return request({
		url: adminItemsPrefix + 'upload_attachment/',
		method: 'post',
		timeout: 120000,
		headers: { 'Content-Type': 'multipart/form-data' },
		data,
	});
}

export function bulletinPublicAttachmentPreview(attachmentId: number | string) {
	return request({
		url: publicPrefix + `attachments/preview/${attachmentId}/`,
		method: 'get',
	});
}

// ---------- 分类 ----------

export function bulletinCategoryGetList(query: Record<string, any>) {
	return request({
		url: adminCategoriesPrefix,
		method: 'get',
		params: query,
	});
}

export function bulletinCategoryCreate(data: Record<string, any>) {
	return request({
		url: adminCategoriesPrefix,
		method: 'post',
		data,
	});
}

export function bulletinCategoryUpdate(data: Record<string, any>) {
	return request({
		url: adminCategoriesPrefix + data.id + '/',
		method: 'put',
		data,
	});
}

export function bulletinCategoryDelete(id: number | string) {
	return request({
		url: adminCategoriesPrefix + id + '/',
		method: 'delete',
		data: { id },
	});
}

export function bulletinCategoryBatchDelete(keys: (string | number)[]) {
	return request({
		url: adminCategoriesPrefix + 'multiple_delete/',
		method: 'delete',
		data: { keys },
	});
}

// ---------- 全员可读（需登录） ----------

export function bulletinPublicHome(params?: { limit?: number; page?: number }) {
	return request({
		url: publicPrefix + 'home/',
		method: 'get',
		params: params || {},
	});
}

export function bulletinPublicList(query: Record<string, any>) {
	return request({
		url: publicPrefix + 'list/',
		method: 'get',
		params: query,
	});
}

export function bulletinPublicGetDetail(id: number | string) {
	return request({
		url: publicPrefix + id + '/',
		method: 'get',
	});
}
