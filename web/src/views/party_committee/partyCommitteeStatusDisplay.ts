export function isExpireAtPast(expireAt: unknown): boolean {
	if (expireAt == null) return false;
	const s = String(expireAt).trim();
	if (!s) return false;
	const normalized = s.includes('T') ? s : s.replace(' ', 'T');
	const t = new Date(normalized).getTime();
	if (Number.isNaN(t)) return false;
	return t < Date.now();
}

export function displayPartyCommitteeManageStatus(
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
