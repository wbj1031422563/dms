import { request } from '/@/utils/service';

export type AgentRunStatus = 'queued' | 'running' | 'completed' | 'interrupted' | 'failed';

export interface AgentRun {
	run_id: string;
	session_id: string | null;
	scene: string;
	title: string;
	status: AgentRunStatus;
	route: { code: string; version: string };
	provider: string;
	request_id: string;
	trace_id: string;
	attempt: number;
	started_at: string | null;
	completed_at: string | null;
	deadline_at: string | null;
	last_heartbeat_at: string | null;
	termination_reason: string;
	error_code: string;
	result: Record<string, unknown>;
	owner?: { id: number; name: string; username?: string };
	is_overdue?: boolean;
	is_stale?: boolean;
}

export interface AgentRunEvent {
	schema_version: string;
	event_id: string;
	run_id: string;
	seq: number;
	event_type: string;
	status: AgentRunStatus;
	occurred_at: string | null;
	payload: Record<string, unknown>;
}

export interface AgentActionExecution {
	execution_id: string;
	action_code: string;
	owner?: { id: number; name: string } | null;
	executor_type: string;
	risk_level: string;
	status: 'queued' | 'running' | 'completed' | 'interrupted' | 'failed' | string;
	idempotency_key: string;
	input: Record<string, unknown>;
	output: Record<string, unknown>;
	error_code: string;
	error_message: string;
	dry_run: boolean;
	trace_id: string;
	run_id: string;
	reused: boolean;
	started_at: string | null;
	completed_at: string | null;
}

export interface AgentTraceAuditItem {
	kind: 'agent_run' | 'action_execution' | 'mcp_invocation' | 'subsystem_invocation' | string;
	id: string;
	status: string;
	timestamp: string;
	label: string;
	run_id: string;
	request_id: string;
	detail: Record<string, unknown>;
}

export interface AgentTraceAudit {
	trace_id: string;
	items: AgentTraceAuditItem[];
	summary: { total: number; by_kind: Record<string, number>; by_status: Record<string, number> };
	sources: { runs: number; actions: number; mcp: number; subsystem: number };
	limit: number;
}

export interface OllamaProbe {
	provider: 'ollama';
	enabled: boolean;
	base_url: string;
	status: 'healthy' | 'unavailable';
	version?: string;
	models?: string[];
	selected_chat_model?: string;
	selection?: string;
	native_tool_calling?: boolean;
	configured_models?: { chat: string; planner: string; embedding: string };
	planner?: {
		enabled: boolean;
		mode: string;
		provider: string;
		model: string;
		base_url: string;
		fallback: string;
		supported_providers: string[];
		execution_mode?: 'strict' | 'experimental' | string;
	tool_allowlist?: Array<{ code: string; skill: string; risk_level: string; executor_type: string; action_code: string; description: string }>;
	};
	error?: { code: string; message: string };
}

export interface PlannerStatus {
	enabled: boolean;
	mode: string;
	provider: string;
	model: string;
	base_url: string;
	fallback: string;
	supported_providers: string[];
	execution_mode?: 'strict' | 'experimental' | string;
	tool_allowlist?: Array<{ code: string; skill: string; risk_level: string; executor_type: string; action_code: string; description: string }>;
}

export interface AssistantRoute {
	code: string;
	intent: string;
	title: string;
	description: string;
	risk_level: 'readonly' | 'confirm' | 'write';
	executor_type: string;
	tool_code: string;
	action_code: string;
	route_code: string;
	source: string;
	aliases: string[];
	target: Record<string, unknown>;
	input_schema: Record<string, unknown>;
	model_discoverable: boolean;
	enabled: boolean;
	health_status: string;
	health_reason: string;
}

export interface AssistantRouteCatalog {
	query: string;
	total: number;
	routes: AssistantRoute[];
	summary: { total: number; builtin: number; process_action: number; mcp: number; portal_menu: number; visible_after_query: number; health?: Record<string, number> };
	policy: Record<string, unknown>;
}

