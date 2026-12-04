<template>
	<div class="bi-report-widget">
		<PortalWidgetScroll class="bi-report-widget__scroll" :max-height="300" aria-label="BI 报表列表" v-loading="loading">
			<ul v-if="rows.length" class="sso-app-grid" aria-label="BI 报表">
				<li v-for="(row, idx) in rows" :key="'bi-' + (row.id ?? idx)">
					<a class="sso-app-tile" href="#" :title="row.name" @click.prevent="openItem(row)">
						<span class="sso-app-tile-icon" aria-hidden="true">
							<img v-if="row.icon_image" :src="iconImageSrc(row.icon_image)" class="sso-app-tile-custom-icon" alt="" />
							<el-icon v-else><component :is="iconOf(row.icon)" /></el-icon>
						</span>
						<span class="sso-app-tile-name">{{ row.name || '—' }}</span>
					</a>
				</li>
			</ul>
			<div v-else-if="!loading" class="home-tile-empty">
				<el-text type="info" size="small">暂无已授权的报表</el-text>
			</div>
		</PortalWidgetScroll>
	</div>
</template>

<script setup lang="ts">
/**
 * bi-report-list：智析看板磁贴（旧首页左 2 卡片原样剥离，2026-11-05 拍板：模样保持现状）。
 * 数据/跳转与 home/index.vue 一致：getBiReportAuthorizedList() 全量 → 3 列磁贴 → openBiReportEmbedInNewTab(id)。
 * 与旧版两处工程化差异（视觉零影响）：
 *   1. 动态图标由字符串名改显式映射（script setup 无法局部注册组件），未知图标回退 DataAnalysis；
 *   2. 列表区加 max-height 滚动（旧首页卡片有固定行高内滚，引擎卡片是内容高度，封顶保持版式）。
 */
import { onActivated, onMounted, ref } from 'vue';
import { ElMessage } from 'element-plus';
import { Collection, DataAnalysis, Grid, Histogram, Monitor, Platform, Postcard, TrendCharts } from '@element-plus/icons-vue';
import { GetAuthorizedList as getBiReportAuthorizedList } from '/@/views/bi_report/biReportViewer/api';
import { openBiReportEmbedInNewTab } from '/@/views/bi_report/routes';
import { getMediaURL } from '/@/utils/baseUrl';
import type { PortalWidgetProps } from '/@/types/portalWidget';
import PortalWidgetScroll from './PortalWidgetScroll.vue';
import { loadHomeData } from '../homeRequestCache';

defineProps<PortalWidgetProps>();

const loading = ref(false);
const rows = ref<{ id: number; name: string; iframe_url: string; icon?: string; icon_image?: string }[]>([]);
let initialActivationSkipped = false;

/** 旧首页 Options API 注册的图标集；数据里的 row.icon 字符串在此映射，未知回退 DataAnalysis */
const iconMap: Record<string, any> = { Collection, DataAnalysis, Grid, Histogram, Monitor, Platform, Postcard, TrendCharts };
const iconOf = (name?: string) => iconMap[name || ''] || DataAnalysis;

async function load(force = false) {
	loading.value = true;
	try {
		const res: any = await loadHomeData('portal-home:bi-report-list', () => getBiReportAuthorizedList(), { force });
		const list = res?.data ?? [];
		rows.value = Array.isArray(list) ? list : [];
	} catch {
		rows.value = [];
	} finally {
		loading.value = false;
	}
}

function openItem(row: { id: number; name: string; iframe_url: string }) {
	if (row?.id == null) {
		ElMessage.warning(`「${row?.name || '报表'}」暂无访问地址`);
		return;
	}
	openBiReportEmbedInNewTab(row.id);
}

function iconImageSrc(url?: string) {
	const u = (url || '').trim();
	if (!u) return '';
	return getMediaURL(u);
}

onMounted(load);
onActivated(() => {
	if (initialActivationSkipped) void load();
	initialActivationSkipped = true;
});

defineExpose({ reload: () => load(true) });
</script>

<style scoped lang="scss">
/* 样式原样摘自旧首页 home/index.vue（el 变量体系；tokens 迁移随阶段 2 统一处理） */
.bi-report-widget {
	display: flex;
	flex-direction: column;
}

.bi-report-widget__scroll :deep(.el-scrollbar__wrap) {
	overflow-x: hidden;
}

.home-tile-empty {
	padding: 12px 4px 16px;
	text-align: center;
}

.sso-app-grid {
	list-style: none;
	margin: 0;
	padding: 0 2px 4px 0;
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 8px;
	align-content: start;
}

/* ===== 精美卡片 ===== */
.sso-app-tile {
	position: relative;
	display: flex;
	flex-direction: column;
	align-items: center;
	justify-content: center;
	gap: 7px;
	width: 100%;
	box-sizing: border-box;
	padding: 12px 6px 10px;
	border-radius: 14px;
	background: var(--el-bg-color);
	border: 1.5px solid transparent;
	text-decoration: none;
	color: var(--el-text-color-primary);
	transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
	cursor: pointer;
	overflow: hidden;
	/* 底部渐变条 */
	&::after {
		content: '';
		position: absolute;
		bottom: 0;
		left: 15%;
		width: 70%;
		height: 3px;
		border-radius: 3px 3px 0 0;
		background: var(--tile-accent, #409eff);
		opacity: 0.45;
		transition: all 0.25s ease;
	}
	&:hover {
		border-color: var(--tile-accent, #409eff);
		box-shadow: 0 4px 18px rgba(var(--tile-accent-r, 64), var(--tile-accent-g, 158), var(--tile-accent-b, 255), 0.18);
		transform: translateY(-2px);
		&::after {
			opacity: 0.85;
			width: 85%;
			left: 7.5%;
		}
		.sso-app-tile-icon {
			transform: scale(1.08);
		}
	}
	&:focus-visible {
		outline: 2px solid var(--el-color-primary);
		outline-offset: 2px;
	}
}

/* custom uploaded icon */
.sso-app-tile-custom-icon {
	width: 100%;
	height: 100%;
	border-radius: 50%;
	object-fit: cover;
}

/* ===== 圆形图标容器 ===== */
.sso-app-tile-icon {
	display: flex;
	align-items: center;
	justify-content: center;
	width: 38px;
	height: 38px;
	border-radius: 50%;
	background: color-mix(in srgb, var(--tile-accent, #409eff) 12%, transparent);
	color: var(--tile-accent, #409eff);
	flex-shrink: 0;
	transition: transform 0.25s ease;
	.el-icon {
		font-size: 19px;
	}
}

/* ===== 名称文字 ===== */
.sso-app-tile-name {
	font-size: 12px;
	font-weight: 600;
	line-height: 1.3;
	text-align: center;
	display: -webkit-box;
	line-clamp: 2;
	-webkit-line-clamp: 2;
	-webkit-box-orient: vertical;
	overflow: hidden;
	max-width: 100%;
	color: var(--el-text-color-regular);
}
</style>
