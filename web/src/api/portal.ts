import { request } from '/@/utils/service';
import type { PortalAppLink } from '/@/types/portalWidget';

export interface PortalBulletinHit {
	id: number;
	title: string;
	publish_at: string | null;
}

export interface PortalWorkspaceSearchResult {
	apps: PortalAppLink[];
	bulletins: PortalBulletinHit[];
}

export function searchPortalWorkspace(q: string, signal: AbortSignal): Promise<{ data: PortalWorkspaceSearchResult }> {
	return request({ url: '/api/portal/workspace/search/', method: 'get', params: { q }, signal, notifyError: false });
}

/** dvadmin 列表：data 可能是数组，也可能包在 data/results 里。 */
export function unwrapList(res: any): any[] {
	const data = res?.data;
	if (Array.isArray(data)) return data;
	if (Array.isArray(data?.data)) return data.data;
	if (Array.isArray(data?.results)) return data.results;
	return [];
}

export function listPortalPages() {
	return request({ url: '/api/portal/pages/', method: 'get', params: { limit: 1000 } });
}

export interface PortalTopic {
	id: number;
	code: string;
	name: string;
	status: number;
	has_release: boolean;
	scope_type: number;
	target_role: number[];
	target_dept: number[];
}

export function listPortalTopics(): Promise<{ data: PortalTopic[] }> {
	return request({ url: '/api/portal/pages/topics/', method: 'get' });
}

export function createPortalTopic(data: { name: string; code: string; copy_from?: string }): Promise<{ data: PortalTopic }> {
	return request({ url: '/api/portal/pages/topics/', method: 'post', data });
}

export function updatePortalTopic(id: number, data: Pick<PortalTopic, 'status' | 'scope_type' | 'target_role' | 'target_dept'>) {
	return request({ url: `/api/portal/pages/${id}/topic-settings/`, method: 'put', data });
}

export type NavigationReference = { kind: 'topic' | 'menu' | 'app'; id: number };
export type NavigationEntry =
	| (NavigationReference & { kind: 'topic'; name: string; code: string })
	| (NavigationReference & { kind: 'menu'; name: string; path: string })
	| (NavigationReference & { kind: 'app'; name: string; app: PortalAppLink });
export interface NavigationGroup<T = NavigationReference> {
	name: string;
	placement: 'menu' | 'shortcuts';
	items: T[];
}
export interface NavigationSettings {
	version: string;
	configured: boolean;
	groups: NavigationGroup[];
	options: (NavigationReference & { name: string })[];
}

export function getPortalNavigation(): Promise<{ data: { groups: NavigationGroup<NavigationEntry>[] } }> {
	return request({ url: '/api/portal/navigation/', method: 'get' });
}

export function getNavigationSettings(): Promise<{ data: NavigationSettings }> {
	return request({ url: '/api/portal/navigation-settings/', method: 'get' });
}

export function saveNavigationSettings(version: string, groups: NavigationGroup[] | null): Promise<{ data: NavigationSettings }> {
	return request({ url: '/api/portal/navigation-settings/', method: 'put', data: { version, groups } });
}

export function ensurePortalDraft(pageCode = 'home') {
	return request({ url: '/api/portal/pages/ensure-draft/', method: 'post', data: { page_code: pageCode } });
}

export function listPortalReleases(pageCode = 'home') {
	return request({ url: '/api/portal/pages/releases/', method: 'get', params: { page_code: pageCode } });
}

