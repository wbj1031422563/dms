import { request } from '/@/utils/service';

export interface AgentDefinition {
	id: number;
	code: string;
	name: string;
	scene: string;
	status: 'draft' | 'testing' | 'published' | 'disabled';
	route_code: string;
	route_version: string;
	provider: string;
	stream_protocol: string;
	default_timeout_seconds: number;
	owner_name: string;
	owner_department: string;
	is_enabled: boolean;
	description: string;
}

export interface McpTool {
	id: number;
	server_id: number;
	tool_code: string;
	name: string;
	risk_level: 'readonly' | 'confirm' | 'write';
	status: 'enabled' | 'disabled';
	allow_agent: boolean;
	input_schema?: Record<string, unknown>;
	remote_annotations?: Record<string, unknown>;
	last_synced_at?: string | null;
	description: string;
}

export interface McpInvocation {
	id: number;
	invocation_id: string;
	server_code: string;
	server_name: string;
	tool_code: string;
	tool_name: string;
	actor_name: string;
	source: 'admin_invoke' | 'agent_runtime' | 'process_action';
	run_id: string;
	action_code: string;
	request_id: string;
	trace_id: string;
	status: 'running' | 'completed' | 'failed' | 'denied' | 'timeout';
	arguments: Record<string, unknown>;
	result: Record<string, unknown>;
	error_code: string;
	error_message: string;
	started_at: string | null;
	completed_at: string | null;
	duration_ms: number | null;
	create_datetime: string | null;
}

export interface SubsystemApiInvocation {
	id: number;
	invocation_id: string;
	capability_code: string;
	capability_name: string;
	app_name: string;
	system_code: string;
	actor_name: string;
	source: 'agent_runtime' | 'admin_probe' | 'process_action';
	run_id: string;
	request_id: string;
	trace_id: string;
	status: 'running' | 'completed' | 'failed' | 'timeout';
	arguments: Record<string, unknown>;
	result: Record<string, unknown>;
	error_code: string;
	error_message: string;
	started_at: string | null;
	completed_at: string | null;
	duration_ms: number | null;
	create_datetime: string | null;
}

export interface McpServer {
	id: number;
	server_code: string;
	name: string;
	transport: string;
	endpoint_host: string;
	auth_mode: string;
	status: 'draft' | 'testing' | 'active' | 'disabled';
	owner_name: string;
	owner_department: string;
	health_status: 'unknown' | 'healthy' | 'unhealthy';
	circuit?: { state: 'closed' | 'open'; failures: number; retry_after_seconds: number };
	tool_count: number;
	tools: McpTool[];
}

export interface ProcessActionGrant {
	id: number;
	action_id: number;
	subject_type: 'all' | 'user' | 'role' | 'dept';
	subject_key: string;
	subject_label: string;
	effect: 'allow' | 'deny';
	scope: Record<string, unknown>;
	status: 'enabled' | 'disabled';
	expires_at?: string | null;
	description?: string;
}

export interface ProcessActionGrantAudit {
	id: number;
	action_id?: number | null;
	action_code?: string | null;
	action_name?: string | null;
	grant_id?: number | null;
	event: 'created' | 'updated' | 'enabled' | 'disabled';
	event_label: string;
	status_before: string;
	status_after: string;
	changes: Record<string, unknown>;
	snapshot: Record<string, unknown>;
	actor_name: string;
	create_datetime: string;
}

