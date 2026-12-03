<template>
	<div class="ai-chat-page">
		<el-card shadow="never" class="catalog-card">
			<template #header>
				<div class="card-header">
					<div>
						<div class="card-title">统一能力目录</div>
						<div class="card-subtitle">显示当前环境实际配置状态，不代表尚未开放的 Agent/MCP 已经可以执行。</div>
					</div>
					<el-tag v-if="catalog" :type="catalog.runtime.execution_enabled ? 'success' : 'info'" effect="plain">
						{{ catalog.runtime.execution_enabled ? '执行已开放' : '当前仅目录模式' }}
					</el-tag>
				</div>
			</template>
			<el-alert v-if="catalogError" :title="catalogError" type="warning" :closable="false" show-icon />
			<div v-else-if="catalog" class="catalog-content">
				<div class="provider-list">
					<div v-for="provider in catalog.providers" :key="provider.id" class="provider-item">
						<div>
							<div class="provider-name">{{ provider.id }}</div>
							<div class="provider-kind">{{ provider.kind }}</div>
						</div>
						<el-tag :type="provider.status === 'configured' ? 'success' : 'info'" size="small" effect="plain">
							{{ provider.status === 'configured' ? '已配置' : '未配置' }}
						</el-tag>
					</div>
				</div>
				<el-divider />
				<div class="capability-list">
					<div v-for="capability in catalog.capabilities" :key="capability.id" class="capability-item">
						<div class="capability-main">
							<span class="capability-label">{{ capability.label }}</span>
							<span class="capability-id">{{ capability.id }}</span>
						</div>
						<el-tag :type="capability.status === 'available' ? 'success' : 'warning'" size="small" effect="plain">
							{{ capability.status === 'available' ? '可发现' : '待配置' }}
						</el-tag>
					</div>
				</div>
			</div>
			<el-skeleton v-else :rows="3" animated />
		</el-card>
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
import { GetAgentCatalog, GetAuthorizedList } from './api';

interface AssistantItem {
	id: number;
	name: string;
	iframe_url: string;
	sort: number;
}

interface AgentCatalog {
	runtime: {
		execution_enabled: boolean;
	};
	providers: Array<{ id: string; kind: string; status: string }>;
	capabilities: Array<{ id: string; label: string; status: string }>;
}

const assistants = ref<AssistantItem[]>([]);
const selectedId = ref<number | undefined>(undefined);
const iframeUrl = ref('');
const catalog = ref<AgentCatalog | null>(null);
const catalogError = ref('');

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

const loadCatalog = async () => {
	try {
		const res: any = await GetAgentCatalog();
		catalog.value = (res?.data ?? null) as AgentCatalog | null;
	} catch {
		catalogError.value = '能力目录暂时不可用，请确认后端 Agent Runtime 已启动。';
	}
};

onMounted(() => {
	loadList();
	loadCatalog();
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
.catalog-card {
	flex: 0 0 auto;
}
.card-header {
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: 16px;
}
.card-title {
	font-size: 16px;
	font-weight: 600;
}
.card-subtitle,
.provider-kind,
.capability-id {
	color: var(--el-text-color-secondary);
	font-size: 12px;
}
.card-subtitle {
	margin-top: 4px;
}
.provider-list,
.capability-list {
	display: grid;
	grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
	gap: 8px;
}
.provider-item,
.capability-item {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	min-width: 0;
	padding: 9px 10px;
	border: 1px solid var(--el-border-color-lighter);
	border-radius: 6px;
}
.provider-name,
.capability-label {
	font-size: 13px;
	font-weight: 500;
}
.capability-main {
	display: flex;
	flex-direction: column;
	gap: 3px;
	min-width: 0;
}
.capability-label,
.capability-id {
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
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
