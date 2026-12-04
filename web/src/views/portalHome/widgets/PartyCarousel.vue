<template>
	<div class="party-carousel-widget">
		<!-- 轮播模式（旧首页原样：党委信息始终轮播） -->
		<div class="bulletin-card-body" v-if="showPartyCarousel" v-loading="loading">
			<div
				v-if="rows.length"
				ref="outerRef"
				class="bulletin-cover-marquee-outer"
				:style="outerStyle"
				@mouseenter="paused = true"
				@mouseleave="paused = false"
			>
				<template v-if="rows.length > 1">
					<el-button class="bulletin-cover-nav bulletin-cover-nav--prev" circle type="primary" aria-label="上一张" @click.stop="prev">
						<el-icon><ArrowLeft /></el-icon>
					</el-button>
					<el-button class="bulletin-cover-nav bulletin-cover-nav--next" circle type="primary" aria-label="下一张" @click.stop="next">
						<el-icon><ArrowRight /></el-icon>
					</el-button>
				</template>
				<div class="bulletin-cover-viewport">
					<div ref="trackRef" class="bulletin-cover-marquee-track" :style="trackStyle">
						<ul class="bulletin-cover-marquee-segment">
							<li
								v-for="(row, idx) in rows"
								:key="'pb1-' + (row.id ?? idx)"
								class="bulletin-cover-slide"
								:style="slideItemStyle"
								role="button"
								tabindex="0"
								:title="row.summary || row.title"
								@click="openDetail(row)"
								@keyup.enter="openDetail(row)"
							>
								<div class="bulletin-cover-slide-media">
									<el-image v-if="row.cover" :src="coverSrc(row)" fit="cover" class="bulletin-cover-slide-img" />
									<div v-else class="bulletin-cover-slide-placeholder party-cover-slide-placeholder"></div>
									<el-tag v-if="row.category_name" type="warning" size="small" effect="dark" class="bulletin-cover-slide-cat">
										{{ row.category_name }}
									</el-tag>
								</div>
								<div class="bulletin-cover-slide-cap party-cover-slide-cap">
									<span class="bulletin-cover-slide-title">{{ row.title }}</span>
									<span v-if="row.summary" class="bulletin-cover-slide-sum">{{ row.summary }}</span>
								</div>
							</li>
						</ul>
						<ul v-if="rows.length > 1" class="bulletin-cover-marquee-segment" aria-hidden="true">
							<li
								v-for="(row, idx) in rows"
								:key="'pb2-' + (row.id ?? idx)"
								class="bulletin-cover-slide"
								:style="slideItemStyle"
								role="button"
								tabindex="-1"
								:title="row.summary || row.title"
								@click="openDetail(row)"
							>
								<div class="bulletin-cover-slide-media">
									<el-image v-if="row.cover" :src="coverSrc(row)" fit="cover" class="bulletin-cover-slide-img" />
									<div v-else class="bulletin-cover-slide-placeholder party-cover-slide-placeholder"></div>
									<el-tag v-if="row.category_name" type="warning" size="small" effect="dark" class="bulletin-cover-slide-cat">
										{{ row.category_name }}
									</el-tag>
								</div>
								<div class="bulletin-cover-slide-cap party-cover-slide-cap">
									<span class="bulletin-cover-slide-title">{{ row.title }}</span>
									<span v-if="row.summary" class="bulletin-cover-slide-sum">{{ row.summary }}</span>
								</div>
							</li>
						</ul>
					</div>
				</div>
			</div>
			<div v-else-if="!loading" class="bulletin-empty">
				<el-text type="info" size="small">暂无党委宣传内容</el-text>
			</div>
		</div>
		<!-- 列表模式（旧首页结构原样保留：showPartyCarousel 恒 true，当前不可见） -->
		<div v-else class="bulletin-list-body" v-loading="loading">
			<el-scrollbar v-if="rows.length" class="bulletin-list-scroll">
				<ul class="bulletin-compact-list">
					<li
						v-for="(row, idx) in rows"
						:key="'pcl-' + (row.id ?? idx)"
						class="bulletin-compact-item"
						role="button"
						tabindex="0"
						:title="row.summary || row.title"
						@click="openDetail(row)"
						@keyup.enter="openDetail(row)"
					>
						<div
							class="bulletin-compact-thumb-wrap"
							@mouseenter="hoverPreview.row = row; hoverPreview.visible = true"
							@mouseleave="hoverPreview.visible = false"
						>
							<el-image v-if="row.cover" :src="coverSrc(row)" fit="cover" class="bulletin-compact-thumb" />
							<div v-else class="bulletin-compact-thumb bulletin-compact-thumb--empty"></div>
						</div>
						<div class="bulletin-compact-main">
							<span class="bulletin-compact-title">{{ row.title }}</span>
							<span v-if="listMeta(row)" class="bulletin-compact-meta">{{ listMeta(row) }}</span>
						</div>
						<el-icon class="bulletin-compact-arrow"><ArrowRight /></el-icon>
					</li>
				</ul>
			</el-scrollbar>
			<div v-else-if="!loading" class="bulletin-empty bulletin-empty--compact">
				<el-text type="info" size="small">暂无党委宣传内容</el-text>
			</div>
		</div>
		<!-- 悬浮预览浮层（列表模式缩略图悬停时） -->
		<div
			v-show="hoverPreview.visible && hoverPreview.row?.cover"
			class="cover-hover-preview"
			@mouseenter="hoverPreview.visible = true"
			@mouseleave="hoverPreview.visible = false"
		>
			<el-image :src="coverSrc(hoverPreview.row)" fit="contain" class="cover-hover-preview-img" />
			<span v-if="hoverPreview.row?.title" class="cover-hover-preview-title">{{ hoverPreview.row.title }}</span>
		</div>
	</div>
