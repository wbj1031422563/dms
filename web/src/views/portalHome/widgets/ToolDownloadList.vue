<template>
	<div class="tool-sw-widget">
		<div class="tool-sw-home-pane tool-sw-home-pane--card" v-loading="loading">
			<PortalWidgetScroll class="tool-sw-home-scroll" aria-label="工具软件下载列表">
				<ul v-if="rows.length" class="tool-sw-home-list">
					<li v-for="(row, idx) in rows" :key="'ts-' + (row.id ?? idx)" class="tool-sw-home-item">
						<div class="tool-sw-home-main">
							<div class="tool-sw-home-title-row">
								<el-icon class="tool-sw-home-file-icon"><Files /></el-icon>
								<span class="tool-sw-home-name" :title="row.name">{{ row.name || '—' }}</span>
							</div>
							<span v-if="showVersion && row.version" class="tool-sw-home-meta">版本 {{ row.version }}</span>
						</div>
						<el-button
							type="primary"
							size="small"
							round
							class="tool-sw-home-dl-btn"
							:disabled="!toolRowDownloadable(row)"
							@click.stop="onDownload(row)"
						>
							<el-icon style="margin-right: 3px"><Download /></el-icon>下载
						</el-button>
					</li>
				</ul>
				<div v-else-if="!loading" class="tool-sw-home-empty">
					<el-icon class="tool-sw-home-empty-icon"><Download /></el-icon>
					<el-text type="info" size="small">暂无可下载的工具软件</el-text>
				</div>
			</PortalWidgetScroll>
		</div>
	</div>
</template>

<script setup lang="ts">
/**
 * tool-download-list：工具软件下载列表（旧首页右 3 卡片原样剥离，2026-11-05 拍板：模样保持现状）。
 * 数据/下载与 home/index.vue 一致：toolSoftwareGetList(status=1, limit=20) → 列表；
 * 单文件直链新窗口下载，多文件走 DownloadToolAllBundle 打包 zip（含 content-disposition 文件名解析
 * 与 JSON 错误体识别）。
 * 与旧版差异：config.showVersion 可关版本号（默认 true 与旧版一致）；config.count 覆盖条数（默认 20 与旧版一致）。
 */
import { computed, onActivated, onMounted, ref } from 'vue';
import { ElMessage } from 'element-plus';
import { Download, Files } from '@element-plus/icons-vue';
import { GetList as toolSoftwareGetList, DownloadToolAllBundle } from '/@/views/tool_software/api';
import type { PortalWidgetProps } from '/@/types/portalWidget';
import PortalWidgetScroll from './PortalWidgetScroll.vue';
import { loadHomeData } from '../homeRequestCache';

const props = defineProps<PortalWidgetProps>();

/** 首页工具软件下载预览条数——旧首页常量 TOOL_SOFTWARE_HOME_LIMIT */
const TOOL_SOFTWARE_HOME_LIMIT = 20;

const loading = ref(false);
const rows = ref<any[]>([]);
let initialActivationSkipped = false;

const showVersion = computed(() => props.config?.showVersion !== false);
const limit = computed(() => Number(props.config?.count) || TOOL_SOFTWARE_HOME_LIMIT);

async function load(force = false) {
	loading.value = true;
	try {
		const res: any = await loadHomeData(
			`portal-home:tool-download-list:${limit.value}`,
			() => toolSoftwareGetList({ page: 1, limit: limit.value, status: 1 } as Record<string, unknown>),
			{ force },
		);
		rows.value = Array.isArray(res?.data) ? res.data : [];
	} catch {
		rows.value = [];
	} finally {
		loading.value = false;
	}
}

function toolRowDownloadable(row: any): boolean {
	return !!(row?.download_url || (Array.isArray(row?.files) && row.files.length > 0));
}

