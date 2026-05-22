<template>
	<fs-page>
		<div class="toolbar">
			<el-button @click="navigateBack">返回</el-button>
		</div>

		<div v-loading="loading" class="detail-wrap">
			<template v-if="detail">
				<div class="detail-head">
					<h2 class="detail-title">{{ detail.title }}</h2>
					<div class="detail-meta">
						<el-tag :type="detailStatusTagType" size="small">{{ detailStatusLabel }}</el-tag>
						<el-tag v-if="detail.category_name" type="success" size="small">{{ detail.category_name }}</el-tag>
						<span class="meta-item">发布时间：{{ detail.publish_at || '—' }}</span>
						<span v-if="detail.expire_at" class="meta-item">过期：{{ detail.expire_at }}</span>
						<span class="meta-item">首页：{{ detail.show_on_home ? '是' : '否' }}</span>
						<span class="meta-item">权重：{{ detail.weight ?? 0 }}</span>
						<span v-if="detail.creator_name" class="meta-item">创建人：{{ detail.creator_name }}</span>
					</div>
					<p v-if="detail.summary" class="detail-summary">{{ detail.summary }}</p>
					<p v-if="detail.link_url" class="detail-link">
						<el-link :href="detail.link_url" target="_blank" type="primary">外链</el-link>
					</p>
				</div>

				<div v-if="detail.content" class="detail-body">
					<NoticeHtmlContent :html="detail.content || ''" />
				</div>
			</template>
		</div>
	</fs-page>
</template>

<script lang="ts" setup name="bulletinManageDetail">
import { computed, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import * as api from '/@/views/inform_bulletin/api';
import { displayBulletinManageStatus } from '/@/views/inform_bulletin/bulletinStatusDisplay';
import NoticeHtmlContent from '/@/views/inform_notic/components/NoticeHtmlContent.vue';
import { BULLETIN_MANAGE_PATH } from '/@/views/inform_bulletin/routes';

const route = useRoute();
const router = useRouter();

const loading = ref(false);
const detail = ref<any>(null);

function statusLabel(s: string) {
	const m: Record<string, string> = {
		draft: '草稿',
		published: '已发布',
		offline: '已下架',
		archived: '已归档',
	};
	return m[s] || s;
}

const detailStatusLabel = computed(() => {
	const d = detail.value;
	if (!d) return '';
	return displayBulletinManageStatus(d, statusLabel);
});

const detailStatusTagType = computed(() => (detailStatusLabel.value === '已过期' ? 'warning' : 'info'));

function navigateBack(mode: 'push' | 'replace' = 'push') {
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
	nav({ path: BULLETIN_MANAGE_PATH }).catch(() => {});
}

async function loadDetail(id: number) {
	if (!Number.isFinite(id)) {
		ElMessage.error('无效的记录');
		navigateBack('replace');
		return;
	}
	loading.value = true;
	detail.value = null;
	try {
		const res: any = await api.bulletinAdminGetDetail(id);
		detail.value = res.data;
	} catch {
		ElMessage.error('加载失败');
		navigateBack('replace');
	} finally {
		loading.value = false;
	}
}

watch(
	() => route.params.bulletinId,
	(id) => {
		loadDetail(Number(id));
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
.detail-summary {
	margin: 12px 0 0;
	text-align: center;
	color: var(--el-text-color-regular);
	font-size: 14px;
}
.detail-link {
	margin: 8px 0 0;
	text-align: center;
}
.detail-body {
	font-size: 14px;
	line-height: 1.7;
	min-height: 120px;
}
</style>
