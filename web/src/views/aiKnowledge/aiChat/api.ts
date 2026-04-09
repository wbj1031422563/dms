import { request } from '/@/utils/service';

export function GetAuthorizedList() {
	return request({
		url: '/api/ai_assistant/authorized_list/',
		method: 'get',
	});
}
