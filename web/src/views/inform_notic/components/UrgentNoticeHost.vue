<template>
	<teleport to="body">
		<div v-if="urgentList.length" class="urgent-notice-host">
			<transition-group name="urgent-slide">
				<div v-for="item in urgentList" :key="item.notice_id" class="urgent-card">
					<div class="urgent-card__head">
						<span class="urgent-tag">紧急通知</span>
						<el-button text type="primary" class="urgent-close" @click="dismiss(item.notice_id)">
							关闭
						</el-button>
					</div>
					<div class="urgent-card__title">{{ item.title }}</div>
					<p class="urgent-card__brief">{{ toPlainBrief(item.brief) }}</p>
					<div class="urgent-card__actions">
						<el-button type="primary" size="small" @click="goInbox(item.notice_id)">查看</el-button>
					</div>
				</div>
			</transition-group>
		</div>
	</teleport>
</template>

<script lang="ts" setup name="UrgentNoticeHost">
import { storeToRefs } from 'pinia';
import { useRouter } from 'vue-router';
import { useNoticeUrgentStore } from '/@/stores/noticeUrgent';
import { NOTICE_INBOX_DETAIL_NAME } from '/@/views/inform_notic/routes';

const router = useRouter();
const noticeUrgent = useNoticeUrgentStore();
const { urgentList } = storeToRefs(noticeUrgent);

function toPlainBrief(raw?: string) {
	if (!raw) return '请尽快查看详情。';
	const doc = new DOMParser().parseFromString(raw, 'text/html');
	const text = (doc.body.textContent || '').replace(/\s+/g, ' ').trim();
	return text || '请尽快查看详情。';
}

function dismiss(noticeId: number) {
	noticeUrgent.removeUrgent(noticeId);
}

function goInbox(noticeId: number) {
	noticeUrgent.removeUrgent(noticeId);
	router
		.push({
			name: NOTICE_INBOX_DETAIL_NAME,
			params: { noticeId: String(noticeId) },
		})
		.catch(() => {});
}
</script>

<style scoped lang="scss">
.urgent-notice-host {
	position: fixed;
	right: 16px;
	bottom: 16px;
	z-index: 3100;
	display: flex;
	flex-direction: column;
	gap: 10px;
	width: min(520px, calc(100vw - 32px));
	pointer-events: none;
	& > * {
		pointer-events: auto;
	}
}
.urgent-card {
	background: var(--el-bg-color);
	border: 1px solid var(--el-color-danger-light-5);
	border-radius: 8px;
	box-shadow: var(--el-box-shadow-light);
	padding: 16px 18px;
}
.urgent-card__head {
	display: flex;
	justify-content: space-between;
	align-items: center;
	margin-bottom: 8px;
}
.urgent-tag {
	font-size: 12px;
	color: var(--el-color-danger);
	font-weight: 600;
}
.urgent-close {
	padding: 0;
	min-height: auto;
}
.urgent-card__title {
	font-size: 16px;
	font-weight: 600;
	color: var(--el-text-color-primary);
	margin-bottom: 8px;
	line-height: 1.4;
}
.urgent-card__brief {
	font-size: 14px;
	color: var(--el-text-color-secondary);
	line-height: 1.65;
	margin: 0 0 14px;
	display: -webkit-box;
	-webkit-line-clamp: 6;
	-webkit-box-orient: vertical;
	overflow: hidden;
}
.urgent-card__actions {
	display: flex;
	justify-content: flex-end;
}
.urgent-slide-enter-active,
.urgent-slide-leave-active {
	transition: all 0.25s ease;
}
.urgent-slide-enter-from,
.urgent-slide-leave-to {
	opacity: 0;
	transform: translateX(20px);
}
</style>
