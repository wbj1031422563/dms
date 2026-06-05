import { request } from '/@/utils/service';

export function GetAuthorizedList(type?: string) {
	return request({
		url: '/api/biReportManage/authorized_list/',
		method: 'get',
		params: type ? { type } : {},
	});
}
