<template>
	<div v-loading="loading" class="article-list">
		<PortalWidgetScroll class="article-list__scroll" aria-label="文章列表">
			<template v-if="rows.length">
				<div v-for="(row, idx) in rows" :key="row.id || idx" class="article-list__item" @click="onOpen(row)">
					<span class="article-list__dot" />
					<span class="article-list__title" :title="rowTitle(row)">{{ rowTitle(row) }}</span>
					<span class="article-list__date">{{ rowDate(row) }}</span>
				</div>
			</template>
			<el-empty v-else-if="!loading" description="暂无内容" :image-size="48" />
		</PortalWidgetScroll>
	</div>
</template>

<script setup lang="ts">
/**
 * article-list：一类型吃多卡片（资讯快报/通知公告/日常贴士），config.dataSource 区分数据源。
 * 数据源函数与旧首页一致（home/index.vue 1232~1398 行核实）。
 */
import { onMounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import * as noticeApi from '/@/views/inform_notic/api';
import * as bulletinApi from '/@/views/inform_bulletin/api';
import * as dailyTipsApi from '/@/views/daily_tips/api';
import { NOTICE_INBOX_DETAIL_NAME } from '/@/views/inform_notic/routes';
import { BULLETIN_PUBLIC_DETAIL_NAME } from '/@/views/inform_bulletin/routes';
import { DAILY_TIPS_CENTER_DETAIL_NAME } from '/@/views/daily_tips/routes';
import type { PortalWidgetProps } from '/@/types/portalWidget';
import PortalWidgetScroll from './PortalWidgetScroll.vue';

const props = defineProps<PortalWidgetProps>();

const router = useRouter();
const route = useRoute();
const loading = ref(false);
const rows = ref<any[]>([]);

const loaders: Record<string, (count: number) => Promise<any>> = {
	inform_notic: (count) => noticeApi.inboxGetList({ page: 1, limit: count, notice_type: 'normal' } as Record<string, unknown>),
	inform_bulletin: (count) => bulletinApi.bulletinPublicHome({ limit: count }),
	daily_tips: (count) => dailyTipsApi.dailyTipsHome({ limit: count }),
};

function normalize(res: any): any[] {
	const d = res?.data ?? res;
	if (Array.isArray(d)) return d;
	if (Array.isArray(d?.records)) return d.records;
	if (Array.isArray(d?.list)) return d.list;
	if (Array.isArray(d?.results)) return d.results;
	return [];
}

function rowTitle(row: any): string {
	return row?.title || row?.name || row?.subject || row?.notice_title || '-';
}

function rowDate(row: any): string {
	const raw = row?.publish_date || row?.create_datetime || row?.publish_start || '';
	return raw ? String(raw).slice(5, 10) : '';
}

async function load() {
	const ds = props.config?.dataSource || 'inform_notic';
	const count = Number(props.config?.count) || 8;
	const loader = loaders[ds];
	if (!loader) return;
	loading.value = true;
	try {
		rows.value = normalize(await loader(count)).slice(0, count);
	} catch (e) {
		rows.value = [];
	} finally {
		loading.value = false;
	}
}

function onOpen(row: any) {
	const ds = props.config?.dataSource || 'inform_notic';
	const from = encodeURIComponent(route.fullPath);
	if (ds === 'inform_bulletin') {
		if (row?.id == null) return;
		router.push({ name: BULLETIN_PUBLIC_DETAIL_NAME, params: { bulletinId: String(row.id) }, query: { from } }).catch(() => {});
		return;
	}
	if (ds === 'daily_tips') {
		if (row?.id == null) return;
		router.push({ name: DAILY_TIPS_CENTER_DETAIL_NAME, params: { tipId: String(row.id) }, query: { from } }).catch(() => {});
		return;
	}
	if (row?.notice == null) return;
	router.push({ name: NOTICE_INBOX_DETAIL_NAME, params: { noticeId: String(row.notice) }, query: { from } }).catch(() => {});
}

onMounted(load);
defineExpose({ reload: load });
</script>

<style scoped>
.article-list__item {
	display: flex;
	align-items: center;
	gap: var(--dms-space-2);
	padding: var(--dms-space-2) 0;
	cursor: pointer;
	border-bottom: 1px dashed var(--dms-line-lighter);
}
.article-list__scroll {
	max-height: 300px;
}
.article-list__item:last-child {
	border-bottom: none;
}
.article-list__dot {
	width: 6px;
	height: 6px;
	border-radius: 50%;
	background: var(--dms-color-primary);
	flex-shrink: 0;
}
.article-list__title {
	flex: 1;
	min-width: 0;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
	font-size: var(--dms-font-md);
	color: var(--dms-text-regular);
}
.article-list__item:hover .article-list__title {
	color: var(--dms-color-primary);
}
.article-list__date {
	font-size: var(--dms-font-xs);
	color: var(--dms-text-secondary);
	flex-shrink: 0;
}
</style>
