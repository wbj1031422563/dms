import { pluginsAll } from '/@/views/plugins/index';

/**
 * @description 校验是否为租户模式。租户模式把域名替换成 域名 加端口
 */
export const getBaseURL = function (url: null | string = null, isHost: null | boolean = null) {
	let baseURL = import.meta.env.VITE_API_URL as any;
	// 如果需要host返回，时，返回地址前缀加http地址
	if (isHost && !baseURL.startsWith('http')) {
		baseURL = window.location.protocol + '//' + window.location.host + baseURL
	}
	let param = baseURL.split('/')[3] || '';
	// @ts-ignore
	if (pluginsAll && pluginsAll.indexOf('dvadmin3-tenants-web') !== -1 && (!param || baseURL.startsWith('/'))) {
		// 1.把127.0.0.1 替换成和前端一样域名
		// 2.把 ip 地址替换成和前端一样域名
		// 3.把 /api 或其他类似的替换成和前端一样域名
		// document.domain

		var host = baseURL.split('/')[2];
		if (host) {
			var port = baseURL.split(':')[2] || 80;
			if (port === 80 || port === 443) {
				host = document.domain;
			} else {
				host = document.domain + ':' + port;
			}
			baseURL = baseURL.split('/')[0] + '//' + baseURL.split('/')[1] + host + '/' + param;
		} else {
			baseURL = location.protocol + '//' + location.hostname + (location.port ? ':' : '') + location.port + baseURL;
		}
	}
	if (url) {
		const regex = /^(http|https):\/\//;
		if (regex.test(url)) {
			return url
		} else {
			// js判断是否是斜杠结尾
			return baseURL.replace(/\/$/, '') + '/' + url.replace(/^\//, '');
		}
	}
	if (!baseURL.endsWith('/')) {
		baseURL += '/';
	}
	return baseURL;
};

/** 本地 /media/ 路径：开发环境拼 API 主机，生产环境走站点根路径（Nginx /media） */
function resolveLocalMediaPath(mediaPath: string): string {
	const apiBase = String(import.meta.env.VITE_API_URL || '');
	if (apiBase.startsWith('http')) {
		return getBaseURL(mediaPath);
	}
	return mediaPath;
}

/** MinIO 对象键常见形态：/{bucket}/media/...，勿当作本站 /media/ 本地路径 */
function isExternalBucketMediaUrl(url: string): boolean {
	try {
		return /\/[^/]+\/media\//.test(new URL(url).pathname);
	} catch {
		return false;
	}
}

function getApiOrigin(): string | null {
	const apiBase = String(import.meta.env.VITE_API_URL || '');
	if (!apiBase.startsWith('http')) return null;
	try {
		return new URL(getBaseURL()).origin;
	} catch {
		return null;
	}
}

/**
 * 媒体资源访问 URL（封面、自定义图标、富文本插图等）
 * - /media/... 本地文件
 * - http(s)://... MinIO / OSS 等（原样返回；同域遗留绝对地址会尝试提取 /media/ 段）
 * - 其他相对路径走 getBaseURL
 */
export function getMediaURL(url: string | null | undefined): string {
	const s = (url ?? '').trim();
	if (!s) return '';
	if (/^(https?):\/\//i.test(s)) {
		if (isExternalBucketMediaUrl(s)) {
			return s;
		}
		try {
			const apiOrigin = getApiOrigin();
			if (apiOrigin && new URL(s).origin !== apiOrigin) {
				return s;
			}
		} catch {
			return s;
		}
		const mediaIdx = s.indexOf('/media/');
		if (mediaIdx >= 0) {
			return resolveLocalMediaPath(s.slice(mediaIdx));
		}
		return s;
	}
	if (s.startsWith('/media/') || s.startsWith('media/')) {
		return resolveLocalMediaPath(s.startsWith('/') ? s : `/${s}`);
	}
	return getBaseURL(s);
}

export const getWsBaseURL = function () {
	let baseURL = import.meta.env.VITE_API_URL as any;
	let param = baseURL.split('/')[3] || '';
	// @ts-ignore
	if (pluginsAll && pluginsAll.indexOf('dvadmin3-tenants-web') !== -1 && (!param || baseURL.startsWith('/'))) {
		// 1.把127.0.0.1 替换成和前端一样域名
		// 2.把 ip 地址替换成和前端一样域名
		// 3.把 /api 或其他类似的替换成和前端一样域名
		// document.domain
		var host = baseURL.split('/')[2];
		if (host) {
			var port = baseURL.split(':')[2] || 80;
			if (port === 80 || port === 443) {
				host = document.domain;
			} else {
				host = document.domain + ':' + port;
			}
			baseURL = baseURL.split('/')[0] + '//' + baseURL.split('/')[1] + host + '/' + param;
		} else {
			baseURL = location.protocol + '//' + location.hostname + (location.port ? ':' : '') + location.port + baseURL;
		}
	} else if (param !== '' || baseURL.startsWith('/')) {
		baseURL = (location.protocol === 'https:' ? 'wss://' : 'ws://') + location.hostname + (location.port ? ':' : '') + location.port + baseURL;
	}
	if (!baseURL.endsWith('/')) {
		baseURL += '/';
	}
	if (baseURL.startsWith('http')) {
		// https 也默认会被替换成 wss
		baseURL = baseURL.replace('http', 'ws');
	}
	return baseURL;
};
