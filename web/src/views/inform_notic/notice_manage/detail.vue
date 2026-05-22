<template>
	<fs-page>
		<div class="toolbar">
			<el-button @click="navigateToManage()">返回通知管理</el-button>
		</div>

		<div v-loading="loading" class="detail-wrap">
			<template v-if="detail">
				<div class="detail-head">
					<h2 class="detail-title">{{ detail.title }}</h2>
					<div class="detail-meta">
						<el-tag :type="detail.notice_type === 'urgent' ? 'danger' : 'info'" size="small">
							{{ detail.notice_type === 'urgent' ? '紧急' : '普通' }}
						</el-tag>
						<el-tag type="info" size="small">{{ statusLabel(detail.status) }}</el-tag>
						<span class="meta-item">发布时间：{{ detail.publish_at || '—' }}</span>
						<span v-if="detail.category_name" class="meta-item">分类：{{ detail.category_name }}</span>
						<span class="meta-item">置顶：{{ detail.is_top ? '是' : '否' }}</span>
						<span class="meta-item">接收范围：{{ scopeSummary(detail) }}</span>
						<span v-if="detail.creator_name" class="meta-item">创建人：{{ detail.creator_name }}</span>
						<span class="meta-item">创建时间：{{ detail.create_datetime || '—' }}</span>
					</div>
				</div>

				<!-- <div v-if="detail.attachments?.length" class="attachments">
					<div class="attachments-title">附件</div>
					<ul class="attachments-list">
						<li v-for="a in detail.attachments" :key="a.id">
							<a :href="a.file_url" target="_blank" rel="noopener noreferrer">{{ a.file_name }}</a>
						</li>
					</ul>
				</div> -->

				<div class="detail-body">
					<NoticeHtmlContent :html="detail.content || ''" />
				</div>
			</template>
		</div>
	</fs-page>
</template>

<script lang="ts" setup name="noticeManageDetail">
import { ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import * as api from '/@/views/inform_notic/api';
import NoticeHtmlContent from '/@/views/inform_notic/components/NoticeHtmlContent.vue';
import { NOTICE_MANAGE_PATH } from '/@/views/inform_notic/routes';

const route = useRoute();
const router = useRouter();

const loading = ref(false);
const detail = ref<any>(null);

function statusLabel(s: string) {
	const m: Record<string, string> = {
		draft: '草稿',
		published: '已发布',
		revoked: '已撤回',
		archived: '已归档',
	};
	return m[s] || s;
}

function scopeSummary(d: any): string {
	const type = d.scope_type;
	const labels: Record<number, string> = { 0: '指定用户', 1: '按角色', 2: '按部门', 3: '全员' };
	const base = labels[type ?? 0] ?? '—';
	if (type === 3) return base;
	if (type === 0) {
		const n = (d.target_user || []).length;
		return n ? `${base}（${n} 人）` : base;
	}
	if (type === 1) {
		const n = (d.target_role || []).length;
		return n ? `${base}（${n} 个角色）` : base;
	}
	if (type === 2) {
		const n = (d.target_dept || []).length;
		return n ? `${base}（${n} 个部门）` : base;
	}
	return base;
}

/** 优先回到进入详情前的管理页地址；否则回到 /notice_manage */
function navigateToManage(mode: 'push' | 'replace' = 'push') {
	const nav = mode === 'replace' ? router.replace.bind(router) : router.push.bind(router);
	const raw = route.query.from;
	if (typeof raw === 'string' && raw.length > 0) {
		try {
			const target = decodeURIComponent(raw);
			if (target.startsWith('/') && !target.startsWith('//')) {
				nav(target).catch(() => {});
				return;
			}
		} catch {
			/* ignore */
		}
	}
	nav({ path: NOTICE_MANAGE_PATH }).catch(() => {});
}

async function loadDetail(noticeId: number) {
	if (!Number.isFinite(noticeId)) {
		ElMessage.error('无效的通知');
		navigateToManage('replace');
		return;
	}
	loading.value = true;
	detail.value = null;
	try {
		const res: any = await api.noticeGetDetail(noticeId);
		detail.value = res.data;
	} catch {
		ElMessage.error('加载详情失败');
		navigateToManage('replace');
	} finally {
		loading.value = false;
	}
}

watch(
	() => route.params.noticeId,
	(nid) => {
		const id = Number(nid);
		loadDetail(id);
	},
	{ immediate: true }
);
</script>

<style scoped lang="scss">
.toolbar {
	margin-bottom: 16px;
}
.detail-wrap {
	min-height: 200px;
}
.detail-head {
	margin-bottom: 16px;
	padding-bottom: 12px;
	border-bottom: 1px solid var(--el-border-color-lighter);
	text-align: center;
}
.detail-title {
	margin: 0 0 10px;
	font-size: 20px;
	font-weight: 600;
	line-height: 1.35;
	text-align: center;
}
.detail-meta {
	display: flex;
	flex-wrap: wrap;
	align-items: center;
	justify-content: center;
	gap: 12px;
	font-size: 13px;
	color: var(--el-text-color-secondary);
}
.meta-item {
	white-space: nowrap;
}
.attachments {
	margin-bottom: 16px;
	padding: 12px 14px;
	background: var(--el-fill-color-light);
	border-radius: var(--el-border-radius-base);
}
.attachments-title {
	font-size: 13px;
	font-weight: 600;
	margin-bottom: 8px;
	color: var(--el-text-color-primary);
}
.attachments-list {
	margin: 0;
	padding-left: 1.2em;
	font-size: 13px;
	line-height: 1.8;
}
.detail-body {
	font-size: 14px;
	line-height: 1.7;
	color: var(--el-text-color-primary);
	min-height: 120px;
}
</style>
