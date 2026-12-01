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
	description: string;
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
	tool_count: number;
	tools: McpTool[];
}

export interface AgentRegistryCatalog {
	summary: { agents: number; published_agents: number; mcp_servers: number; enabled_tools: number; running_runs: number };
	agents: AgentDefinition[];
	servers: McpServer[];
	tools: McpTool[];
	policy: { secrets_in_ui: boolean; write_tools_require_confirmation: boolean; streaming_runtime: string };
}

export function getAgentRegistryCatalog() {
	return request<{ data: AgentRegistryCatalog }>({ url: '/api/agent-registry/catalog/', method: 'get' });
}

export function createAgentDefinition(data: Partial<AgentDefinition>) {
	return request<{ data: AgentDefinition }>({ url: '/api/agent-registry/agents/', method: 'post', data });
}

export function createMcpServer(data: Record<string, unknown>) {
	return request<{ data: McpServer }>({ url: '/api/agent-registry/mcp-servers/', method: 'post', data });
}
