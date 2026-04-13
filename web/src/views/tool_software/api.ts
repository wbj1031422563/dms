import { request } from '/@/utils/service';
import { PageQuery, AddReq, DelReq, EditReq, InfoReq } from '@fast-crud/fast-crud';

export const apiPrefix = '/api/toolSoftwareManage/';

const META_KEYS = ['name', 'code', 'version', 'status', 'sort', 'memo', 'description'] as const;

function appendMeta(fd: FormData, form: Record<string, any>) {
	for (const k of META_KEYS) {
		const v = form[k];
		if (v === undefined || v === null || v === '') {
			continue;
		}
		fd.append(k, String(v));
	}
}

function pickMeta(form: Record<string, any>) {
	const o: Record<string, any> = {};
	for (const k of META_KEYS) {
		const v = form[k];
		if (v !== undefined && v !== null && v !== '') {
			o[k] = v;
		}
	}
	return o;
}

const multipartHeaders = { 'Content-Type': 'multipart/form-data' };

export function GetList(query: PageQuery) {
	return request({
		url: apiPrefix,
		method: 'get',
		params: query,
	});
}

export function GetObj(id: InfoReq) {
	return request({
		url: apiPrefix + id,
		method: 'get',
	});
}

export function AddObj(form: AddReq, zipFiles: File[]) {
	const fd = new FormData();
	appendMeta(fd, form);
	for (const f of zipFiles) {
		fd.append('zip_files', f);
	}
	return request({
		url: apiPrefix,
		method: 'post',
		data: fd,
		timeout: 300000,
		headers: multipartHeaders,
	});
}

/** 仅更新元数据（无新 ZIP、无删除附件） */
export function UpdateObjMeta(form: EditReq) {
	return request({
		url: apiPrefix + form.id + '/',
		method: 'put',
		data: pickMeta(form),
	});
}

/** 追加 ZIP 与/或删除已有附件（removedIds 为空则只追加或不改文件） */
export function UpdateObjWithZip(form: EditReq, zipFiles: File[], removedIds: number[]) {
	const fd = new FormData();
	appendMeta(fd, form);
	for (const f of zipFiles) {
		fd.append('zip_files', f);
	}
	if (removedIds.length) {
		fd.append('removed_file_ids', JSON.stringify(removedIds));
	}
	return request({
		url: apiPrefix + form.id + '/',
		method: 'put',
		data: fd,
		timeout: 300000,
		headers: multipartHeaders,
	});
}

export function DelObj(id: DelReq) {
	return request({
		url: apiPrefix + id + '/',
		method: 'delete',
		data: { id },
	});
}

export function BatchDelete(keys: (string | number)[]) {
	return request({
		url: apiPrefix + 'multiple_delete/',
		method: 'delete',
		data: { keys },
	});
}

/** 打包下载该工具下全部附件（后端 GET download/?all=1，多文件为 ZIP） */
export function DownloadToolAllBundle(id: string | number) {
	return request({
		url: apiPrefix + id + '/download/',
		method: 'get',
		params: { all: 1 },
		responseType: 'blob',
		timeout: 600000,
	});
}
