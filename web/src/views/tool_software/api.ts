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

export function pickMeta(form: Record<string, any>) {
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

export function CreateMeta(form: Record<string, any>) {
	return request({
		url: apiPrefix,
		method: 'post',
		data: form,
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

export function UpdateObjMeta(form: EditReq) {
	return request({
		url: apiPrefix + form.id + '/',
		method: 'put',
		data: pickMeta(form),
	});
}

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

export function DownloadToolAllBundle(id: string | number) {
	return request({
		url: apiPrefix + id + '/download/',
		method: 'get',
		params: { all: 1 },
		responseType: 'blob',
		timeout: 600000,
	});
}

// ---------------------------------------------------------------------------
//  分片上传 API & 编排器（含断点续传 + 自动重试）
// ---------------------------------------------------------------------------

const CHUNK_SIZE = 5 * 1024 * 1024; // 5 MB —— S3 最小分片
const MAX_RETRIES = 3;
const PRESIGN_BATCH = 50; // 每次批量请求的预签名 URL 数
const RESUME_STORAGE_KEY = 'tool_sw_chunk_uploads';

export interface ChunkPart {
	part_number: number;
	etag: string;
}

export interface ChunkUploadState {
	uploadId: string;
	objectName: string;
	fileName: string;
	fileSize: number;
	/** 用于校验续传时文件是否一致 */
	fileFingerprint: string;
	parts: ChunkPart[];
}

export interface ChunkUploadProgress {
	fileName: string;
	/** 0 ~ 100 */
	percent: number;
	/** uploaded / total bytes */
	loaded: number;
	total: number;
	status: 'uploading' | 'success' | 'error' | 'paused' | 'cancelled';
	message?: string;
}

/** 用户主动取消上传时抛出 */
export class UploadCancelledError extends Error {
	constructor(message = '用户取消上传') {
		super(message);
		this.name = 'UploadCancelledError';
	}
}

export function isUploadCancelled(err: unknown): boolean {
	return err instanceof UploadCancelledError || (err instanceof Error && err.message === '用户取消上传');
}

/** 简单文件指纹：name + size + lastModified（避免续传时文件被替换） */
function fileFingerprint(file: File): string {
	return `${file.name}__${file.size}__${file.lastModified}`;
}

// ---- localStorage 缓存，支持断点续传 ----

function loadResumeCache(): Record<string, ChunkUploadState> {
	try {
		return JSON.parse(localStorage.getItem(RESUME_STORAGE_KEY) || '{}');
	} catch {
		return {};
	}
}

function saveResumeCache(cache: Record<string, ChunkUploadState>) {
	try {
		localStorage.setItem(RESUME_STORAGE_KEY, JSON.stringify(cache));
	} catch {
		/* quota exceeded – ignore */
	}
}

function cacheKey(file: File): string {
	return fileFingerprint(file);
}

function saveUploadState(file: File, state: ChunkUploadState) {
	const cache = loadResumeCache();
	cache[cacheKey(file)] = state;
	saveResumeCache(cache);
}

function loadUploadState(file: File): ChunkUploadState | null {
	const cache = loadResumeCache();
	const s = cache[cacheKey(file)];
	if (!s) return null;
	if (s.fileFingerprint !== fileFingerprint(file)) return null;
	return s;
}

function clearUploadState(file: File) {
	const cache = loadResumeCache();
	delete cache[cacheKey(file)];
	saveResumeCache(cache);
}

// ---- 后端 API 调用 ----

async function apiChunkInit(fileName: string, fileSize: number, contentType: string) {
	const res = await request({
		url: apiPrefix + 'chunk_upload/init/',
		method: 'post',
		data: { file_name: fileName, file_size: fileSize, content_type: contentType },
	});
	return res.data as { upload_id: string; object_name: string };
}

async function apiChunkPresign(uploadId: string, objectName: string, partNumbers: number[]) {
	const res = await request({
		url: apiPrefix + 'chunk_upload/presign/',
		method: 'post',
		data: { upload_id: uploadId, object_name: objectName, part_numbers: partNumbers },
	});
	return res.data.presigned_urls as Record<string, string>;
}

async function apiChunkUploadedParts(uploadId: string, objectName: string) {
	const res = await request({
		url: apiPrefix + 'chunk_upload/uploaded_parts/',
		method: 'post',
		data: { upload_id: uploadId, object_name: objectName },
	});
	return (res.data.parts || []) as { part_number: number; etag: string; size: number }[];
}

async function apiChunkComplete(params: {
	upload_id: string;
	object_name: string;
	parts: ChunkPart[];
	tool_id: number | string;
	file_name: string;
	file_size: number;
	file_md5: string;
}) {
	return request({
		url: apiPrefix + 'chunk_upload/complete/',
		method: 'post',
		data: params,
	});
}

async function apiChunkAbort(uploadId: string, objectName: string) {
	return request({
		url: apiPrefix + 'chunk_upload/abort/',
		method: 'post',
		data: { upload_id: uploadId, object_name: objectName },
	}).catch(() => {});
}

// ---- 单个分片上传（含重试） ----

async function uploadOnePart(
	url: string,
	blob: Blob,
	abortSignal?: AbortSignal,
	retries = MAX_RETRIES
): Promise<string> {
	for (let attempt = 0; ; attempt++) {
		if (abortSignal?.aborted) throw new UploadCancelledError();
		try {
			const resp = await fetch(url, { method: 'PUT', body: blob, signal: abortSignal });
			if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
			const etag = resp.headers.get('ETag') || '';
			return etag.replace(/"/g, '');
		} catch (err) {
			if (abortSignal?.aborted || (err instanceof DOMException && err.name === 'AbortError')) {
				throw new UploadCancelledError();
			}
			if (attempt >= retries) throw err;
			const delay = Math.min(1000 * 2 ** attempt, 8000);
			await new Promise((r) => setTimeout(r, delay));
		}
	}
}

async function cleanupChunkUpload(file: File, uploadId: string, objectName: string) {
	await apiChunkAbort(uploadId, objectName);
	clearUploadState(file);
}

// ---- 主编排函数 ----

/**
 * 分片上传单个文件到 MinIO 并在后端创建 ToolSoftwareFile 记录。
 * 支持断点续传（localStorage 缓存 + MinIO ListParts 双重校验）和自动重试。
 *
 * @param file        要上传的文件
 * @param toolId      所属 ToolSoftware 的 ID
 * @param onProgress  进度回调
 * @param concurrency 并发上传数（默认 3）
 * @param abortSignal 可选 AbortController.signal，用于外部取消
 */
export async function uploadFileChunked(
	file: File,
	toolId: number | string,
	onProgress?: (p: ChunkUploadProgress) => void,
	concurrency = 3,
	abortSignal?: AbortSignal
): Promise<{ id: number; file_url: string; file_name: string }> {
	const totalChunks = Math.ceil(file.size / CHUNK_SIZE);
	const fp = fileFingerprint(file);

	const emitProgress = (partial: Partial<ChunkUploadProgress>) => {
		onProgress?.({
			fileName: file.name,
			percent: 0,
			loaded: 0,
			total: file.size,
			status: 'uploading',
			...partial,
		});
	};

	let state: ChunkUploadState | null = loadUploadState(file);

	const throwIfCancelled = async () => {
		if (!abortSignal?.aborted) return;
		if (state) {
			await cleanupChunkUpload(file, state.uploadId, state.objectName);
		}
		emitProgress({ status: 'cancelled', message: '已取消' });
		throw new UploadCancelledError();
	};

	// 1) 尝试从缓存恢复
	let completedParts: ChunkPart[] = [];

	if (state) {
		try {
			await throwIfCancelled();
			const serverParts = await apiChunkUploadedParts(state.uploadId, state.objectName);
			await throwIfCancelled();
			completedParts = serverParts.map((p) => ({
				part_number: p.part_number,
				etag: p.etag,
			}));
		} catch {
			state = null;
		}
	}

	// 2) 如果没有可恢复状态，创建新任务
	if (!state) {
		if (abortSignal?.aborted) {
			emitProgress({ status: 'cancelled', message: '已取消' });
			throw new UploadCancelledError();
		}
		const ct = file.type || 'application/octet-stream';
		const init = await apiChunkInit(file.name, file.size, ct);
		state = {
			uploadId: init.upload_id,
			objectName: init.object_name,
			fileName: file.name,
			fileSize: file.size,
			fileFingerprint: fp,
			parts: [],
		};
		completedParts = [];
		saveUploadState(file, state);
		await throwIfCancelled();
	}

	const { uploadId, objectName } = state!;
	const completedSet = new Set(completedParts.map((p) => p.part_number));
	const allParts: ChunkPart[] = [...completedParts];
	let uploadedBytes = 0;
	for (const p of completedParts) {
		const start = (p.part_number - 1) * CHUNK_SIZE;
		uploadedBytes += Math.min(CHUNK_SIZE, file.size - start);
	}
	emitProgress({ percent: Math.round((uploadedBytes / file.size) * 100), loaded: uploadedBytes });

	// 3) 找出需要上传的分片
	const pendingPartNumbers: number[] = [];
	for (let i = 1; i <= totalChunks; i++) {
		if (!completedSet.has(i)) pendingPartNumbers.push(i);
	}

	// 4) 分批获取预签名 URL 并并发上传
	try {
		for (let batchStart = 0; batchStart < pendingPartNumbers.length; batchStart += PRESIGN_BATCH) {
			await throwIfCancelled();

			const batchPns = pendingPartNumbers.slice(batchStart, batchStart + PRESIGN_BATCH);
			const urls = await apiChunkPresign(uploadId, objectName, batchPns);
			await throwIfCancelled();

			const queue = [...batchPns];
			const workers = Array.from({ length: Math.min(concurrency, queue.length) }, async () => {
				while (queue.length > 0) {
					await throwIfCancelled();
					const pn = queue.shift()!;
					const start = (pn - 1) * CHUNK_SIZE;
					const end = Math.min(start + CHUNK_SIZE, file.size);
					const blob = file.slice(start, end);

					const etag = await uploadOnePart(urls[String(pn)], blob, abortSignal);
					const part: ChunkPart = { part_number: pn, etag };
					allParts.push(part);

					uploadedBytes += end - start;
					const pct = Math.round((uploadedBytes / file.size) * 100);
					emitProgress({ percent: pct, loaded: uploadedBytes });

					// 持久化进度
					state!.parts = [...allParts];
					saveUploadState(file, state!);
				}
			});
			await Promise.all(workers);
		}
	} catch (err) {
		if (isUploadCancelled(err) || abortSignal?.aborted) {
			await cleanupChunkUpload(file, uploadId, objectName);
			emitProgress({ status: 'cancelled', message: '已取消' });
			throw err instanceof UploadCancelledError ? err : new UploadCancelledError();
		}
		emitProgress({ status: 'error', message: String(err) });
		throw err;
	}

	await throwIfCancelled();

	// 5) 通知后端合并并创建 DB 记录
	const res = await apiChunkComplete({
		upload_id: uploadId,
		object_name: objectName,
		parts: allParts,
		tool_id: toolId,
		file_name: file.name,
		file_size: file.size,
		file_md5: '',
	});

	clearUploadState(file);
	emitProgress({ percent: 100, loaded: file.size, status: 'success' });

	return res.data as { id: number; file_url: string; file_name: string };
}

/**
 * 取消并清理一个正在进行的分片上传。
 */
export async function abortChunkedUpload(file: File) {
	const state = loadUploadState(file);
	if (state) {
		await apiChunkAbort(state.uploadId, state.objectName);
		clearUploadState(file);
	}
}
