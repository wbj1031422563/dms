import { request } from '/@/utils/service';

const BASE = '/api/feedback';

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