async function onDownload(row: any) {
	const files = row?.files || [];
	if (files.length <= 1) {
		const u = row?.download_url || files[0]?.file_url || files[0]?.download_url;
		if (u) {
			window.open(u, '_blank', 'noopener,noreferrer');
			return;
		}
		ElMessage.warning('暂无可下载文件');
		return;
	}
	try {
		const res = await DownloadToolAllBundle(row.id);
		const ct = (res.headers['content-type'] || '').toLowerCase();
		if (ct.includes('application/json')) {
			const text = await (res.data as Blob).text();
			let msg = '下载失败';
			try {
				const j = JSON.parse(text);
				msg = j.msg || msg;
			} catch {
				/* ignore */
			}
			ElMessage.error(msg);
			return;
		}
		let fileName = `${row.name || 'tool'}_${row.version || ''}_all.zip`.replace(/\s+/g, '_');
		const cd = res.headers['content-disposition'];
		if (cd) {
			const m = cd.match(/filename\*=UTF-8''([^;\s]+)|filename="?([^";]+)"?/i);
			if (m) {
				try {
					fileName = decodeURIComponent((m[1] || m[2] || fileName).replace(/['"]/g, ''));
				} catch {
					fileName = (m[2] || fileName).replace(/['"]/g, '');
				}
			}
		}
		const blob = new Blob([res.data]);
		const elink = document.createElement('a');
		elink.download = fileName;
		elink.style.display = 'none';
		elink.href = URL.createObjectURL(blob);
		document.body.appendChild(elink);
		elink.click();
		URL.revokeObjectURL(elink.href);
		document.body.removeChild(elink);
	} catch (e: any) {
		const resp = e?.response;
		if (resp?.data instanceof Blob) {
			try {
				const text = await resp.data.text();
				const j = JSON.parse(text);
				ElMessage.error(j.msg || '下载失败');
				return;
			} catch {
				/* ignore */
			}
		}
		ElMessage.error(e?.message || '下载失败');
	}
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
.tool-sw-widget {
	--home-split-row-h: 44px;
	display: flex;
	flex-direction: column;
}

.tool-sw-home-pane--card {
	flex: 1;
	min-height: 0;
}

.tool-sw-home-scroll {
	flex: 1;
	min-height: 0;
	height: 100%;
	/* 引擎适配：旧首页卡片固定行高内滚；引擎卡片内容高度，封顶保持版式 */
	max-height: 320px;
}

.tool-sw-home-scroll :deep(.el-scrollbar__wrap) {
	height: 100%;
	max-height: none;
}

.tool-sw-home-scroll :deep(.el-scrollbar__view) {
	min-height: 100%;
	display: flex;
	flex-direction: column;
}

.tool-sw-home-list {
	list-style: none;
	margin: 0;
	padding: 0;
	flex: 1;
	min-height: 100%;
	box-sizing: border-box;
	display: flex;
	flex-direction: column;
	gap: 6px;
}

.tool-sw-home-item {
	display: flex;
	flex-direction: row;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	flex: 1 0 auto;
	min-height: var(--home-split-row-h);
	box-sizing: border-box;
	padding: 8px 10px;
	border-radius: 8px;
	background: var(--el-bg-color);
	border: 1px solid var(--el-border-color-extra-light);
	transition:
		background 0.2s ease,
		border-color 0.2s ease,
		box-shadow 0.2s ease;

	&:hover {
		background: var(--el-color-primary-light-9);
		border-color: var(--el-color-primary-light-5);
		box-shadow: 0 2px 8px rgba(64, 158, 255, 0.12);
	}
}

.tool-sw-home-title-row {
	display: flex;
	align-items: center;
	gap: 6px;
	min-width: 0;
}

.tool-sw-home-file-icon {
	flex-shrink: 0;
	color: var(--el-color-primary);
	font-size: 15px;
}

.tool-sw-home-dl-btn {
	flex-shrink: 0;
	font-weight: 600;
	box-shadow: 0 2px 8px rgba(64, 158, 255, 0.25);
}

.tool-sw-home-empty {
	flex: 1;
	min-height: 100%;
	display: flex;
	flex-direction: column;
	align-items: center;
	justify-content: center;
	gap: 8px;
	padding: 8px 0;
	box-sizing: border-box;
	color: var(--el-text-color-secondary);
}

.tool-sw-home-empty-icon {
	font-size: 28px;
	color: var(--el-border-color);
}

.tool-sw-home-main {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
	flex: 1;
}

.tool-sw-home-name {
	font-size: 12px;
	color: var(--el-text-color-primary);
	line-height: 1.35;
	overflow: hidden;
	text-overflow: ellipsis;
	display: -webkit-box;
	-webkit-line-clamp: 2;
	line-clamp: 2;
	-webkit-box-orient: vertical;
	word-break: break-all;
}

.tool-sw-home-meta {
	font-size: 11px;
	color: var(--el-text-color-secondary);
	line-height: 1.3;
}
</style>