export interface PortalPublishReviewItem {
	id: number;
	title: string;
	type: string;
	component_version: number;
	revision: string;
	errors: string[];
	placeholder: boolean;
	deleted: boolean;
	enabled: boolean;
	runnable: boolean;
	contract_changed: boolean;
}
export interface PortalPublishReview {
	review_token: string;
	draft_version: string;
	items: PortalPublishReviewItem[];
	errors: string[];
	warnings: string[];
	summary: { instances: number; binding_changes: number; deleted: number };
}
export interface PortalTypeImpact {
	counts: { bound_templates: number; legacy_templates: number; drafts: number; bound_personal: number; legacy_personal: number };
	samples: Array<{ id: number; title: string; page: string; scope: string; message: string }>;
	blocking: string[];
	blocking_count: number;
	contract_revision: string;
	base_revision: string;
	base_definition_version: string;
	impact_token: string;
}
export function reviewPortalDraft(pageCode = 'home'): Promise<{ data: PortalPublishReview }> {
	return request({ url: '/api/portal/pages/publish-review/', method: 'post', data: { page_code: pageCode } });
}
export function checkWidgetTypeImpact(id: number, data: Record<string, unknown>): Promise<{ data: PortalTypeImpact }> {
	return request({ url: `/api/portal/widget-types/${id}/impact/`, method: 'post', data });
}
export function publishPortalDraft(pageCode: string, draftVersion?: string, note?: string, reviewToken?: string) {
	return request({
		url: '/api/portal/pages/publish-draft/',
		method: 'post',
		data: { page_code: pageCode, draft_version: draftVersion, note, review_token: reviewToken },
	});
}

export function rollbackPortalRelease(pageCode: string, releaseId: number, pageVersion?: string) {
	return request({
		url: '/api/portal/pages/rollback-release/',
		method: 'post',
		data: { page_code: pageCode, release_id: releaseId, page_version: pageVersion },
	});
}

export function getPortalHome(code = 'home', preview = false) {
	return request({ url: '/api/portal/home/', method: 'get', params: { code: preview ? `${code}__draft` : code, preview: preview ? 'draft' : undefined } });
}

export function getPortalHomeRollout() {
	return request({ url: '/api/portal/home-rollout/', method: 'get' });
}

export function updatePortalHomeRollout(data: Record<string, unknown>) {
	return request({ url: '/api/portal/home-rollout/', method: 'put', data });
}

export function listWidgetTypes() {
	return request({ url: '/api/portal/widget-types/', method: 'get', params: { limit: 1000 } });
}

export function updateWidgetType(id: number, data: Record<string, unknown>) {
	return request({ url: `/api/portal/widget-types/${id}/`, method: 'put', data });
}

export function listWidgetInstances(pageId?: number) {
	// 不用 query.page 过滤：与 dvadmin 分页参数 page 撞名，会把「第几页」当成页面 FK。
	return request({
		url: '/api/portal/widget-instances/',
		method: 'get',
		params: { limit: 1000, page_id: pageId },
	});
}

export function createWidgetInstance(data: Record<string, unknown>) {
	return request({ url: '/api/portal/widget-instances/', method: 'post', data });
}

export function updateWidgetInstance(id: number, data: Record<string, unknown>) {
	return request({ url: `/api/portal/widget-instances/${id}/`, method: 'put', data });
}

export function deleteWidgetInstance(id: number) {
	return request({ url: `/api/portal/widget-instances/${id}/`, method: 'delete' });
}

export function batchLayout(items: Array<Record<string, unknown>>, options: { pageId?: number; pageVersion?: string; note?: string } = {}) {
	return request({
		url: '/api/portal/widget-instances/batch_layout/',
		method: 'put',
		data: {
			items,
			page_id: options.pageId,
			page_version: options.pageVersion,
			note: options.note,
		},
	});
}

export function listLayoutRevisions(pageId: number) {
	return request({ url: `/api/portal/pages/${pageId}/layout-revisions/`, method: 'get' });
}

export function listPortalAuditLogs(params: Record<string, unknown> = {}) {
	return request({
		url: '/api/portal/audit-logs/',
		method: 'get',
		params: { limit: 100, ...params },
	});
}

export function rollbackLayout(pageId: number, revisionId: number, pageVersion?: string) {
	return request({
		url: `/api/portal/pages/${pageId}/rollback-layout/`,
		method: 'post',
		data: { revision_id: revisionId, page_version: pageVersion },
	});
}