</template>

<script setup lang="ts">
/**
 * party-carousel：党建园地封面轮播（旧首页中 1 卡片原样剥离，2026-11-05 拍板：模样保持现状）。
 * 数据/跳转/样式与 home/index.vue 一致：partyCommitteePublicHome(limit=50) → 双 segment 无缝轮播
 * → 点击进 PARTY_COMMITTEE_PUBLIC_DETAIL_NAME 详情；列表模式与悬浮预览结构保留（旧首页同样不可见）。
 * 与旧版唯一差异：轮播区高度由 config.coverRatio（默认 16:9）按宽度推出——引擎卡片是内容高度，
 * 旧首页的固定行高不存在，用宽高比保持视觉一致；config.interval 覆盖每张停留毫秒数。
 */
import { computed, onActivated, onBeforeUnmount, onMounted, reactive, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ArrowLeft, ArrowRight } from '@element-plus/icons-vue';
import * as partyCommitteeApi from '/@/views/party_committee/api';
import { PARTY_COMMITTEE_PUBLIC_DETAIL_NAME } from '/@/views/party_committee/routes';
import { getMediaURL } from '/@/utils/baseUrl';
import { useCoverMarquee } from './useCoverMarquee';
import type { PortalWidgetProps } from '/@/types/portalWidget';
import { loadHomeData } from '../homeRequestCache';

const props = defineProps<PortalWidgetProps>();

const router = useRouter();
const route = useRoute();

/** 首页党委宣传预览条数（封面轮播使用）——旧首页常量 PARTY_COMMITTEE_HOME_LIMIT */
const PARTY_COMMITTEE_HOME_LIMIT = 50;

const rows = ref<any[]>([]);
const loading = ref(false);
const paused = ref(false);
const hoverPreview = reactive<{ row: any; visible: boolean }>({ row: null, visible: false });
let initialActivationSkipped = false;

