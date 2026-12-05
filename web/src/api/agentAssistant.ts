import { request } from '/@/utils/service';
import { getBaseURL } from '/@/utils/baseUrl';
import { Session } from '/@/utils/storage';
import type { AgentRun, AgentRunEvent } from '/@/api/agentRuntime';

export interface AssistantCard {
	kind: 'task' | 'app' | 'bulletin' | 'source' | 'draft' | 'probe' | 'supply' | 'requisition' | 'navigation' | 'navigation_suggestion' | 'page_capability' | 'page_control' | 'page_data' | 'process_action' | 'process_action_execution' | 'mcp_result' | 'subsystem_api_result' | 'knowledge_source' | 'knowledge_dataset' | 'knowledge_chat' | 'knowledge_document' | 'gallery_album' | 'gallery_image';
	[key: string]: any;
}

export interface AssistantPageContext {
	path: string;
	title?: string;
	text?: string;
	interactive?: Array<{ key?: string; index?: number; role?: string; name?: string; type?: string; disabled?: boolean }>;
	tables?: Array<{ key?: string; headers?: string[]; rows?: string[][] }>;
}

export interface AssistantCapabilityProbe {
	mode: 'dry_run' | string;
	query?: string;
	summary: { total: number; available: number; guarded: number; planned: number; blocked: number; layers?: Record<string, number> };
	layers: Array<{ code: string; label: string; description: string; capability_count: number }>;
	capabilities: Array<{
		code: string;
		layer: string;
		layer_label: string;
		name: string;
		status: string;
		status_label: string;
		risk_level: string;
		interface: string;
		source: string;
		description: string;
		next_step: string;
		[key: string]: any;
	}>;
	trace: Array<{ step: string; label: string; status: string; detail: string }>;
	simulation: { status: string; tools_called: number; writes: number; external_requests: number; memory_writes: number; notes: string[] };
}

export interface AssistantDraftPreview {
	status: string;
	applicant?: { id: number; name: string };
	dept?: { id: number; name: string } | null;
	purpose?: string;
	lines?: Array<{ supply_id: number; name: string; spec: string; qty: number; unit: string }>;
	missing?: string[];
	[key: string]: any;
}

export interface AssistantActionPlanStep {
	id: string;
	label: string;
	mode: string;
}

export interface AssistantActionPlan {
	action_code: string;
	title: string;
	risk_level: string;
	requires_confirmation: boolean;
	input_schema?: Record<string, any>;
	write_operations?: string[];
	needs_clarification?: boolean;
	steps: AssistantActionPlanStep[];
}

export interface AssistantRunResult extends AgentRun {
	result: {
		answer?: string;
		intent?: string;
		cards?: AssistantCard[];
		action_plan?: AssistantActionPlan;
		draft_preview?: AssistantDraftPreview;
		capability_probe?: AssistantCapabilityProbe;
		draft?: { id: number; requisition_no: string; status: string; target?: { path: string; query?: Record<string, unknown> } };
		submission?: {
			id: number;
			requisition_no: string;
			status: number | string;
			status_label: string;
			stock_deducted?: boolean;
			target?: { path: string; query?: Record<string, unknown> };
		};
		[key: string]: any;
	};
}

export class AgentRunStalledError extends Error {
	code = 'AGENT_RUN_STALLED';

	constructor(message = '后台运行长时间没有收到事件。') {
		super(message);
		this.name = 'AgentRunStalledError';
	}
}

export function sendAssistantMessage(data: {
	message: string;
	session_id?: string;
	request_id?: string;
	deadline_seconds?: number;
	background?: boolean;
	notifyError?: boolean;
	knowledge_scope?: { dataset_id?: string; dataset_name?: string; document_id?: string; document_name?: string; chat_id?: string; chat_name?: string } | null;
	page_context?: AssistantPageContext | null;
}) {
	const { notifyError, ...payload } = data;
	return request<{ data: AssistantRunResult }>({ url: '/api/agent-runtime/assistant/', method: 'post', data: payload, notifyError });
}

