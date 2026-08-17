<template>
	<fs-page>
		<div class="toolbar">
			<el-button @click="navigateToManage()">返回通知管理</el-button>
		</div>

		<div v-loading="loading" class="detail-wrap">
			<article v-if="detail" class="detail-article">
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

				<div class="detail-body">
					<NoticeHtmlContent variant="detail" :html="detail.content || ''" />
				</div>

				<ContentAttachmentsSection
					:attachments="detail.attachments || []"
					:preview-api="api.noticeAttachmentPreview"
				/>
			</article>
		</div>
	</fs-page>
</template>

<script lang="ts" setup name="noticeManageDetail">
import { ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import * as api from '/@/views/inform_notic/api';
import NoticeHtmlContent from '/@/views/inform_notic/components/NoticeHtmlContent.vue';
import ContentAttachmentsSection from '/@/components/contentAttachments/ContentAttachmentsSection.vue';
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
	const labels: Record<number, string> = { 0: '指定用户', 1: '按角色', 2: '按部门', 3: '全员', 4: '指定用户+部门' };
	const base = labels[type ?? 0] ?? '—';
	if (type === 3) return base;
	const userN = (d.target_user || []).length;
	const roleN = (d.target_role || []).length;
	const deptN = (d.target_dept || []).length;
	const parts: string[] = [];
	if (type === 0 || type === 4) {
		if (userN) parts.push(`${userN} 人`);
	}
	if (type === 1 || type === 4) {
		if (roleN) parts.push(`${roleN} 个角色`);
	}
	if (type === 2 || type === 4) {
		if (deptN) parts.push(`${deptN} 个部门`);
	}
	return parts.length ? `${base}（${parts.join('，')}）` : base;
}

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
		loadDetail(Number(nid));
	},
	{ immediate: true }
);
</script>
