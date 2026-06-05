<template>
	<div class="bi-report-viewer-page">
		<el-card shadow="never" class="toolbar-card">
			<div class="toolbar-row">
				<el-radio-group v-model="viewType" @change="onTypeChange" size="small">
					<el-radio-button value="bi_report">BI报表</el-radio-button>
					<el-radio-button value="ai_assistant">AI助手</el-radio-button>
				</el-radio-group>
				<span class="label">选择</span>
				<el-select
					v-model="selectedId"
					class="report-select"
					:placeholder="viewType === 'ai_assistant' ? '请选择已授权的 AI 助手' : '请选择已授权的报表'"
					clearable
					filterable
					@change="onItemChange"
				>
					<el-option
						v-for="item in items"
						:key="item.id"
						:label="item.name"
						:value="item.id"
					>
						<span class="option-item">
							<img v-if="item.icon_image" :src="item.icon_image" class="option-icon-img" alt="" />
							<el-icon v-else-if="item.icon && viewType === 'ai_assistant'" class="option-icon"><component :is="item.icon" /></el-icon>
							<span>{{ item.name }}</span>
						</span>
					</el-option>
				</el-select>
			</div>
		</el-card>
		<el-card shadow="never" class="iframe-card">
			<iframe v-if="iframeUrl" :src="iframeUrl" class="report-iframe" :title="viewType === 'ai_assistant' ? 'AI 助手' : 'BI 报表'" />
			<el-empty v-else :description="viewType === 'ai_assistant' ? '请从上方下拉选择一个助手' : '请从上方下拉选择一个报表'" />
		</el-card>
	</div>
</template>

<script lang="ts" setup name="biReportViewer">
import { ref, onMounted } from 'vue';
import { ElMessage } from 'element-plus';
import { GetAuthorizedList } from './api';

interface ItemInfo {
	id: number;
	name: string;
	iframe_url: string;
	icon?: string;
	icon_image?: string;
	sort: number;
}

const items = ref<ItemInfo[]>([]);
const selectedId = ref<number | undefined>(undefined);
const iframeUrl = ref('');
const viewType = ref<'bi_report' | 'ai_assistant'>('bi_report');

const onItemChange = (id: number | undefined) => {
	if (id == null) {
		iframeUrl.value = '';
		return;
	}
	const row = items.value.find((a) => a.id === id);
	iframeUrl.value = row?.iframe_url?.trim() || '';
};

const loadList = async (type: string) => {
	try {
		const res: any = await GetAuthorizedList(type);
		const list = (res?.data ?? []) as ItemInfo[];
		items.value = Array.isArray(list) ? list : [];
		if (items.value.length === 1) {
			selectedId.value = items.value[0].id;
			onItemChange(selectedId.value);
		} else {
			selectedId.value = undefined;
			iframeUrl.value = '';
		}
	} catch {
		ElMessage.error('加载列表失败');
	}
};

const onTypeChange = () => {
	selectedId.value = undefined;
	iframeUrl.value = '';
	loadList(viewType.value);
};

onMounted(() => {
	loadList(viewType.value);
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
.option-item {
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.option-icon {
	font-size: 16px;
	flex-shrink: 0;
}
.option-icon-img {
	width: 20px;
	height: 20px;
	border-radius: 4px;
	object-fit: cover;
	flex-shrink: 0;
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
