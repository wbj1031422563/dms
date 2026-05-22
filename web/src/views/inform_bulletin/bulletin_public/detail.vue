<template>
	<fs-page>
		<div class="toolbar">
			<el-button @click="navigateToList()">返回宣传栏</el-button>
			<el-button v-if="detail?.link_url" type="primary" @click="openLink">打开外链</el-button>
		</div>

		<div v-loading="loading" class="detail-wrap">
			<template v-if="detail">
				<div class="detail-head">
					<h2 class="detail-title">{{ detail.title }}</h2>
					<div class="detail-meta">
						<el-tag v-if="detail.category_name" type="info" size="small">{{ detail.category_name }}</el-tag>
						<span class="meta-item">发布时间：{{ detail.publish_at || '—' }}</span>
						<span v-if="detail.expire_at" class="meta-item">有效期至：{{ detail.expire_at }}</span>
						<span v-if="detail.creator_name" class="meta-item">创建人：{{ detail.creator_name }}</span>
					</div>
					<p v-if="detail.summary" class="detail-summary">{{ detail.summary }}</p>
				</div>

				<div v-if="detail.content" class="detail-body">
					<NoticeHtmlContent :html="detail.content || ''" />
				</div>
				<div v-else-if="detail.link_url" class="detail-empty">暂无正文，请使用「打开外链」查看。</div>
				<div v-else class="detail-empty">暂无正文。</div>
			</template>
		</div>
	</fs-page>
</template>

<script lang="ts" setup name="bulletinPublicDetail">
import { ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import * as api from '/@/views/inform_bulletin/api';
import NoticeHtmlContent from '/@/views/inform_notic/components/NoticeHtmlContent.vue';
import { BULLETIN_PUBLIC_PATH } from '/@/views/inform_bulletin/routes';

const route = useRoute();
const router = useRouter();

const loading = ref(false);
const detail = ref<any>(null);

/** 优先回到进入详情前的列表地址；否则回到 `/bulletin_public`（可能为前端注入的兜底路由） */
function navigateToList(mode: 'push' | 'replace' = 'push') {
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
	nav({ path: BULLETIN_PUBLIC_PATH }).catch(() => {});
}

function openLink() {
	const u = (detail.value?.link_url || '').trim();
	if (!u) return;
	window.open(u, '_blank', 'noopener,noreferrer');
}

async function loadDetail(id: number) {
	if (!Number.isFinite(id)) {
		ElMessage.error('无效的宣传条目');
		navigateToList('replace');
		return;
	}
	loading.value = true;
	detail.value = null;
	try {
		const res: any = await api.bulletinPublicGetDetail(id);
		detail.value = res.data;
	} catch {
		ElMessage.error('加载失败');
		navigateToList('replace');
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
	display: flex;
	gap: 8px;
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
	line-height: 1.6;
}
.detail-body {
	font-size: 14px;
	line-height: 1.7;
	color: var(--el-text-color-primary);
	min-height: 120px;
}
.detail-empty {
	text-align: center;
	color: var(--el-text-color-secondary);
	padding: 24px;
}
</style>
