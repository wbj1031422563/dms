<template>
	<div v-loading="loading" class="bi-report-embed-page">
		<!-- <div class="bi-report-embed-toolbar">
			<el-button size="small" @click="navigateBack">返回</el-button>
			<span v-if="reportName" class="bi-report-embed-title">{{ reportName }}</span>
		</div> -->
		<iframe
			v-if="iframeUrl"
			:src="iframeUrl"
			class="bi-report-embed-iframe"
			:title="reportName || '智析看板'"
		/>
		<el-empty v-else-if="!loading" class="bi-report-embed-empty" description="报表不存在或暂无访问权限" />
	</div>
</template>

<script lang="ts" setup name="biReportEmbedView">
import { onMounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import { NextLoading } from '/@/utils/loading';
import { GetAuthorizedList } from './api';

interface ReportItem {
	id: number;
	name: string;
	iframe_url: string;
}

const route = useRoute();
const router = useRouter();

const loading = ref(false);
const reportName = ref('');
const iframeUrl = ref('');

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
	if (window.opener) {
		window.close();
		return;
	}
	nav({ path: '/home' }).catch(() => {});
}

async function loadReport(reportId: number) {
	if (!Number.isFinite(reportId) || reportId <= 0) {
		ElMessage.error('无效的报表');
		navigateBack('replace');
		return;
	}
	loading.value = true;
	reportName.value = '';
	iframeUrl.value = '';
	try {
		const res: any = await GetAuthorizedList();
		const list = (res?.data ?? []) as ReportItem[];
		const row = (Array.isArray(list) ? list : []).find((item) => item.id === reportId);
		const url = row?.iframe_url?.trim() || '';
		if (!row || !url) {
			ElMessage.warning('报表不存在或暂无访问权限');
			navigateBack('replace');
			return;
		}
		reportName.value = row.name || '智析看板';
		iframeUrl.value = url;
	} catch {
		ElMessage.error('加载报表失败');
		navigateBack('replace');
	} finally {
		loading.value = false;
	}
}

watch(
	() => route.params.reportId,
	(val) => {
		const id = Number(val);
		loadReport(id);
	},
	{ immediate: true },
);

onMounted(() => {
	NextLoading.done();
});
</script>

<style scoped>
.bi-report-embed-page {
	position: fixed;
	inset: 0;
	overflow: hidden;
	background: var(--el-bg-color);
}

.bi-report-embed-toolbar {
	position: absolute;
	top: 8px;
	left: 8px;
	z-index: 2;
	display: flex;
	align-items: center;
	gap: 8px;
	padding: 4px 10px;
	border-radius: 6px;
	background: rgba(255, 255, 255, 0.92);
	box-shadow: 0 1px 6px rgba(0, 0, 0, 0.08);
	backdrop-filter: blur(4px);
}

.bi-report-embed-title {
	font-size: 14px;
	font-weight: 600;
	color: var(--el-text-color-primary);
	max-width: 40vw;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}

.bi-report-embed-iframe {
	display: block;
	width: 100%;
	height: 100%;
	border: none;
}

.bi-report-embed-empty {
	height: 100%;
	display: flex;
	align-items: center;
	justify-content: center;
}
</style>
