import { request } from '/@/utils/service';

export function GetAuthorizedList() {
	return request({
		url: '/api/biReportManage/authorized_list/',
		method: 'get',
	});
}
