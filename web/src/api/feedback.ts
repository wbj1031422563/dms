import { request } from '/@/utils/service';

const BASE = '/api/feedback';

export function submitFeedback(data: {
	feedback_type: string;
	title: string;
	content: string;
	page_url?: string;
	browser_info?: string;
	attachments?: { url: string; name: string; display_url?: string }[];
}) {
	return request({ url: BASE + '/submit/', method: 'post', data });
}

export function getMyFeedback(params?: { page?: number; limit?: number }) {
	return request({ url: BASE + '/my/', method: 'get', params });
}

export function getMyFeedbackDetail(id: number) {
	return request({ url: BASE + '/' + id + '/my_detail/', method: 'get' });
}

export function uploadFeedbackAttachment(file: File) {
	const formData = new FormData();
	formData.append('file', file);
	return request({
		url: BASE + '/upload_attachment/',
		method: 'post',
		data: formData,
		headers: { 'Content-Type': 'multipart/form-data' },
	});
}

export function GetList(query: any) {
	return request({ url: BASE + '/', method: 'get', params: query });
}

export function GetObj(id: number) {
	return request({ url: BASE + '/' + id + '/', method: 'get' });
}

export function UpdateObj(data: any) {
	return request({ url: BASE + '/' + data.id + '/', method: 'put', data });
}

export function DelObj(id: number) {
	return request({ url: BASE + '/' + id + '/', method: 'delete' });
}

export function ResolveFeedback(id: number, reply?: string) {
	return request({ url: BASE + '/' + id + '/resolve/', method: 'post', data: { reply } });
}