export async function streamAgentRunEvents(
	runId: string,
	afterSeq: number,
	onEvent: (event: AgentRunEvent) => void | Promise<void>,
	signal?: AbortSignal,
	options: { idleTimeoutMs?: number } = {},
) {
	const token = Session.get('token');
	let nextSeq = afterSeq;
	let terminal = false;
	const idleTimeoutMs = Math.max(3000, Number(options.idleTimeoutMs || 8000));
	let lastProgressAt = Date.now();
	let retryDelayMs = 350;

	const waitForRetry = (delayMs = retryDelayMs) => new Promise<void>((resolve, reject) => {
		if (signal?.aborted) {
			reject(new DOMException('The operation was aborted.', 'AbortError'));
			return;
		}
		const timer = window.setTimeout(() => {
			signal?.removeEventListener('abort', abort);
			resolve();
		}, delayMs);
		const abort = () => {
			window.clearTimeout(timer);
			signal?.removeEventListener('abort', abort);
			reject(new DOMException('The operation was aborted.', 'AbortError'));
		};
		signal?.addEventListener('abort', abort, { once: true });
	});

	const consume = async (block: string) => {
		// Some proxies prepend a UTF-8 BOM or indent SSE fields. Normalize the
		// field prefix so a valid terminal event cannot be silently discarded.
		const lines = block.replace(/^\uFEFF/, '').split(/\r?\n/);
		const dataLines: string[] = [];
		for (const rawLine of lines) {
			const line = rawLine.trimStart();
			if (line.startsWith('data:')) dataLines.push(line.slice(5).trimStart());
			if (line.startsWith('id:')) {
				const parsed = Number(line.slice(3).trim());
				if (Number.isFinite(parsed)) nextSeq = Math.max(nextSeq, parsed);
			}
		}
		if (!dataLines.length) return;
		const event = JSON.parse(dataLines.join('\n')) as AgentRunEvent;
		if (typeof event.seq === 'number') nextSeq = Math.max(nextSeq, event.seq);
		await onEvent(event);
		if (event.event_type === 'run.completed' || event.event_type === 'run.interrupted' || event.event_type === 'run.failed') {
			terminal = true;
		}
		if (event.event_type === 'run.snapshot' && ['completed', 'interrupted', 'failed'].includes(String(event.payload?.run?.status || ''))) {
			terminal = true;
		}
		// A non-terminal snapshot is only a polling heartbeat.  It must not
		// keep an orphaned queued run alive forever when no worker consumes it.
		if (event.event_type !== 'run.snapshot' || terminal) {
			lastProgressAt = Date.now();
			retryDelayMs = 350;
		}
	};

	while (!terminal) {
		const url = getBaseURL(`/api/agent-runtime/runs/${runId}/events/?stream=1&after_seq=${nextSeq}&limit=200`);
		const response = await fetch(url, {
			signal,
			headers: {
				Accept: 'text/event-stream',
				...(nextSeq > 0 ? { 'Last-Event-ID': String(nextSeq) } : {}),
				...(token ? { Authorization: `JWT ${token}` } : {}),
			},
		});
		if (!response.ok) throw new Error(`流式事件连接失败（${response.status}）`);
		if (!response.body) throw new Error('浏览器不支持流式响应');

		const reader = response.body.getReader();
		const decoder = new TextDecoder();
		let buffer = '';
		const readWithIdleTimeout = async () => {
			const remaining = Math.max(1000, idleTimeoutMs - (Date.now() - lastProgressAt));
			let timer: number | undefined;
			try {
				return await Promise.race([
					reader.read(),
					new Promise<never>((_, reject) => {
						timer = window.setTimeout(() => {
							void reader.cancel().catch(() => {});
							reject(new AgentRunStalledError(`后台运行超过 ${Math.round(idleTimeoutMs / 1000)} 秒没有收到事件。`));
						}, remaining);
					}),
				]);
			} finally {
				if (timer !== undefined) window.clearTimeout(timer);
			}
		};
		try {
			while (true) {
				const chunk = await readWithIdleTimeout();
				if (chunk.done) break;
				buffer += decoder.decode(chunk.value, { stream: true });
				const blocks = buffer.split(/\r?\n\r?\n/);
				buffer = blocks.pop() || '';
				for (const block of blocks) {
					await consume(block);
					if (terminal) break;
				}
				if (terminal) break;
			}
			if (!terminal) {
				buffer += decoder.decode();
				if (buffer.trim()) await consume(buffer);
			}
		} finally {
			reader.releaseLock();
		}
		// If the SSE transport was interrupted after the backend committed the
		// run, recover the terminal state through the ordinary authenticated API.
		// This prevents the assistant from staying in "处理中" forever when a
		// reverse proxy buffers or drops the final SSE frame.
		if (!terminal) {
			try {
				const snapshot = (await getAssistantRun(runId)).data;
				if (['completed', 'interrupted', 'failed'].includes(String(snapshot.status))) {
					await onEvent({
						schema_version: '1.0',
						event_id: `${runId}:snapshot:${snapshot.status}`,
						run_id: runId,
						seq: nextSeq,
						event_type: 'run.snapshot',
						status: snapshot.status,
						occurred_at: snapshot.completed_at,
						payload: { run: snapshot },
					});
					terminal = true;
				} else {
					const deadlineAt = snapshot.deadline_at ? Date.parse(snapshot.deadline_at) : NaN;
					const deadlineReached = Number.isFinite(deadlineAt) && deadlineAt <= Date.now();
					if (snapshot.is_stale || deadlineReached) {
						throw new AgentRunStalledError(deadlineReached ? '后台运行已超过截止时间。' : '后台运行已失去心跳或执行租约。');
					}
					// A healthy active snapshot is proof that the worker is still
					// alive even when the upstream provider has not emitted a delta.
					// Refresh the idle window and back off polling to avoid a request
					// storm during long model or knowledge-base calls.
					lastProgressAt = Date.now();
					retryDelayMs = Math.min(Math.round(retryDelayMs * 1.5), 2000);
				}
			} catch (error) {
				// Keep the SSE retry path alive for transient API failures. A
				// deliberate AgentRunStalledError must reach the caller so the
				// existing recovery/fallback path can take over.
				if (error instanceof AgentRunStalledError) throw error;
			}
		}
		if (!terminal && Date.now() - lastProgressAt >= idleTimeoutMs) {
			throw new AgentRunStalledError(`后台运行超过 ${Math.round(idleTimeoutMs / 1000)} 秒没有收到事件。`);
		}
		if (!terminal) await waitForRetry();
	}
	return { nextSeq };
}

export function getAssistantRun(runId: string) {
	return request<{ data: AssistantRunResult }>({ url: `/api/agent-runtime/runs/${runId}/`, method: 'get' });
}

export { cancelAgentRun, heartbeatAgentRun } from '/@/api/agentRuntime';
