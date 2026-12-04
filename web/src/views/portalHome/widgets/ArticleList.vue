<template>
	<div v-loading="loading" class="article-list" :class="{ 'article-list--compact': compact }" :aria-busy="loading">
		<el-tabs v-if="source === 'inform_notic'" v-model="noticeTab" class="article-list__tabs">
			<el-tab-pane label="紧急未读" name="urgent" />
			<el-tab-pane label="普通未读" name="normal_unread" />
			<el-tab-pane label="已读" name="read" />
		</el-tabs>
		<PortalWidgetScroll ref="scrollRef" class="article-list__scroll" :max-height="maxHeight" :aria-label="listLabel">
			<button
				v-for="(row, idx) in rows"
				:key="row.id ?? idx"
				type="button"
				class="article-list__item"
				:class="{ 'article-list__item--unread': row.read_status === 'unread' }"
				:title="rowTitle(row)"
				@click="onOpen(row)"
			>
				<span class="article-list__dot" />
				<span class="article-list__title">{{ rowTitle(row) }}</span>
				<el-tag v-if="row.notice_type === 'urgent'" size="small" type="danger">紧急</el-tag>
				<span class="article-list__date">{{ rowDate(row) }}</span>
			</button>
			<el-empty v-if="!rows.length && !loading && !failure" :description="emptyText" :image-size="48" />
		</PortalWidgetScroll>
		<div v-if="failure" class="article-list__failure" role="alert">
			<span>{{ failureMessage }}</span>
			<el-button v-if="failure !== 'forbidden' && source" link type="primary" @click="retry">重试</el-button>
		</div>
		<div v-if="rows.length" class="article-list__footer">
			<span class="article-list__count" role="status">已加载 {{ rows.length }}{{ total == null ? '' : ` / ${total}` }} 条</span>
			<el-button v-if="hasNext && !reachedLimit && !legacyLimited" link type="primary" :disabled="loading" @click="loadPage(false)"
				>加载更多</el-button
			>
			<el-button v-if="reachedLimit || legacyLimited" link type="primary" @click="viewAll">查看完整列表</el-button>
		</div>
	</div>
</template>

