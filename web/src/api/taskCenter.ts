import { request } from '/@/utils/service';

export type TaskCenterTab = 'pending' | 'initiated' | 'completed';

export interface PortalTaskItem {
	id: string;
	task_type: 'approval' | 'business';
	source: string;
	title: string;
	summary: string;
	status: string;
	status_label: string;
	created_at: string | null;
	updated_at: string | null;
	completed_at: string | null;
	actor: { id: number | null; name: string };
	assignees: string[];
	target: { kind: string; id: number; label: string; path: string; query: Record<string, string> };
	flow_id: number | null;
	can_handle: boolean;
}

export interface TaskCenterPayload {
	items: PortalTaskItem[];
	counts: Record<TaskCenterTab, number>;
	tab: TaskCenterTab;
	offset: number;
	limit: number;
	has_more: boolean;
	total: number;
}

export function getPortalTasks(params: { tab: TaskCenterTab; limit?: number; offset?: number; source?: string }) {
	return request<{ data: TaskCenterPayload }>({
		url: '/api/portal/task-center/',
		method: 'get',
		params,
		notifyError: false,
	});
}

export function getFlowPreChangeContent(flowId: number) {
	return request<{ data: { form_data?: Record<string, unknown> } }>({
		url: `/api/dvadmin3_flow/flow_data/${flowId}/get_pre_change_content/`,
		method: 'get',
	});
}

export function handleFlowTask(flowId: number, action: 'pass' | 'reject', reason: string) {
	return request({
		url: `/api/dvadmin3_flow/flow_data/${flowId}/handle_${action}/`,
		method: 'post',
		data: { reason: reason || '无' },
	});
}