export interface ProcessAction {
	id: number;
	action_code: string;
	name: string;
	scene: string;
	system_code: string;
	flow_code: string;
	action_kind: 'start' | 'draft' | 'submit' | 'approve' | 'reject' | 'cancel' | 'query';
	status: 'draft' | 'testing' | 'published' | 'disabled';
	risk_level: 'readonly' | 'confirm' | 'write';
	executor_type: 'domain_service' | 'rest_api' | 'mcp_tool' | 'agent_route';
	executor_ref: string;
	route_code: string;
	route_version: string;
	input_schema: Record<string, unknown>;
	output_schema: Record<string, unknown>;
	confirmation_policy: Record<string, any>;
	authorization_policy: Record<string, any>;
	allow_agent: boolean;
	idempotent: boolean;
	is_enabled: boolean;
	agent?: number | null;
	agent_code?: string | null;
	agent_name?: string | null;
	mcp_tool?: number | null;
	mcp_tool_code?: string | null;
	mcp_tool_name?: string | null;
	owner_name: string;
	owner_department: string;
	grant_count: number;
	grants: ProcessActionGrant[];
	description?: string;
}

export interface AgentRegistryCatalog {
	summary: { agents: number; published_agents: number; mcp_servers: number; enabled_tools: number; process_actions: number; published_actions: number; running_runs: number; mcp_healthy?: number; mcp_unknown?: number; mcp_unhealthy?: number };
	subsystem_api?: { registered: number; pending_review: number; approved: number; runtime_ready: number; read: number; actions: number; confirmation_required: number; invocations_total?: number; invocations_running?: number; invocations_failed?: number };
	agents: AgentDefinition[];
	servers: McpServer[];
	tools: McpTool[];
	actions: ProcessAction[];
	policy: { secrets_in_ui: boolean; write_tools_require_confirmation: boolean; process_actions_require_grants?: boolean; streaming_runtime: string; mcp_allowed_hosts_configured?: boolean; rest_allowed_hosts_configured?: boolean; mcp_require_https?: boolean; mcp_audit_fail_closed?: boolean; health_summary?: { total: number; active: number; healthy: number; unknown: number; unhealthy: number; discoverable_readonly_tools: number } };
}

export interface ControlPlaneComparison {
	ok: boolean;
	missing: Array<{ collection: string; item: string }>;
	drift: Array<{ collection: string; item: string; fields: string[] }>;
	extra: Array<{ collection: string; item: string }>;
	issues: Array<{ type: string; collection?: string; item?: string; value?: string; fields?: string[] }>;
	expected_generated_at: string;
}

export interface ControlPlaneStatus {
	status: 'healthy' | 'drift' | 'unconfigured';
	strict: boolean;
	baseline: { available: boolean; file_name?: string; generated_at?: string; reason?: string };
	current: { generated_at: string; counts: Record<string, number | null>; missing_tables: string[] };
	comparison: ControlPlaneComparison | null;
	sync_plan: {
		schema_version: string;
		mode: 'dry_run';
		write_enabled: false;
		requires_admin_confirmation: true;
		operations: Array<{ operation: string; resource?: string; identity?: string; changes?: string[]; reason: string }>;
		next_steps?: string[];
	};
}

export function getAgentRegistryCatalog() {
	return request<{ data: AgentRegistryCatalog }>({ url: '/api/agent-registry/catalog/', method: 'get' });
}

export function getControlPlaneStatus(params: { strict?: boolean; notifyError?: boolean } = {}) {
	const { notifyError = false, ...query } = params;
	return request<{ data: ControlPlaneStatus }>({ url: '/api/agent-registry/control-plane/', method: 'get', params: query, notifyError });
}

export function createAgentDefinition(data: Partial<AgentDefinition>) {
	return request<{ data: AgentDefinition }>({ url: '/api/agent-registry/agents/', method: 'post', data });
}

export function createMcpServer(data: Record<string, unknown>) {
	return request<{ data: McpServer }>({ url: '/api/agent-registry/mcp-servers/', method: 'post', data });
}

export function probeMcpServer(serverId: number, syncTools = true) {
	return request<{ data: { server: McpServer; probe: Record<string, unknown>; remote_tools: Array<Record<string, unknown>>; synced_tools: Array<Record<string, unknown>>; skipped_tools: Array<Record<string, unknown>> } }>({
		url: `/api/agent-registry/mcp-servers/${serverId}/probe/`,
		method: 'post',
		data: { sync_tools: syncTools },
	});
}

