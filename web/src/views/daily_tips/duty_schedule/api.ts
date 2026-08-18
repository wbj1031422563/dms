import { request } from '/@/utils/service';

const prefix = '/api/duty_schedules/';

export function getList(query: Record<string, any>) {
  return request({ url: prefix, method: 'get', params: query });
}

export function getDetail(id: number | string) {
  return request({ url: prefix + id + '/', method: 'get' });
}

export function create(data: Record<string, any>) {
  return request({ url: prefix, method: 'post', data });
}

export function update(id: number | string, data: Record<string, any>) {
  return request({ url: prefix + id + '/', method: 'put', data });
}

export function remove(id: number | string) {
  return request({ url: prefix + id + '/', method: 'delete', data: { id } });
}

export function getCalendar(year: number, month: number) {
  return request({ url: prefix + 'calendar/', method: 'get', params: { year, month } });
}

export function getToday() {
  return request({ url: prefix + 'today/', method: 'get' });
}

export function getMySchedule() {
  return request({ url: prefix + 'me/', method: 'get' });
}

export function getRange(dateFrom: string, dateTo: string) {
  return request({ url: prefix + 'range/', method: 'get', params: { from: dateFrom, to: dateTo } });
}

export function bulkCreate(items: Record<string, any>[]) {
  return request({ url: prefix + 'bulk_create/', method: 'post', data: { items } });
}

export function getRequirement() {
  return request({ url: prefix + 'requirement/', method: 'get' });
}

export function updateRequirement(content: string) {
  return request({ url: prefix + 'requirement/', method: 'put', data: { content } });
}

/** 推送单条值班提醒 */
export function pushReminder(id: number | string) {
  return request({ url: prefix + id + '/push/', method: 'post', data: {} });
}

/** 批量推送值班提醒 */
export function batchPushReminder(ids: (number | string)[]) {
  return request({ url: prefix + 'batch_push/', method: 'post', data: { ids } });
}