export type AgentDiagnosticStatus = 'healthy' | 'warning' | 'error' | 'info' | 'disabled' | string;

export interface AgentDiagnosticCheck {
	key: string;
	label: string;
	status: AgentDiagnosticStatus;
	detail: string;
	metrics: Record<string, unknown>;
}

export interface AgentRuntimeDiagnostics {
	status: AgentDiagnosticStatus;
	checked_at: string;
	checks: AgentDiagnosticCheck[];
	summary: Record<string, number>;
	policy: { remote_probe_on_load: boolean; write_actions_in_diagnostics: boolean };
}

export interface AgentRuntimeMaintenanceAudit {
	id: number;
	operation: string;
	status: string;
	dry_run: boolean;
	summary: Record<string, unknown>;
	error_code: string;
	error_message: string;
	started_at: string | null;
	completed_at: string | null;
	created_at: string | null;
	operator: { id: number | null; name: string; username: string };
}

export interface AgentRuntimeRecoveryPreview {
	checked_at: string;
	thresholds: { agent_runtime_stale_seconds: number; invocation_stale_seconds: number };
	candidates: { agent_runs: number; mcp_invocations: number; subsystem_api_invocations: number };
	total: number;
}

export interface AgentRuntimeRecovery {
	preview: AgentRuntimeRecoveryPreview;
	audits: AgentRuntimeMaintenanceAudit[];
	policy: { requires_confirmation: boolean; confirmation_phrase: string; remote_probe: boolean };
}

export function createAgentRun(data: {
	scene: string;
	title?: string;
	session_id?: string;
	route_code?: string;
	route_version?: string;
	provider?: string;
	request_id?: string;
	deadline_seconds?: number;
}) {
	return request<{ data: AgentRun }>({ url: '/api/agent-runtime/runs/', method: 'post', data });
}

export function getAgentRun(runId: string) {
	return request<{ data: AgentRun }>({ url: `/api/agent-runtime/runs/${runId}/`, method: 'get' });
}

export function getAgentRunMonitor(params: { status?: string; scene?: string; trace_id?: string; limit?: number; notifyError?: boolean } = {}) {
	const { notifyError = true, ...query } = params;
	return request<{ data: { total: number; items: AgentRun[]; summary: { total: number; active: number; failed: number; overdue: number; stale: number; stale_seconds: number; by_status: Record<string, number> }; query: { status: string; scene: string; trace_id: string; limit: number } } }>({
		url: '/api/agent-runtime/runs/monitor/',
		method: 'get',
		params: query,
		notifyError,
	});
}

export function cancelAgentRunAsAdmin(runId: string, reason = 'admin_cancelled') {
	return request<{ data: AgentRun }>({
		url: `/api/agent-runtime/runs/${runId}/admin-cancel/`,
		method: 'post',
		data: { reason },
	});
}

export function getAgentRunEventsAsAdmin(runId: string, afterSeq = 0, limit = 500) {
	return request<{ data: { run: AgentRun; run_id: string; events: AgentRunEvent[]; next_seq: number; terminal: boolean } }>({
		url: `/api/agent-runtime/runs/${runId}/admin-events/`,
		method: 'get',
		params: { after_seq: afterSeq, limit },
	});
}

export function getAgentTraceAudit(traceId: string, limit = 200) {
	return request<{ data: AgentTraceAudit }>({
		url: `/api/agent-runtime/audit-traces/${encodeURIComponent(traceId)}/`,
		method: 'get',
		params: { limit },
	});
}

export function startAgentRun(runId: string) {
	return request<{ data: AgentRun }>({ url: `/api/agent-runtime/runs/${runId}/start/`, method: 'post', data: {} });
}

export function cancelAgentRun(runId: string, reason = 'user_cancelled') {
	return request<{ data: AgentRun }>({ url: `/api/agent-runtime/runs/${runId}/cancel/`, method: 'post', data: { reason } });
}

