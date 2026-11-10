import { inboxGetList } from '/@/views/inform_notic/api';
import { bulletinPublicHome } from '/@/views/inform_bulletin/api';
import { dailyTipsHome } from '/@/views/daily_tips/api';

export type ArticleSource = 'inform_notic' | 'inform_bulletin' | 'daily_tips';
export type NoticeTab = 'urgent' | 'normal_unread' | 'read';
export interface PortalArticleRow {
	id?: number | string;
	notice?: number | string;
	notice_type?: string;
	read_status?: string;
	[key: string]: unknown;
}
interface ArticleResponse {
	data?: PortalArticleRow[] | { records?: PortalArticleRow[]; list?: PortalArticleRow[]; results?: PortalArticleRow[] };
	page?: number;
	limit?: number;
	total?: number;
	is_next?: boolean;
}

/** 首页来源保持原有受众/发布/首页过滤，不改用管理端列表。 */
export async function getPortalArticles(source: ArticleSource, page: number, limit: number, tab: NoticeTab) {
	let response: ArticleResponse;
	if (source === 'inform_notic') {
		const query: Record<string, unknown> = { page, limit, read_status: tab === 'read' ? 'read' : 'unread' };
		if (tab !== 'read') query.notice_type = tab === 'urgent' ? 'urgent' : 'normal';
		response = await inboxGetList(query);
	} else if (source === 'inform_bulletin') {
		response = await bulletinPublicHome({ page, limit });
	} else {
		response = await dailyTipsHome({ page, limit });
	}
	const data = response.data;
	const items = Array.isArray(data) ? data : data?.records || data?.list || data?.results || [];
	const paginated = Number.isSafeInteger(response.page) && Number.isSafeInteger(response.total) && Number(response.total) >= 0;
	const actualLimit = Number.isSafeInteger(response.limit) && Number(response.limit) > 0 ? Number(response.limit) : limit;
	const total = paginated ? Number(response.total) : undefined;
	return {
		items,
		total,
		paginated,
		hasNext: paginated ? (typeof response.is_next === 'boolean' ? response.is_next : page * actualLimit < Number(total)) : false,
		legacyLimited: !paginated && items.length >= limit,
	};
}
