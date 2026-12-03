import type { Router } from 'vue-router';
import type { PortalAppLink } from '/@/types/portalWidget';
import { createPortalLaunchContext } from '/@/utils/launchContext';

/**
 * 统一应用启动策略。
 *
 * - internal + sso：仅已验证应用走 DMS 内部 SSO，后端解析落地地址；
 * - iam + sso：走竹云浏览器换票中转页；
 * - 其它已发布入口：按登记的普通链接打开；
 * - building：保持不可点击。
 */
export function launchPortalApp(app: PortalAppLink, router: Router): boolean {
	if (isPortalAppUnavailable(app)) return false;

	if (app.access_mode === 'internal' && app.release_state === 'sso') {
		const targetId = String(app.iam_target_system_id || '').trim();
		const target = targetId.startsWith('internal:') ? targetId.slice('internal:'.length).trim() : targetId;
		if (!target) return false;
		const launchContext = createPortalLaunchContext(target, router.currentRoute.value.fullPath || '/home');
		router.push({
			path: '/internal-jump',
			query: { target, name: app.name || '目标系统', launch_context: JSON.stringify(launchContext) },
		}).catch(() => {});
		return true;
	}

	const url = String(app.url || '').trim();
	if (!/^https?:\/\//i.test(url)) return false;
	if (app.access_mode === 'iam' && app.release_state === 'sso') {
		router.push({ path: '/sso-jump', query: { target: url, name: app.name || '目标系统' } }).catch(() => {});
		return true;
	}

	window.open(url, '_blank', 'noopener,noreferrer');
	return true;
}

export function isPortalAppUnavailable(app: PortalAppLink): boolean {
	return app.release_state === 'building'
		|| (app.release_state === 'sso' && app.verification_status !== 'verified');
}
