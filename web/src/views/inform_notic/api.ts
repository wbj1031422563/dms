import { request } from '/@/utils/service';

const noticesPrefix = '/api/notice/notices/';
const inboxPrefix = '/api/notice/inbox/';
const categoriesPrefix = '/api/notice/categories/';
const auditLogsPrefix = '/api/notice/audit-logs/';

// ---------- 通知（发布端） ----------

export function noticeGetList(query: Record<string, any>) {
	return request({
		url: noticesPrefix,
		method: 'get',
		params: query,
	});
}

export function noticeGetDetail(id: number | string) {
	return request({
		url: noticesPrefix + id + '/',
		method: 'get',
	});
}

export function noticeCreate(data: Record<string, any>) {
	return request({
		url: noticesPrefix,
		method: 'post',
		data,
	});
}

export function noticeUpdate(data: Record<string, any>) {
	return request({
		url: noticesPrefix + data.id + '/',
		method: 'put',
		data,
	});
}

export function noticeDelete(id: number | string) {
	return request({
		url: noticesPrefix + id + '/',
		method: 'delete',
		data: { id },
	});
}

export function noticeBatchDelete(keys: (string | number)[]) {
	return request({
		url: noticesPrefix + 'multiple_delete/',
		method: 'delete',
		data: { keys },
	});
}

export function noticePublish(id: number | string) {
	return request({
		url: noticesPrefix + id + '/publish/',
		method: 'post',
		data: {},
	});
}

export function noticeBatchPublish(ids: (number | string)[]) {
	return request({
		url: noticesPrefix + 'batch_publish/',
		method: 'post',
		data: { ids },
	});
}

export function noticeRePush(id: number | string, data: Record<string, any>) {
	return request({
		url: noticesPrefix + id + '/re_push/',
		method: 'post',
		data,
	});
}

export function noticeRevoke(id: number | string) {
	return request({
		url: noticesPrefix + id + '/revoke/',
		method: 'post',
		data: {},
	});
}

export function noticeArchive(id: number | string) {
	return request({
		url: noticesPrefix + id + '/archive/',
		method: 'post',
		data: {},
	});
}

export function noticeReadStats(id: number | string) {
	return request({
		url: noticesPrefix + id + '/read_stats/',
		method: 'get',
	});
}

export function noticeUploadAttachment(data: FormData) {
	return request({
		url: noticesPrefix + 'upload_attachment/',
		method: 'post',
		timeout: 120000,
		headers: { 'Content-Type': 'multipart/form-data' },
		data,
	});
}

export function noticeAttachmentPreview(attachmentId: number | string) {
	return request({
		url: noticesPrefix + `attachments/preview/${attachmentId}/`,
		method: 'get',
	});
}

export function inboxAttachmentPreview(attachmentId: number | string) {
	return request({
		url: inboxPrefix + `attachments/preview/${attachmentId}/`,
		method: 'get',
	});
}

// ---------- 通知中心（收件箱） ----------

export function inboxGetList(query: Record<string, any>) {
	return request({
		url: inboxPrefix,
		method: 'get',
		params: query,
	});
}

export function inboxGetDetail(recipientRowId: number | string) {
	return request({
		url: inboxPrefix + recipientRowId + '/',
		method: 'get',
	});
}

export function inboxFindByNotice(noticeId: number | string) {
	return request({
		url: inboxPrefix + 'find_by_notice/',
		method: 'get',
		params: { notice_id: noticeId },
	});
}

export function inboxUnreadCount() {
	return request({
		url: inboxPrefix + 'unread_count/',
		method: 'get',
	});
}

// ---------- 分类 ----------

export function categoryGetList(query: Record<string, any>) {
	return request({
		url: categoriesPrefix,
		method: 'get',
		params: query,
	});
}

export function categoryCreate(data: Record<string, any>) {
	return request({
		url: categoriesPrefix,
		method: 'post',
		data,
	});
}

export function categoryUpdate(data: Record<string, any>) {
	return request({
		url: categoriesPrefix + data.id + '/',
		method: 'put',
		data,
	});
}

export function categoryDelete(id: number | string) {
	return request({
		url: categoriesPrefix + id + '/',
		method: 'delete',
		data: { id },
	});
}

export function categoryBatchDelete(keys: (string | number)[]) {
	return request({
		url: categoriesPrefix + 'multiple_delete/',
		method: 'delete',
		data: { keys },
	});
}

// ---------- 审计日志 ----------

export function auditLogGetList(query: Record<string, any>) {
	return request({
		url: auditLogsPrefix,
		method: 'get',
		params: query,
	});
}

export function auditLogCreate(data: Record<string, any>) {
	return request({
		url: auditLogsPrefix,
		method: 'post',
		data,
	});
}

export function auditLogUpdate(data: Record<string, any>) {
	return request({
		url: auditLogsPrefix + data.id + '/',
		method: 'put',
		data,
	});
}

export function auditLogDelete(id: number | string) {
	return request({
		url: auditLogsPrefix + id + '/',
		method: 'delete',
		data: { id },
	});
}

export function auditLogBatchDelete(keys: (string | number)[]) {
	return request({
		url: auditLogsPrefix + 'multiple_delete/',
		method: 'delete',
		data: { keys },
	});
}
