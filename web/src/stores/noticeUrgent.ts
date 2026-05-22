import { defineStore } from 'pinia';

/** 与后端 WebSocket NOTICE_URGENT 中 notice 字段一致（仅紧急通知弹层用，与消息中心无关） */
export interface UrgentNoticeItem {
	notice_id: number;
	title: string;
	brief?: string;
	notice_type: string;
	publish_at?: string;
}

export const useNoticeUrgentStore = defineStore('noticeUrgent', {
	state: () => ({
		/** 右下角待展示的紧急通知（去重，最多保留 5 条） */
		urgentList: [] as UrgentNoticeItem[],
	}),
	actions: {
		pushUrgent(notice: UrgentNoticeItem) {
			const id = notice.notice_id;
			if (id == null) return;
			if (this.urgentList.some((x) => x.notice_id === id)) return;
			this.urgentList = [notice, ...this.urgentList].slice(0, 5);
		},
		removeUrgent(noticeId: number) {
			this.urgentList = this.urgentList.filter((x) => x.notice_id !== noticeId);
		},
	},
});
