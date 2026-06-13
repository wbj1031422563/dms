import { ElLoading, ElMessage } from 'element-plus';
import type { LoadingInstance } from 'element-plus/es/components/loading/src/types';
import { request } from '/@/utils/service';
import { getMediaURL } from '/@/utils/baseUrl';
import { Session } from '/@/utils/storage';

/** 正文图片单文件上限 */
export const EDITOR_IMAGE_MAX_BYTES = 30 * 1024 * 1024;
/** 正文视频单文件上限 */
export const EDITOR_VIDEO_MAX_BYTES = 200 * 1024 * 1024;

const VIDEO_EXT_RE = /\.(mp4|webm|mov|avi|mkv|m4v|mpeg|mpg)$/i;
/** 超过该大小显示上传进度（图片）；视频一律显示 */
const IMAGE_PROGRESS_MIN_BYTES = 512 * 1024;

function isVideoFile(file: File): boolean {
	return (file.type || '').startsWith('video/') || VIDEO_EXT_RE.test(file.name || '');
}

function formatUploadSize(bytes: number): string {
	if (!bytes || bytes < 0) return '0 B';
	if (bytes < 1024) return `${bytes} B`;
	if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
	if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
	return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

function shouldShowUploadProgress(file: File): boolean {
	return isVideoFile(file) || file.size >= IMAGE_PROGRESS_MIN_BYTES;
}

/** 超出上限时提示并返回 false */
function validateEditorUploadSize(file: File): boolean {
	const isVideo = isVideoFile(file);
	const maxBytes = isVideo ? EDITOR_VIDEO_MAX_BYTES : EDITOR_IMAGE_MAX_BYTES;
	if (file.size <= maxBytes) return true;
	const limitMb = maxBytes / (1024 * 1024);
	const currentMb = (file.size / (1024 * 1024)).toFixed(1);
	const kind = isVideo ? '视频' : '图片';
	ElMessage.error(`${kind}大小不能超过 ${limitMb}MB（当前约 ${currentMb}MB）`);
	return false;
}

/** 通知 / 资讯快报 / 党委宣传：wangEditor 正文图片、视频上传 */
export type EditorMediaUploadContext = {
	uploadUrl: string;
	/** formData 中的实体 id 字段名，如 notice_id */
	entityIdField: string;
	/** 响应 data 里返回的实体 id 字段名 */
	createdEntityIdKey: string;
	getEntityId: () => number | null;
	onEntityCreated: (id: number) => void;
};

function ensureAuthToken(): string | null {
	const token = Session.get('token');
	if (!token) {
		ElMessage.error('登录已失效，请重新登录后再上传');
		return null;
	}
	return token;
}

function openUploadProgress(file: File): LoadingInstance | null {
	if (!shouldShowUploadProgress(file)) return null;
	const kind = isVideoFile(file) ? '视频' : '图片';
	const totalLabel = formatUploadSize(file.size);
	const hint = isVideoFile(file) ? '，大文件请耐心等待，请勿关闭本页' : '';
	return ElLoading.service({
		lock: true,
		background: 'rgba(0, 0, 0, 0.5)',
		text: `${kind}上传中 0%（0 B / ${totalLabel}）${hint}`,
	});
}

function updateUploadProgress(
	loading: LoadingInstance | null,
	file: File,
	percent: number,
	loaded: number,
	total: number
) {
	if (!loading) return;
	const kind = isVideoFile(file) ? '视频' : '图片';
	const hint = isVideoFile(file) ? '，请勿关闭本页' : '';
	const text = `${kind}上传中 ${percent}%（${formatUploadSize(loaded)} / ${formatUploadSize(total || file.size)}）${hint}`;
	if (typeof loading.setText === 'function') {
		loading.setText(text);
	}
}

async function uploadEditorMedia(file: File, ctx: EditorMediaUploadContext): Promise<string | null> {
	if (!validateEditorUploadSize(file)) {
		return null;
	}
	if (!ensureAuthToken()) {
		return null;
	}

	const loading = openUploadProgress(file);
	const isVideo = isVideoFile(file);

	try {
		const data = new FormData();
		data.append('file', file);
		const currentId = ctx.getEntityId();
		if (currentId) {
			data.append(ctx.entityIdField, String(currentId));
		}

		const res: any = await request({
			url: ctx.uploadUrl,
			method: 'post',
			timeout: isVideo ? 300000 : 60000,
			data,
			onUploadProgress: (event: ProgressEvent) => {
				const total = event.total || file.size || 0;
				const loaded = event.loaded || 0;
				let percent = total > 0 ? Math.round((loaded / total) * 100) : 0;
				if (percent >= 100) percent = 99;
				updateUploadProgress(loading, file, percent, loaded, total);
			},
		});

		updateUploadProgress(loading, file, 100, file.size, file.size);

		const createdId = Number(res?.data?.[ctx.createdEntityIdKey] || 0);
		if (!currentId && createdId > 0) {
			ctx.onEntityCreated(createdId);
			ElMessage.success('已自动创建草稿');
		}
		const raw = res?.data?.url;
		if (!raw) {
			ElMessage.error('上传失败：未返回文件地址');
			return null;
		}
		return getMediaURL(raw);
	} finally {
		loading?.close();
	}
}

/** wangEditor 内置上传会走独立 XHR，需带上与业务接口一致的 JWT */
function buildWangUploadAuthHeaders(): Record<string, string> {
	const token = Session.get('token');
	return token ? { Authorization: `JWT ${token}` } : {};
}

function pickVideoFile(): Promise<File | null> {
	return new Promise((resolve) => {
		const input = document.createElement('input');
		input.type = 'file';
		input.accept = 'video/*';
		input.style.display = 'none';
		input.onchange = () => {
			const file = input.files?.[0] ?? null;
			input.remove();
			resolve(file);
		};
		input.oncancel = () => {
			input.remove();
			resolve(null);
		};
		document.body.appendChild(input);
		input.click();
	});
}

export function buildEditorMediaMenuConf(ctx: EditorMediaUploadContext): Record<string, unknown> {
	const uploadVideoBase: Record<string, unknown> = {
		maxFileSize: EDITOR_VIDEO_MAX_BYTES,
		allowedFileTypes: ['video/*'],
		headers: buildWangUploadAuthHeaders(),
		async customBrowseAndUpload(insertFn: (url: string, poster?: string) => void) {
			const file = await pickVideoFile();
			if (!file) return;
			if (!validateEditorUploadSize(file)) return;
			try {
				const url = await uploadEditorMedia(file, ctx);
				if (url) {
					insertFn(url, '');
					ElMessage.success({
						message: '视频已插入，保存后生效。请使用 H.264 编码的 MP4（单文件 ≤200MB）。',
						duration: 5000,
					});
				}
			} catch {
				ElMessage.error('视频上传失败，请检查网络或文件大小后重试');
			}
		},
	};

	return {
		uploadImage: {
			maxFileSize: EDITOR_IMAGE_MAX_BYTES,
			allowedFileTypes: ['image/*'],
			headers: buildWangUploadAuthHeaders(),
			async customUpload(file: File, insertFn: (url: string, alt: string, href: string) => void) {
				if (!validateEditorUploadSize(file)) return;
				try {
					const url = await uploadEditorMedia(file, ctx);
					if (url) {
						insertFn(url, file.name || 'image', url);
						ElMessage.success('图片已插入');
					}
				} catch {
					ElMessage.error('图片上传失败');
				}
			},
		},
		uploadVideo: uploadVideoBase,
	};
}
