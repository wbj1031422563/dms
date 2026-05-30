<template>
	<fs-page>
		<fs-crud ref="crudRef" v-bind="crudBinding">
			<template #actionbar-right>
				<el-button
					type="danger"
					v-auth="'toolSoftwareManage:BatchDelete'"
					:icon="Delete"
					:disabled="selectedRowsCount === 0"
					@click="handleBatchDelete"
				>
					批量删除{{ selectedRowsCount > 0 ? `(${selectedRowsCount})` : '' }}
				</el-button>
			</template>
		</fs-crud>

		<!-- 分片上传全局进度弹层 -->
		<el-dialog
			v-model="showUploadProgress"
			title="文件上传进度"
			width="520px"
			:close-on-click-modal="false"
			:close-on-press-escape="!isChunkUploading"
			:show-close="true"
			:before-close="handleUploadDialogBeforeClose"
			append-to-body
		>
			<div v-for="p in uploadProgressList" :key="p.fileName" class="upload-progress-row">
				<div class="upload-progress-label">
					<span class="upload-file-name" :title="p.fileName">{{ p.fileName }}</span>
					<span class="upload-progress-text">
						{{ formatSize(p.loaded) }} / {{ formatSize(p.total) }}
					</span>
				</div>
				<el-progress
					:percentage="p.percent"
					:status="
						p.status === 'success'
							? 'success'
							: p.status === 'error' || p.status === 'cancelled'
								? 'exception'
								: undefined
					"
					:stroke-width="16"
				/>
				<div v-if="p.status === 'error' || p.status === 'cancelled'" class="upload-error-msg">
					{{ p.message || (p.status === 'cancelled' ? '已取消' : '上传失败') }}
				</div>
			</div>
			<template #footer>
				<el-button
					v-if="isChunkUploading"
					type="danger"
					plain
					@click="confirmCancelUpload"
				>
					取消上传
				</el-button>
			</template>
		</el-dialog>
	</fs-page>
</template>

<script lang="ts" setup name="toolSoftwareManage">
import { computed, onMounted } from 'vue';
import { useFs } from '@fast-crud/fast-crud';
import { createCrudOptions } from './crud';
import { BatchDelete } from './api';
import { ElMessage, ElMessageBox } from 'element-plus';
import { Delete } from '@element-plus/icons-vue';
import XEUtils from 'xe-utils';

const { crudBinding, crudRef, crudExpose, selectedRows, uploadProgressList, isChunkUploading, cancelChunkedUpload } =
	useFs({ createCrudOptions });

const selectedRowsCount = computed(() => selectedRows.value.length);
const showUploadProgress = computed(() => uploadProgressList.value.length > 0);

async function confirmCancelUpload() {
	try {
		await ElMessageBox.confirm(
			'确定要取消上传吗？未完成的分片将从 MinIO 中清理。',
			'取消上传',
			{
				confirmButtonText: '确定取消',
				cancelButtonText: '继续上传',
				type: 'warning',
			}
		);
		cancelChunkedUpload?.();
	} catch {
		// 用户选择继续上传
	}
}

async function handleUploadDialogBeforeClose(done: () => void) {
	if (!isChunkUploading?.value) {
		done();
		return;
	}
	try {
		await ElMessageBox.confirm(
			'上传尚未完成，关闭将取消当前上传并清理 MinIO 中的未完成分片。',
			'取消上传',
			{
				confirmButtonText: '确定取消',
				cancelButtonText: '继续上传',
				type: 'warning',
			}
		);
		cancelChunkedUpload?.();
		done();
	} catch {
		// 继续上传，不关闭
	}
}

function formatSize(bytes: number): string {
	if (bytes < 1024) return bytes + ' B';
	if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
	if (bytes < 1024 * 1024 * 1024) return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
	return (bytes / (1024 * 1024 * 1024)).toFixed(2) + ' GB';
}

const handleBatchDelete = async () => {
	await ElMessageBox.confirm(`确定要批量删除这 ${selectedRows.value.length} 条记录吗？`, '确认', {
		confirmButtonText: '确定',
		cancelButtonText: '取消',
		type: 'warning',
	});
	await BatchDelete(XEUtils.pluck(selectedRows.value, 'id'));
	ElMessage.success('批量删除成功');
	selectedRows.value = [];
	await crudExpose.doRefresh();
};

onMounted(() => {
	crudExpose.doRefresh();
});
</script>

<style scoped>
.upload-progress-row {
	margin-bottom: 14px;
}
.upload-progress-label {
	display: flex;
	justify-content: space-between;
	align-items: center;
	margin-bottom: 4px;
	font-size: 13px;
}
.upload-file-name {
	max-width: 300px;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.upload-progress-text {
	color: #909399;
	flex-shrink: 0;
	margin-left: 8px;
}
.upload-error-msg {
	color: #f56c6c;
	font-size: 12px;
	margin-top: 2px;
}
</style>
