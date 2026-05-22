<template>
	<div class="ai-chat-page">
		<el-card shadow="never" class="toolbar-card">
			<div class="toolbar-row">
				<span class="label">选择助手</span>
				<el-select
					v-model="selectedId"
					class="assistant-select"
					placeholder="请选择已授权的助手"
					clearable
					filterable
					@change="onAssistantChange"
				>
					<el-option v-for="item in assistants" :key="item.id" :label="item.name" :value="item.id" />
				</el-select>
			</div>
		</el-card>
		<el-card shadow="never" class="iframe-card">
			<iframe v-if="iframeUrl" :src="iframeUrl" class="assistant-iframe" title="AI 助手" />
			<el-empty v-else description="请从上方下拉选择一个助手" />
		</el-card>
	</div>
</template>

<script lang="ts" setup name="aiChat">
import { ref, onMounted } from 'vue';
import { ElMessage } from 'element-plus';
import { GetAuthorizedList } from './api';

interface AssistantItem {
	id: number;
	name: string;
	iframe_url: string;
	sort: number;
}

const assistants = ref<AssistantItem[]>([]);
const selectedId = ref<number | undefined>(undefined);
const iframeUrl = ref('');

const onAssistantChange = (id: number | undefined) => {
	if (id == null) {
		iframeUrl.value = '';
		return;
	}
	const row = assistants.value.find((a) => a.id === id);
	iframeUrl.value = row?.iframe_url?.trim() || '';
};

const loadList = async () => {
	try {
		const res: any = await GetAuthorizedList();
		const list = (res?.data ?? []) as AssistantItem[];
		assistants.value = Array.isArray(list) ? list : [];
		if (assistants.value.length === 1) {
			selectedId.value = assistants.value[0].id;
			onAssistantChange(selectedId.value);
		}
	} catch {
		ElMessage.error('加载助手列表失败');
	}
};

onMounted(() => {
	loadList();
});
</script>

<style scoped>
.ai-chat-page {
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
.assistant-select {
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
.assistant-iframe {
	width: 100%;
	flex: 1;
	min-height: 400px;
	border: 1px solid var(--el-border-color-lighter);
	border-radius: 4px;
}
</style>