export function getAgentRunEvents(runId: string, afterSeq = 0, limit = 200) {
	return request<{ data: { run_id: string; events: AgentRunEvent[]; next_seq: number; terminal: boolean } }>({
		url: `/api/agent-runtime/runs/${runId}/events/`,
		method: 'get',
		params: { after_seq: afterSeq, limit },
	});
}

export function heartbeatAgentRun(runId: string, leaseSeconds = 60) {
	return request<{ data: AgentRun }>({
		url: `/api/agent-runtime/runs/${runId}/heartbeat/`,
		method: 'post',
		data: { lease_seconds: leaseSeconds },
	});
}

export function executeAgentAction(data: {
	action_code: string;
	input?: Record<string, unknown>;
	confirmation_phrase?: string;
	confirmed?: boolean;
	idempotency_key?: string;
	dry_run?: boolean;
}) {
	return request<{
		data: {
			status: string;
			action?: Record<string, unknown>;
			execution?: AgentActionExecution;
			input?: Record<string, unknown>;
			requires_confirmation?: boolean;
			confirmation_policy?: Record<string, unknown>;
			dry_run?: boolean;
		};
	}>({ url: '/api/agent-runtime/actions/execute/', method: 'post', data });
}

export function getAgentActionExecution(executionId: string) {
	return request<{ data: AgentActionExecution }>({ url: `/api/agent-runtime/action-executions/${executionId}/`, method: 'get' });
}

export function getAgentActionExecutions(params?: { status?: string; action_code?: string; trace_id?: string; limit?: number }) {
	return request<{ data: { total: number; items: AgentActionExecution[] } }>({ url: '/api/agent-runtime/action-executions/', method: 'get', params });
}

export function retryAgentActionExecution(executionId: string, data: { idempotency_key: string; confirmation_phrase?: string; confirmed?: boolean }) {
	return request<{ data: { status: string; action?: Record<string, unknown>; execution?: AgentActionExecution } }>({
		url: `/api/agent-runtime/action-executions/${executionId}/retry/`,
		method: 'post',
		data,
	});
}

export function getOllamaProbe() {
	return request<{ data: OllamaProbe }>({ url: '/api/agent-runtime/ollama/', method: 'get' });
}

export function testOllamaToolCall(prompt = '查询我的待办') {
	return request<{ data: { model: string; selection: string; tool_call: Record<string, unknown> | null; content: string } }>({
		url: '/api/agent-runtime/ollama/',
		method: 'post',
		data: { prompt },
	});
}

export function getPlannerStatus() {
	return request<{ data: PlannerStatus }>({ url: '/api/agent-runtime/planner/', method: 'get' });
}

export function testPlannerIntent(message = '查询我的待办') {
	return request<{ data: Record<string, unknown> }>({ url: '/api/agent-runtime/planner/', method: 'post', data: { message } });
}

export function getAssistantRouteCatalog(params: { query?: string; limit?: number; notifyError?: boolean } = {}) {
	const { notifyError = true, ...query } = params;
	return request<{ data: AssistantRouteCatalog }>({ url: '/api/agent-runtime/routes/', method: 'get', params: query, notifyError });
}

export function getAgentRuntimeDiagnostics(params: { notifyError?: boolean } = {}) {
	const { notifyError = true } = params;
	return request<{ data: AgentRuntimeDiagnostics }>({ url: '/api/agent-runtime/diagnostics/', method: 'get', notifyError });
}

export function getAgentRuntimeRecovery(params: { notifyError?: boolean } = {}) {
	const { notifyError = true } = params;
	return request<{ data: AgentRuntimeRecovery }>({ url: '/api/agent-runtime/recovery/', method: 'get', notifyError });
}

export function executeAgentRuntimeRecovery(data: { confirmed: boolean; confirmation_phrase: string }) {
	return request<{ data: { audit: AgentRuntimeMaintenanceAudit; preview: AgentRuntimeRecoveryPreview } }>({ url: '/api/agent-runtime/recovery/', method: 'post', data });
}
