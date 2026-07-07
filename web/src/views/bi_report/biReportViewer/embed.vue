<template>
	<fs-page>
		<div class="bi-report-embed-page">
			<div class="bi-report-embed-toolbar">
				<el-button @click="navigateBack">返回</el-button>
				<span v-if="reportName" class="bi-report-embed-title">{{ reportName }}</span>
			</div>
			<div v-loading="loading" class="bi-report-embed-body">
				<iframe
					v-if="iframeUrl"
					:src="iframeUrl"
					class="bi-report-embed-iframe"
					:title="reportName || '智析看板'"
				/>
				<el-empty v-else-if="!loading" description="报表不存在或暂无访问权限" />
			</div>
		</div>
	</fs-page>
</template>

<script lang="ts" setup name="biReportEmbedView">
import { ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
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
</script>

<style scoped>
.bi-report-embed-page {
	display: flex;
	flex-direction: column;
	gap: 12px;
	height: calc(100vh - 120px);
	min-height: 480px;
	padding: 8px;
	box-sizing: border-box;
}

.bi-report-embed-toolbar {
	display: flex;
	align-items: center;
	gap: 12px;
	flex-shrink: 0;
}

.bi-report-embed-title {
	font-size: 15px;
	font-weight: 600;
	color: var(--el-text-color-primary);
}

.bi-report-embed-body {
	flex: 1;
	min-height: 0;
	display: flex;
	flex-direction: column;
}

.bi-report-embed-iframe {
	width: 100%;
	flex: 1;
	min-height: 400px;
	border: 1px solid var(--el-border-color-lighter);
	border-radius: 4px;
}
</style>