const interval = computed(() => Number(props.config?.interval) || 0);
const marquee = useCoverMarquee({
	getRows: () => rows.value,
	getLoading: () => loading.value,
	getPaused: () => paused.value,
	dwellMs: interval.value || undefined,
});
const { outerRef, trackRef, trackStyle, slideItemStyle, next, prev } = marquee;

// 旧首页原样：党委信息始终轮播
const showPartyCarousel = computed(() => true);

/** 轮播区宽高比（引擎卡片内容高度，用 aspect-ratio 复刻旧视觉；config.coverRatio 默认 16:9） */
const outerStyle = computed(() => {
	const ratio = String(props.config?.coverRatio || '16:9').replace(':', ' / ');
	return { aspectRatio: ratio };
});

async function load(force = false) {
	loading.value = true;
	try {
		const res: any = await loadHomeData(
			'portal-home:party-carousel',
			() => partyCommitteeApi.partyCommitteePublicHome({ limit: PARTY_COMMITTEE_HOME_LIMIT }),
			{ force },
		);
		rows.value = Array.isArray(res?.data) ? res.data : [];
	} catch {
		rows.value = [];
	} finally {
		loading.value = false;
	}
}

function openDetail(row: any) {
	if (row?.id == null) return;
	router
		.push({
			name: PARTY_COMMITTEE_PUBLIC_DETAIL_NAME,
			params: { itemId: String(row.id) },
			query: { from: encodeURIComponent(route.fullPath) },
		})
		.catch(() => {});
}

function coverSrc(row: any) {
	const u = ((row?.cover_url as string) || (row?.cover as string) || '').trim();
	if (!u) return '';
	return getMediaURL(u);
}

function listMeta(row: { category_name?: string; publish_at?: string }) {
	const parts: string[] = [];
	if (row?.category_name) parts.push(String(row.category_name));
	if (row?.publish_at) parts.push(String(row.publish_at));
	return parts.join(' · ');
}

onMounted(() => {
	load();
	marquee.setupResizeObserver();
});
onActivated(() => {
	if (initialActivationSkipped) void load();
	initialActivationSkipped = true;
	marquee.setupResizeObserver();
});
onBeforeUnmount(() => marquee.cleanup());

defineExpose({ reload: () => load(true) });
</script>

<style scoped lang="scss">
/* 样式原样摘自旧首页 home/index.vue（el 变量体系；tokens 迁移随阶段 2 统一处理） */
.party-carousel-widget {
	display: flex;
	flex-direction: column;
}

.bulletin-card-body {
	flex: 1;
	min-height: 0;
	display: flex;
	flex-direction: column;
	gap: 0;
	position: relative;
}

.bulletin-cover-marquee-outer {
	position: relative;
	/* 引擎适配：旧首页卡片有固定行高故 flex:1；引擎卡片是内容高度，改由 aspect-ratio（outerStyle）定高 */
	flex: none;
	min-height: 100px;
	overflow: hidden;
	border-radius: 10px;
	background: var(--el-fill-color-blank);
	border: 1px solid var(--el-border-color-lighter);
}

.bulletin-cover-viewport {
	position: absolute;
	inset: 0;
	overflow: hidden;
}

.bulletin-cover-nav {
	position: absolute;
	top: 50%;
	z-index: 4;
	transform: translateY(-50%);
	opacity: 0.92;
	box-shadow: 0 2px 10px rgba(0, 0, 0, 0.18);
}

.bulletin-cover-nav--prev {
	left: 8px;
}

.bulletin-cover-nav--next {
	right: 8px;
}

.bulletin-cover-marquee-track {
	display: flex;
	flex-direction: row;
	flex-wrap: nowrap;
	width: max-content;
	height: 100%;
	align-items: stretch;
	align-self: stretch;
	will-change: transform;
}

.bulletin-cover-marquee-segment {
	display: flex;
	flex-direction: row;
	flex-wrap: nowrap;
	align-items: stretch;
	height: 100%;
	gap: 0;
	padding: 0;
	margin: 0;
	list-style: none;
	flex-shrink: 0;
	box-sizing: border-box;
}

