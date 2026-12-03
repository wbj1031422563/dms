import { request } from '/@/utils/service';
import type { PortalAppLink } from '/@/types/portalWidget';

export type PromotionPreset = 'top-left' | 'top' | 'top-right' | 'left' | 'center' | 'right' | 'bottom-left' | 'bottom' | 'bottom-right' | 'custom';
export type PromotionPosition = { preset: PromotionPreset; x: number; y: number; width: number };
export type PromotionTextRun = {
	insert: string;
	attributes?: { size?: 'small' | 'large' | 'huge'; color?: string; bold?: boolean; italic?: boolean; underline?: boolean };
};
export type PromotionBlock = { kind: 'text'; ops: PromotionTextRun[] } | { kind: 'image'; image_id: number | null; alt: string };
export type PromotionActionKind = 'topic' | 'menu' | 'app' | 'notice';
export type PromotionActionRef = { kind: PromotionActionKind; id: number; label?: string };
export type PromotionActionOption = PromotionActionRef & { name: string; code?: string; path?: string; app?: PortalAppLink; notice_type?: 'urgent' | 'normal' };
export interface PromotionContent {
	title: string;
	mode: 'dialog' | 'floating';
	position: PromotionPosition;
	blocks: PromotionBlock[];
	ends_at: string | null;
	action?: PromotionActionOption | null;
}
export interface PromotionDraft extends PromotionContent {
	pages: string[];
	scope_type: number;
	target_ids: number[];
	starts_at: string | null;
	frequency: 'once' | 'daily';
	priority: number;
}
export type PromotionImage = { id: number; name: string; source?: 'private' | 'gallery'; gallery_image_id?: number | null };
export type PromotionMetrics = { displayed: number; dismissed: number; last_displayed_at: string | null };
export type PromotionRuntimeStatus = { code: 'draft' | 'disabled' | 'scheduled' | 'expired' | 'invalid_schedule' | 'asset_unavailable' | 'active'; label: string; reason: string };
export type PromotionGalleryAsset = {
	id: number;
	title: string;
	album_id: number;
	album_name: string;
	alt_text: string;
	thumbnail_url: string | null;
};
export type PromotionDetail = {
	id: number;
	draft: PromotionDraft;
	version: string;
	enabled: boolean;
	published_version: number;
	images: PromotionImage[];
	metrics: PromotionMetrics;
	runtime_status: PromotionRuntimeStatus;
	action_options?: PromotionActionOption[];
};
export type PromotionSummary = Pick<PromotionDetail, 'id' | 'enabled' | 'published_version' | 'metrics' | 'runtime_status'> & Pick<PromotionContent, 'title' | 'mode'>;
export type ActivePromotion = PromotionContent & { id: number; version: number };

const BASE = '/api/portal/promotions';

export function listPromotions(): Promise<{ data: { items: PromotionSummary[]; pages: { name: string; code: string }[]; action_options: PromotionActionOption[] } }> {
	return request({ url: `${BASE}/manage/`, method: 'get' });
}
export function createPromotion(title: string): Promise<{ data: PromotionDetail }> {
	return request({ url: `${BASE}/manage/`, method: 'post', data: { title } });
}
export function getPromotion(id: number): Promise<{ data: PromotionDetail }> {
	return request({ url: `${BASE}/manage/${id}/`, method: 'get' });
}
export function savePromotion(id: number, version: string, draft: PromotionDraft): Promise<{ data: PromotionDetail }> {
	return request({ url: `${BASE}/manage/${id}/`, method: 'put', data: { version, draft } });
}
export function changePromotionState(id: number, version: string, operation: 'publish' | 'disable'): Promise<{ data: PromotionDetail }> {
	return request({ url: `${BASE}/${id}/${operation}/`, method: 'post', data: { version } });
}
export function getActivePromotion(page: string): Promise<{ data: ActivePromotion | null }> {
	return request({ url: `${BASE}/active/`, method: 'get', params: { page } });
}
export function recordPromotionEvent(
	id: number,
	page: string,
	version: number,
	event: 'displayed' | 'dismissed'
): Promise<{ data: { accepted: boolean } }> {
	return request({ url: `${BASE}/${id}/events/`, method: 'post', data: { page, version, event } });
}
export function uploadPromotionImage(id: number, file: File): Promise<{ data: PromotionImage }> {
	const form = new FormData();
	form.append('file', file);
	return request({ url: `${BASE}/${id}/images/`, method: 'post', data: form });
}
export function listPromotionAssets(query = ''): Promise<{ data: { items: PromotionGalleryAsset[]; has_more: boolean } }> {
	return request({ url: `${BASE}/assets/`, method: 'get', params: { q: query || undefined, limit: 60 } });
}
export function linkPromotionImage(id: number, galleryImageId: number): Promise<{ data: PromotionImage }> {
	return request({ url: `${BASE}/${id}/images/link/`, method: 'post', data: { gallery_image_id: galleryImageId } });
}
export function deletePromotionImage(id: number, image: number) {
	return request({ url: `${BASE}/${id}/images/${image}/`, method: 'delete' });
}
export async function loadPromotionImage(id: number, image: number, page: string, version: number, preview: boolean): Promise<Blob> {
	const response = await request({
		url: `${BASE}/${id}/images/${image}/`,
		method: 'get',
		params: preview ? { preview: 1 } : { page, version },
		responseType: 'blob',
	});
	if (!(response.data instanceof Blob) || !['image/jpeg', 'image/png'].includes(response.data.type)) throw new Error('invalid image');
	return response.data;
}
