import { request } from '/@/utils/service';

const apiPrefix = '/api/product/view-types/';

export function GetList(query: any) {
  return request({ url: apiPrefix, method: 'get', params: query });
}

export function AddObj(data: any) {
  return request({ url: apiPrefix, method: 'post', data });
}

export function UpdateObj(data: any) {
  return request({ url: `${apiPrefix}${data.id}/`, method: 'put', data });
}

export function DelObj(id: any) {
  return request({ url: `${apiPrefix}${id}/`, method: 'delete' });
}
