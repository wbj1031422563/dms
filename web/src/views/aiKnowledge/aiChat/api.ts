import { request } from '/@/utils/service';

export function GetAuthorizedList() {
	return request({
		url: '/api/aiAssistantManage/authorized_list/',
		method: 'get',
	});
}
