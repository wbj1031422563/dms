import { request } from '/@/utils/service';

const BASE = '/api/sso_app_links';

export function GetList(query: any) {
  return request({ url: BASE + '/', method: 'get', params: query });
}

export function GetObj(id: number) {
  return request({ url: BASE + '/' + id + '/', method: 'get' });
}

export function AddObj(data: any) {
  return request({ url: BASE + '/', method: 'post', data });
}

export function UpdateObj(data: any) {
  return request({ url: BASE + '/' + data.id + '/', method: 'put', data });
}

export function DelObj(id: number) {
  return request({ url: BASE + '/' + id + '/', method: 'delete' });
}

export function BatchDelete(keys: number[]) {
  return request({ url: BASE + '/multiple_delete/', method: 'delete', data: keys });
}

/** 首页调用：获取已启用的快捷入口 */
export function getSsoAppLinksPublic() {
  return request({ url: BASE + '/public/', method: 'get' });
}

/** 拖拽排序：批量更新 sort 值 */
export function BatchUpdateSort(items: { id: number; sort: number }[]) {
  return request({ url: BASE + '/batch_sort/', method: 'put', data: { items } });
}

/** 上传自定义图标 */
export function UploadIcon(file: File) {
  const formData = new FormData();
  formData.append('file', file);
  return request({ url: BASE + '/upload_icon/', method: 'post', data: formData, headers: { 'Content-Type': 'multipart/form-data' } });
}
