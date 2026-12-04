import { request } from '/@/utils/service';

export type PortalTelemetryEvent =
	| 'home_request'
	| 'widget_first_load'
	| 'widget_error'
	| 'widget_retry';

export type PortalTelemetryPayload = {
	event: PortalTelemetryEvent;
	page_code: string;
	widget_id?: string | number;
	widget_type?: string;
	duration_ms: number;
	failure_type?: 'network' | 'timeout' | 'runtime' | 'http' | 'unknown';
	retry_count?: number;
	preview?: boolean;
	status?: 'success' | 'failure';
};

const recentEvents = new Map<string, number>();
// 首页指标按一次页面会话采集，不能因为 Widget 重挂载就每 5 秒重复上报。
// 手动重试仍保留较短的节流窗口，便于观察实际重试行为。
const TELEMETRY_DEDUPE_MS = 60000;

function boundedInteger(value: number, max: number) {
	if (!Number.isFinite(value)) return 0;
	return Math.max(0, Math.min(Math.round(value), max));
}

/**
 * 统一上报门户低敏运行时指标。
 * 上报失败不影响首页和 Widget 的正常交互，也不把异常对象、业务数据带到服务端。
 */
export function reportPortalTelemetry(payload: PortalTelemetryPayload) {
	if (payload.page_code !== 'home' && payload.page_code !== 'home__draft') return;
	const eventKey = [payload.event, payload.page_code, payload.widget_id ?? '', payload.widget_type ?? ''].join(':');
	const now = Date.now();
	const dedupeMs = payload.event === 'widget_retry' ? 1000 : TELEMETRY_DEDUPE_MS;
	const previous = recentEvents.get(eventKey);
	if (previous != null && now - previous < dedupeMs) return;
	recentEvents.set(eventKey, now);
	const data: Record<string, unknown> = {
		event: payload.event,
		page_code: payload.page_code,
		duration_ms: boundedInteger(payload.duration_ms, 120000),
		status: payload.status || 'success',
		preview: Boolean(payload.preview),
	};
	if (payload.widget_id !== undefined) data.widget_id = String(payload.widget_id).slice(0, 80);
	if (payload.widget_type) data.widget_type = payload.widget_type.slice(0, 80);
	if (payload.failure_type) data.failure_type = payload.failure_type;
	if (payload.retry_count !== undefined) data.retry_count = boundedInteger(payload.retry_count, 10);

	void request({
		url: '/api/portal/telemetry/',
		method: 'post',
		data,
		timeout: 3000,
	}).catch(() => undefined);
}
