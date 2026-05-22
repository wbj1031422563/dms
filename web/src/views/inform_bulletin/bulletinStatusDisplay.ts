/** 管理端：过期时间已到（与后端列表过滤语义一致，仅比较时刻） */
export function isExpireAtPast(expireAt: unknown): boolean {
	if (expireAt == null) return false;
	const s = String(expireAt).trim();
	if (!s) return false;
	const normalized = s.includes('T') ? s : s.replace(' ', 'T');
	const t = new Date(normalized).getTime();
	if (Number.isNaN(t)) return false;
	return t < Date.now();
}

/** 已发布且设置了过期时间且已到期 → 管理界面显示「已过期」 */
export function displayBulletinManageStatus(
	row:
		| {
				status?: string;
				expire_at?: string | null;
				display_status?: string;
		  }
		| null
		| undefined,
	statusToLabel: (status: string) => string
): string {
	if (row?.display_status === 'expired') {
		return '已过期';
	}
	if (row?.display_status) {
		return statusToLabel(row.display_status);
	}
	if (row?.status === 'published' && isExpireAtPast(row.expire_at)) {
		return '已过期';
	}
	return statusToLabel(row?.status || '');
}
