import { onBeforeUnmount, onDeactivated, ref, shallowRef } from 'vue';

export interface PageQuery {
	page: number;
	limit: number;
}
export interface PageChange {
	page: number;
	pageSize: number;
}
export const PAGE_SIZES = [10, 20, 50, 100];

/** 仅用于有 total 的服务端分页接口；查询条件由 search 明确提交。 */
export function usePagedList<Row, Filters extends object>(options: {
	initialFilters: Filters;
	pageSize?: number;
	fetch: (query: Filters & PageQuery) => Promise<{ rows: Row[]; total: number }>;
	onRequest?: () => void;
}) {
	const clone = (value: Filters): Filters => JSON.parse(JSON.stringify(value));
	const applied = shallowRef(clone(options.initialFilters));
	const rows = shallowRef<Row[]>([]);
	const page = ref(1),
		pageSize = ref(options.pageSize ?? 20),
		total = ref(0);
	const loading = ref(false),
		failed = ref(false);
	let sequence = 0;

	async function reload() {
		const request = ++sequence;
		loading.value = true;
		failed.value = false;
		options.onRequest?.();
		const filters = clone(applied.value),
			limit = pageSize.value;
		let target = page.value;
		try {
			// 删除末页或数据总量收缩后，仅自动纠正一次，避免持续变化产生请求循环。
			for (let correction = 0; correction < 2; correction++) {
				const result = await options.fetch({ ...filters, page: target, limit });
				if (request !== sequence) return false;
				if (!Array.isArray(result.rows) || result.rows.length > limit || !Number.isSafeInteger(result.total) || result.total < 0)
					throw new Error('分页响应缺少有效 rows/total');
				const last = Math.max(1, Math.ceil(result.total / limit));
				if (target > last) {
					if (correction) throw new Error('分页数据持续变化，请重试');
					target = last;
					page.value = last;
					continue;
				}
				rows.value = result.rows;
				total.value = result.total;
				return true;
			}
		} catch {
			if (request !== sequence) return false;
			rows.value = [];
			total.value = 0;
			failed.value = true;
		} finally {
			if (request === sequence) loading.value = false;
		}
		return false;
	}
	function search(filters: Filters) {
		applied.value = clone(filters);
		page.value = 1;
		return reload();
	}
	function changePage(change: PageChange) {
		if (!Number.isSafeInteger(change.page) || change.page < 1 || !PAGE_SIZES.includes(change.pageSize)) return Promise.resolve(false);
		page.value = change.pageSize === pageSize.value ? change.page : 1;
		pageSize.value = change.pageSize;
		return reload();
	}
	function cancel() {
		sequence++;
		loading.value = false;
	}
	onBeforeUnmount(cancel);
	onDeactivated(cancel);
	return { rows, page, pageSize, total, loading, failed, applied, reload, search, changePage };
}
