import { request } from '/@/utils/service';

export interface GuideStep {
	id?: number;
	order?: number;
	target: string;
	route: string;
	title: string;
	description: string;
	anchor_text: string;
	anchor_src: string;
	follow_target?: boolean;
}
export interface GuideTour {
	id: number;
	name: string;
	code: string;
	route: string;
	sort: number;
	is_enabled: boolean;
	steps: GuideStep[];
	steps_count: number;
	revision: string;
	configuration_errors: string[];
}
export interface GuideCapabilities {
	create: boolean;
	edit: boolean;
	steps: boolean;
	reset: boolean;
	delete: boolean;
	preview: boolean;
}
export interface GuideResponse<T> {
	code: number;
	data: T;
	total?: number;
	msg?: string;
}
const root = '/api/page_guide/tours/';
export const listGuides = (params: Record<string, unknown>): Promise<GuideResponse<GuideTour[]>> => request({ url: root, method: 'get', params });
export const guideCapabilities = (): Promise<GuideResponse<GuideCapabilities>> => request({ url: root + 'capabilities/', method: 'get' });
export const getGuide = (id: number): Promise<GuideResponse<GuideTour>> => request({ url: root + id + '/', method: 'get' });
export const saveGuide = (id: number | undefined, data: Record<string, unknown>): Promise<GuideResponse<GuideTour>> =>
	request({ url: root + (id ? id + '/' : ''), method: id ? 'put' : 'post', data });
export const saveGuideSteps = (tour: GuideTour, steps: GuideStep[]): Promise<GuideResponse<GuideTour>> =>
	request({ url: root + tour.id + '/save_steps/', method: 'post', data: { steps, base_revision: tour.revision } });
export const resetGuide = (id: number) => request({ url: root + id + '/reset/', method: 'post' });
export const deleteGuide = (id: number) => request({ url: root + id + '/', method: 'delete' });
export const activeGuide = (path: string): Promise<GuideResponse<GuideTour | null>> =>
	request({ url: root + 'active/', method: 'get', params: { path } });
export const previewGuide = (id: number): Promise<GuideResponse<GuideTour>> => request({ url: root + id + '/preview/', method: 'get' });
export type GuideOutcome = 'completed' | 'dismissed' | 'skipped';
export const recordGuide = (data: { tour_id: number; revision: string; outcome: GuideOutcome }) =>
	request({ url: root + 'complete/', method: 'post', data });