.bulletin-cover-slide {
	position: relative;
	display: flex;
	flex-direction: column;
	flex-shrink: 0;
	box-sizing: border-box;
	min-width: 0;
	height: 100%;
	border-radius: 0;
	overflow: hidden;
	cursor: pointer;
	box-shadow: none;
	border: none;
	transform: translateZ(0);
	backface-visibility: hidden;

	&:hover {
		opacity: 0.97;
	}

	&:focus-visible {
		outline: 2px solid var(--el-color-primary);
		outline-offset: -2px;
		z-index: 1;
	}
}

.bulletin-cover-slide-media {
	position: relative;
	flex: 1;
	min-height: 0;
	display: flex;
	align-items: center;
	justify-content: center;
	background: radial-gradient(ellipse 120% 100% at 50% 20%, var(--el-fill-color-lighter) 0%, var(--el-fill-color-blank) 52%, var(--el-bg-color-page) 100%);
}

.bulletin-cover-slide-img {
	width: 100%;
	height: 100%;
	display: flex;
	align-items: center;
	justify-content: center;
}

.bulletin-cover-slide-img :deep(.el-image__wrapper) {
	width: 100% !important;
	height: 100% !important;
	display: flex !important;
	align-items: center;
	justify-content: center;
}

.bulletin-cover-slide-img :deep(.el-image__inner) {
	width: 100% !important;
	height: 100% !important;
	object-fit: cover;
	object-position: center;
}

.bulletin-cover-slide-placeholder {
	width: 100%;
	height: 100%;
	background: linear-gradient(
		145deg,
		var(--el-color-primary-light-5) 0%,
		var(--el-color-primary-light-7) 45%,
		var(--el-fill-color-dark) 100%
	);
}

.party-cover-slide-placeholder {
	background: linear-gradient(
		145deg,
		var(--el-color-danger-light-5) 0%,
		var(--el-color-danger-light-7) 45%,
		var(--el-fill-color-dark) 100%
	);
}

.bulletin-cover-slide-cat {
	position: absolute;
	top: 6px;
	left: 6px;
	z-index: 1;
	max-width: calc(100% - 12px);
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}

.bulletin-cover-slide-cap {
	position: relative;
	flex-shrink: 0;
	z-index: 1;
	padding: 8px 10px 9px;
	background: linear-gradient(
		180deg,
		var(--el-color-primary-light-9) 0%,
		var(--el-fill-color-blank) 38%,
		var(--el-bg-color) 100%
	);
	border-top: 1px solid var(--el-color-primary-light-7);
	box-shadow: 0 -1px 0 rgba(0, 0, 0, 0.04);
	display: flex;
	flex-direction: column;
	gap: 2px;
	pointer-events: none;
}

.party-cover-slide-cap {
	background: linear-gradient(
		180deg,
		var(--el-color-danger-light-9) 0%,
		var(--el-fill-color-blank) 38%,
		var(--el-bg-color) 100%
	);
	border-top-color: var(--el-color-danger-light-7);
	padding: 10px 12px;
}

.bulletin-cover-slide-title {
	font-size: 12px;
	font-weight: 600;
	color: var(--el-text-color-primary);
	line-height: 1.25;
	display: -webkit-box;
	line-clamp: 1;
	-webkit-line-clamp: 1;
	-webkit-box-orient: vertical;
	overflow: hidden;
	word-break: break-all;
}

.party-cover-slide-cap .bulletin-cover-slide-title {
	font-size: 14px;
}

.bulletin-cover-slide-sum {
	font-size: 11px;
	line-height: 1.35;
	color: var(--el-text-color-secondary);
	display: -webkit-box;
	line-clamp: 2;
	-webkit-line-clamp: 2;
	-webkit-box-orient: vertical;
	overflow: hidden;
	word-break: break-word;
}

.party-cover-slide-cap .bulletin-cover-slide-sum {
	display: none;
}

