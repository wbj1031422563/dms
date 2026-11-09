export interface PortalLaunchContext {
	source: 'dms-portal';
	target: string;
	scene: string;
	return_url: string;
	correlation_id: string;
}

function correlationId() {
	if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') return crypto.randomUUID();
	return `portal-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function safeReturnUrl(value: string) {
	return value.startsWith('/') && !value.startsWith('//') ? value : '/home';
}

/** 只生成非敏感跳转上下文；票据由后端 Adapter 负责签发，不进入该对象。 */
export function createPortalLaunchContext(target: string, returnUrl = '/home', scene = 'portal-app'): PortalLaunchContext {
	return {
		source: 'dms-portal',
		target: String(target || '').trim(),
		scene: String(scene || 'portal-app').trim() || 'portal-app',
		return_url: safeReturnUrl(String(returnUrl || '/home')),
		correlation_id: correlationId(),
	};
}

export function parsePortalLaunchContext(raw: unknown): Record<string, unknown> | undefined {
	if (typeof raw !== 'string' || !raw.trim()) return undefined;
	try {
		const parsed = JSON.parse(raw);
		return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : undefined;
	} catch {
		return undefined;
	}
}