<script setup lang="ts">
import { computed, nextTick, onActivated, onBeforeUnmount, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { getPortalArticles, type ArticleSource, type NoticeTab, type PortalArticleRow } from '/@/api/portalArticles';
import { NOTICE_INBOX_DETAIL_NAME, NOTICE_INBOX_PATH } from '/@/views/inform_notic/routes';
import { BULLETIN_PUBLIC_DETAIL_NAME, BULLETIN_PUBLIC_PATH } from '/@/views/inform_bulletin/routes';
import { DAILY_TIPS_CENTER_DETAIL_NAME, DAILY_TIPS_CENTER_PATH } from '/@/views/daily_tips/routes';
import type { PortalWidgetProps } from '/@/types/portalWidget';
import PortalWidgetScroll from './PortalWidgetScroll.vue';
import { loadHomeData } from '../homeRequestCache';

const props = defineProps<PortalWidgetProps>();
const router = useRouter();
const route = useRoute();
const loading = ref(false);
const rows = ref<PortalArticleRow[]>([]);
const noticeTab = ref<NoticeTab>('urgent');
const page = ref(0);
const total = ref<number>();
const hasNext = ref(false);
const legacyLimited = ref(false);
const failure = ref<'' | 'error' | 'forbidden'>('');
const failureMessage = ref('');
const scrollRef = ref<InstanceType<typeof PortalWidgetScroll>>();
let requestVersion = 0;
let activatedOnce = false;
let lastLoadedKey = '';
let lastLoadedAt = 0;
const MAX_ITEMS = 200;
const MAX_PAGES = 20;

function bounded(value: unknown, fallback: number, min: number, max: number) {
	const parsed = typeof value === 'number' || typeof value === 'string' ? Number(value) : NaN;
	return Number.isFinite(parsed) ? Math.min(max, Math.max(min, Math.floor(parsed))) : fallback;
}
const source = computed(() => {
	const value = props.config?.dataSource ?? 'inform_notic';
	return ['inform_notic', 'inform_bulletin', 'daily_tips'].includes(String(value)) ? (value as ArticleSource) : undefined;
});
const pageSize = computed(() => bounded(props.config?.count, 8, 1, 20));
const maxHeight = computed(() => bounded(props.config?.maxHeight, 240, 120, 600));
const compact = computed(() => props.config?.compact !== false);
const reachedLimit = computed(() => hasNext.value && (rows.value.length >= MAX_ITEMS || page.value >= MAX_PAGES));
const listLabel = computed(() =>
	source.value === 'inform_notic'
		? `通知公告：${noticeTab.value === 'urgent' ? '紧急未读' : noticeTab.value === 'read' ? '已读' : '普通未读'}`
		: source.value === 'daily_tips'
		? '日常贴士'
		: '资讯快报'
);
const emptyText = computed(() =>
	source.value === 'inform_notic'
		? `暂无${noticeTab.value === 'urgent' ? '紧急未读' : noticeTab.value === 'read' ? '已读记录' : '普通未读'}`
		: '暂无内容'
);

function rowTitle(row: PortalArticleRow) {
	return String(row.title || row.name || row.subject || row.notice_title || '-');
}
function rowDate(row: PortalArticleRow) {
	return String(row.publish_at || row.publish_date || row.publish_start || row.create_datetime || '').slice(5, 10);
}

async function loadPage(reset: boolean, force = false) {
	if (!reset && (loading.value || !hasNext.value || reachedLimit.value || legacyLimited.value)) return;
	const version = ++requestVersion;
	const currentSource = source.value;
	const nextPage = reset ? 1 : page.value + 1;
	const requestKey = `${currentSource || 'unknown'}:${nextPage}:${pageSize.value}:${noticeTab.value}`;
	// Keep-alive 激活、布局刷新或父级重排都可能再次触发初始化。
	// 10 秒内已经成功加载过的首屏不再清空列表，避免“空一下再回来”的闪动。
	if (reset && !force && lastLoadedKey === requestKey && Date.now() - lastLoadedAt < 10000) return;
	failure.value = '';
	if (reset) {
		rows.value = [];
		page.value = 0;
		total.value = undefined;
		hasNext.value = false;
		legacyLimited.value = false;
	}
	if (!currentSource) {
		failure.value = 'error';
		failureMessage.value = '暂不支持该内容来源，请联系管理员检查配置。';
		loading.value = false;
		return;
	}
	loading.value = true;
	try {
		const result = await loadHomeData(
			`portal-home:articles:${currentSource}:${nextPage}:${pageSize.value}:${noticeTab.value}`,
			() => getPortalArticles(currentSource, nextPage, pageSize.value, noticeTab.value),
			{ force },
		);
		if (version !== requestVersion) return;
		const seen = new Set(rows.value.map((row) => row.id).filter((id) => id != null));
		const incoming = result.items.filter((row) => {
			if (row.id == null) return true;
			if (seen.has(row.id)) return false;
			seen.add(row.id);
			return true;
		});
		const repeatedPage = nextPage > 1 && result.items.length > 0 && incoming.length === 0;
		rows.value = [...rows.value, ...incoming].slice(0, MAX_ITEMS);
		page.value = nextPage;
		total.value = result.total;
		hasNext.value = result.hasNext && !repeatedPage;
		legacyLimited.value = result.legacyLimited || repeatedPage;
		lastLoadedKey = requestKey;
		lastLoadedAt = Date.now();
		if (reset) await nextTick(() => scrollRef.value?.scrollToTop());
	} catch (error: unknown) {
		if (version !== requestVersion) return;
		const denied =
			(error as { response?: { status?: number }; code?: number })?.response?.status === 403 || (error as { code?: number })?.code === 403;
		failure.value = denied ? 'forbidden' : 'error';
		failureMessage.value = denied
			? '无权查看该内容，请联系管理员确认权限。'
			: reset
			? '内容加载失败，请重试。'
			: '后续内容加载失败，已加载内容仍可查看。';
	} finally {
		if (version === requestVersion) loading.value = false;
	}
}
function reload(force = false) {
	return loadPage(true, force);
}
function retry() {
	return loadPage(!rows.value.length, true);
}
function viewAll() {
	const path = source.value === 'inform_bulletin' ? BULLETIN_PUBLIC_PATH : source.value === 'daily_tips' ? DAILY_TIPS_CENTER_PATH : NOTICE_INBOX_PATH;
	router.push(path).catch(() => {});
}
function onOpen(row: PortalArticleRow) {
	const from = encodeURIComponent(route.fullPath);
	if (source.value === 'inform_bulletin' && row.id != null) {
		router.push({ name: BULLETIN_PUBLIC_DETAIL_NAME, params: { bulletinId: String(row.id) }, query: { from } }).catch(() => {});
	} else if (source.value === 'daily_tips' && row.id != null) {
		router.push({ name: DAILY_TIPS_CENTER_DETAIL_NAME, params: { tipId: String(row.id) }, query: { from } }).catch(() => {});
	} else if (source.value === 'inform_notic' && row.notice != null) {
		router.push({ name: NOTICE_INBOX_DETAIL_NAME, params: { noticeId: String(row.notice) }, query: { from } }).catch(() => {});
	}
}

watch(() => [source.value, pageSize.value, noticeTab.value], () => void reload(), { immediate: true });
onActivated(() => {
	if (activatedOnce) void reload();
	activatedOnce = true;
});
onBeforeUnmount(() => {
	requestVersion++;
});
defineExpose({ reload: () => reload(true) });
</script>

<style scoped>
.article-list__tabs :deep(.el-tabs__header) {
	margin: 0 0 var(--dms-space-2);
}
.article-list__tabs :deep(.el-tabs__item) {
	font-size: var(--dms-font-sm);
	padding: 0 var(--dms-space-3);
}
.article-list__item {
	display: flex;
	align-items: center;
	width: 100%;
	text-align: left;
	gap: var(--dms-space-2);
	padding: var(--dms-space-3) 0;
	background: none;
	border: 0;
	border-bottom: 1px dashed var(--dms-line-lighter);
	cursor: pointer;
	font: inherit;
}
.article-list--compact .article-list__item {
	padding: var(--dms-space-2) 0;
}
.article-list__item:last-child {
	border-bottom: none;
}
.article-list__dot {
	width: var(--dms-space-1);
	height: var(--dms-space-1);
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
.article-list__item:focus-visible {
	outline: 2px solid var(--dms-color-primary);
	outline-offset: -2px;
}
.article-list__item--unread .article-list__title {
	font-weight: var(--dms-card-header-weight);
}
.article-list__date,
.article-list__count {
	font-size: var(--dms-font-xs);
	color: var(--dms-text-secondary);
	flex-shrink: 0;
}
.article-list__footer,
.article-list__failure {
	display: flex;
	align-items: center;
	justify-content: space-between;
	flex-wrap: wrap;
	gap: var(--dms-space-2);
	margin-top: var(--dms-space-2);
}
.article-list__failure {
	font-size: var(--dms-font-sm);
	color: var(--dms-color-warning);
}
</style>