.bulletin-empty {
	flex: 1;
	min-height: 0;
	display: flex;
	flex-direction: column;
	align-items: center;
	justify-content: center;
	gap: 4px;
	padding: 12px;
	border-radius: 8px;
	background: var(--el-fill-color-blank);
	border: 1px dashed var(--el-border-color);
}

/* ---------- 紧凑列表（列表模式，旧首页结构保留） ---------- */
.bulletin-list-body {
	flex: 1;
	min-height: 0;
	display: flex;
	flex-direction: column;
}

.bulletin-list-scroll {
	flex: 1;
	min-height: 0;
}

.bulletin-list-scroll :deep(.el-scrollbar__wrap) {
	max-height: none;
}

.bulletin-compact-list {
	list-style: none;
	margin: 0;
	padding: 0;
	display: flex;
	flex-direction: column;
	gap: 0;
}

.bulletin-compact-item {
	display: flex;
	align-items: center;
	gap: 10px;
	padding: 10px 4px;
	border-radius: 8px;
	cursor: pointer;
	transition: background 0.2s ease;
	border-bottom: 1px solid var(--el-border-color-extra-light);

	&:last-child {
		border-bottom: none;
	}

	&:hover {
		background: var(--el-fill-color-light);

		.bulletin-compact-arrow {
			color: var(--el-color-primary);
			transform: translateX(2px);
		}
	}

	&:focus-visible {
		outline: 2px solid var(--el-color-primary);
		outline-offset: 1px;
	}
}

.bulletin-compact-thumb-wrap {
	flex-shrink: 0;
	width: 56px;
	height: 42px;
	border-radius: 6px;
	overflow: hidden;
}

.bulletin-compact-thumb {
	width: 56px;
	height: 42px;
	display: block;
}

.bulletin-compact-thumb--empty {
	background: linear-gradient(
		135deg,
		var(--el-color-primary-light-7) 0%,
		var(--el-fill-color) 100%
	);
}

.bulletin-compact-main {
	flex: 1;
	min-width: 0;
	display: flex;
	flex-direction: column;
	gap: 3px;
}

.bulletin-compact-title {
	font-size: 13px;
	font-weight: 500;
	line-height: 1.4;
	color: var(--el-text-color-primary);
	display: -webkit-box;
	line-clamp: 2;
	-webkit-line-clamp: 2;
	-webkit-box-orient: vertical;
	overflow: hidden;
	word-break: break-all;
}

.bulletin-compact-meta {
	font-size: 11px;
	color: var(--el-text-color-secondary);
	line-height: 1.3;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}

.bulletin-compact-arrow {
	flex-shrink: 0;
	font-size: 14px;
	color: var(--el-text-color-placeholder);
	transition: color 0.2s ease, transform 0.2s ease;
}

.bulletin-empty--compact {
	flex: 1;
	min-height: 0;
}

/* ---------- 悬浮预览浮层 ---------- */
.cover-hover-preview {
	position: fixed;
	z-index: 999;
	top: 50%;
	right: max(18px, calc((100vw - 1440px) / 2 + 18px));
	transform: translateY(-50%);
	width: 280px;
	max-height: 70vh;
	background: rgba(0, 0, 0, 0.82);
	border-radius: 10px;
	box-shadow: 0 8px 32px rgba(0, 0, 0, 0.45);
	display: flex;
	flex-direction: column;
	align-items: center;
	padding: 10px;
	pointer-events: auto;
}

.cover-hover-preview-img {
	width: 100%;
	max-height: 55vh;
	border-radius: 6px;
	overflow: hidden;
}

.cover-hover-preview-title {
	margin-top: 8px;
	color: #fff;
	font-size: 13px;
	font-weight: 500;
	text-align: center;
	line-height: 1.4;
	display: -webkit-box;
	-webkit-line-clamp: 2;
	-webkit-box-orient: vertical;
	overflow: hidden;
}
</style>
