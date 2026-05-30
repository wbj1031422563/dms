<template>
	<section v-if="attachments?.length" class="detail-attachments" aria-label="附件列表">
		<header class="detail-attachments-header">
			<el-icon class="detail-attachments-icon" :size="18"><Paperclip /></el-icon>
			<h3 class="detail-attachments-title">附件</h3>
			<span class="detail-attachments-count">共 {{ attachments.length }} 个文件</span>
		</header>
		<ul class="att-list">
			<li v-for="att in attachments" :key="att.id" class="att-item">
				<el-icon class="att-item-icon" :size="16"><Document /></el-icon>
				<span class="att-name" :title="att.file_name">{{ att.file_name }}</span>
				<div class="att-actions">
					<el-button v-if="canPreview(att)" type="primary" link size="small" @click="openPreview(att)">
						在线浏览
					</el-button>
					<el-button type="primary" link size="small" @click="downloadAtt(att)">下载</el-button>
				</div>
			</li>
		</ul>
	</section>

	<el-drawer
		v-model="previewVisible"
		class="content-file-preview-drawer"
		:title="previewAtt?.file_name || '预览'"
		size="72%"
		destroy-on-close
	>
		<FilePreview
			v-if="previewUrl"
			:src="previewUrl"
			:file-name="previewAtt?.file_name"
			:mime-type="previewAtt?.mime_type"
		/>
	</el-drawer>
</template>

<script lang="ts" setup>
import { ref } from 'vue';
import { Document, Paperclip } from '@element-plus/icons-vue';
import FilePreview from '/@/components/filePreview/index.vue';

const props = defineProps<{
	attachments: any[];
	previewApi: (attachmentId: number | string) => Promise<any>;
}>();

const previewVisible = ref(false);
const previewAtt = ref<any>(null);
const previewUrl = ref('');

function canPreview(att: any) {
	const name = (att.file_name || '').toLowerCase();
	const mt = (att.mime_type || '').toLowerCase();
	return (
		/\.(pdf|docx|xlsx|xls)$/i.test(name) ||
		mt.includes('pdf') ||
		mt.includes('word') ||
		mt.includes('spreadsheet') ||
		mt.includes('excel')
	);
}

async function openPreview(att: any) {
	const res: any = await props.previewApi(att.id);
	const url = res?.data?.signed_url;
	if (!url) return;
	previewAtt.value = att;
	previewUrl.value = url;
	previewVisible.value = true;
}

function downloadAtt(att: any) {
	const url = att.display_url || att.file_url || att.preview_url;
	if (url) window.open(url, '_blank');
}
</script>

<style scoped lang="scss">
.detail-attachments {
	margin-top: 32px;
	padding: 20px 24px;
	background: var(--el-fill-color-light);
	border: 1px solid var(--el-border-color-lighter);
	border-radius: 8px;
	box-sizing: border-box;

	@media (max-width: 768px) {
		margin-top: 24px;
		padding: 16px;
	}
}

.detail-attachments-header {
	display: flex;
	align-items: center;
	gap: 8px;
	margin-bottom: 12px;
}

.detail-attachments-icon {
	color: var(--el-color-primary);
}

.detail-attachments-title {
	margin: 0;
	font-size: 15px;
	font-weight: 600;
}

.detail-attachments-count {
	margin-left: auto;
	font-size: 12px;
	color: var(--el-text-color-secondary);
}

.att-list {
	list-style: none;
	margin: 0;
	padding: 0;
}

.att-item {
	display: flex;
	align-items: center;
	gap: 8px;
	padding: 10px 0;
	border-bottom: 1px solid var(--el-border-color-lighter);

	&:last-child {
		border-bottom: none;
	}
}

.att-name {
	flex: 1;
	min-width: 0;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
	font-size: 14px;
}

.att-actions {
	display: flex;
	flex-shrink: 0;
	gap: 4px;
}
</style>
