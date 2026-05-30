<template>
	<div class="bi-report-viewer-page">
		<el-card shadow="never" class="toolbar-card">
			<div class="toolbar-row">
				<span class="label">选择报表</span>
				<el-select
					v-model="selectedId"
					class="report-select"
					placeholder="请选择已授权的报表"
					clearable
					filterable
					@change="onReportChange"
				>
					<el-option v-for="item in reports" :key="item.id" :label="item.name" :value="item.id" />
				</el-select>
			</div>
		</el-card>
		<el-card shadow="never" class="iframe-card">
			<iframe v-if="iframeUrl" :src="iframeUrl" class="report-iframe" title="BI 报表" />
			<el-empty v-else description="请从上方下拉选择一个报表" />
		</el-card>
	</div>
</template>

<script lang="ts" setup name="biReportViewer">
import { ref, onMounted } from 'vue';
import { ElMessage } from 'element-plus';
import { GetAuthorizedList } from './api';

interface ReportItem {
	id: number;
	name: string;
	iframe_url: string;
	sort: number;
}

const reports = ref<ReportItem[]>([]);
const selectedId = ref<number | undefined>(undefined);
const iframeUrl = ref('');

const onReportChange = (id: number | undefined) => {
	if (id == null) {
		iframeUrl.value = '';
		return;
	}
	const row = reports.value.find((a) => a.id === id);
	iframeUrl.value = row?.iframe_url?.trim() || '';
};

const loadList = async () => {
	try {
		const res: any = await GetAuthorizedList();
		const list = (res?.data ?? []) as ReportItem[];
		reports.value = Array.isArray(list) ? list : [];
		if (reports.value.length === 1) {
			selectedId.value = reports.value[0].id;
			onReportChange(selectedId.value);
		}
	} catch {
		ElMessage.error('加载报表列表失败');
	}
};

onMounted(() => {
	loadList();
});
</script>

<style scoped>
.bi-report-viewer-page {
	display: flex;
	flex-direction: column;
	gap: 12px;
	height: calc(100vh - 120px);
	min-height: 480px;
	padding: 8px;
	box-sizing: border-box;
}
.toolbar-card {
	flex: 0 0 auto;
}
.toolbar-row {
	display: flex;
	align-items: center;
	gap: 12px;
}
.label {
	color: var(--el-text-color-regular);
	font-size: 14px;
}
.report-select {
	min-width: 280px;
	max-width: 480px;
}
.iframe-card {
	flex: 1;
	min-height: 0;
	display: flex;
	flex-direction: column;
}
.iframe-card :deep(.el-card__body) {
	flex: 1;
	min-height: 0;
	display: flex;
	flex-direction: column;
	padding: 12px;
}
.report-iframe {
	width: 100%;
	flex: 1;
	min-height: 400px;
	border: 1px solid var(--el-border-color-lighter);
	border-radius: 4px;
}
</style>