export interface McpBulkProbeItem {
	id: number;
	server_code: string;
	name: string;
	status: string;
	health_status: 'unknown' | 'healthy' | 'unhealthy';
	ok: boolean;
	error_code: string;
	error_message: string;
	duration_ms: number;
	remote_tool_count: number;
	synced_tool_count: number;
	skipped_tool_count: number;
}

export function probeAllMcpServers(syncTools = true, serverIds?: number[]) {
	return request<{ data: { items: McpBulkProbeItem[]; summary: { total: number; healthy: number; failed: number; sync_tools: boolean; limited: boolean } } }>({
		url: '/api/agent-registry/mcp-servers/probe-all/',
		method: 'post',
		data: { sync_tools: syncTools, ...(serverIds?.length ? { server_ids: serverIds } : {}) },
	});
}

export function invokeReadonlyMcpTool(toolId: number, argumentsValue: Record<string, unknown> = {}) {
	return request<{ data: { tool: McpTool; result: Record<string, unknown> } }>({
		url: `/api/agent-registry/mcp-tools/${toolId}/invoke/`,
		method: 'post',
		data: { arguments: argumentsValue },
	});
}

export function updateMcpTool(toolId: number, data: { risk_level?: McpTool['risk_level']; status?: McpTool['status']; allow_agent?: boolean }) {
	return request<{ data: McpTool }>({
		url: `/api/agent-registry/mcp-tools/${toolId}/`,
		method: 'patch',
		data,
	});
}

export function getMcpInvocations(params: { limit?: number; status?: string; source?: string; trace_id?: string; run_id?: string; notifyError?: boolean } = {}) {
	const { notifyError = true, ...query } = params;
	return request<{ data: { items: McpInvocation[]; count: number; limit: number } }>({
		url: '/api/agent-registry/mcp-invocations/',
		method: 'get',
		params: query,
		notifyError,
	});
}

export function getSubsystemApiInvocations(params: { limit?: number; status?: string; capability_code?: string; trace_id?: string; run_id?: string; notifyError?: boolean } = {}) {
	const { notifyError = true, ...query } = params;
	return request<{ data: { items: SubsystemApiInvocation[]; count: number; limit: number } }>({
		url: '/api/sso_capabilities/invocations/',
		method: 'get',
		params: query,
		notifyError,
	});
}

export function createProcessAction(data: Record<string, unknown>) {
	return request<{ data: ProcessAction }>({ url: '/api/agent-registry/process-actions/', method: 'post', data });
}

export function createProcessActionGrant(actionId: number, data: Record<string, unknown>) {
	return request<{ data: ProcessActionGrant }>({ url: `/api/agent-registry/process-actions/${actionId}/grants/`, method: 'post', data });
}

/** 软停用流程动作授权，保留授权记录用于审计和追溯。 */
export function disableProcessActionGrant(grantId: number) {
	return request<{ data: ProcessActionGrant }>({ url: `/api/agent-registry/process-action-grants/${grantId}/`, method: 'delete' });
}

/** 更新流程动作授权的状态、说明和有效期。 */
export function updateProcessActionGrant(grantId: number, data: Record<string, unknown>) {
	return request<{ data: ProcessActionGrant }>({ url: `/api/agent-registry/process-action-grants/${grantId}/`, method: 'patch', data });
}

export function getProcessActionGrantAudits(params: { grant_id?: number; action_id?: number; event?: string; limit?: number } = {}) {
	return request<{ data: { items: ProcessActionGrantAudit[]; count: number; limit: number } }>({ url: '/api/agent-registry/process-action-grant-audits/', method: 'get', params });
}

/** 读取本地角色和部门，用于流程动作授权主体选择；不触发 IAM 同步。 */
export function getProcessActionAuthorizationOptions() {
	return Promise.all([
		request({ url: '/api/system/role/all_role/', method: 'get' }),
		request({ url: '/api/system/dept/all_dept/', method: 'get' }),
	]);
}
