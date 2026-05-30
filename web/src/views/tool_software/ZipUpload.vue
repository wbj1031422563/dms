<template>
	<div class="zip-upload">
		<!-- 已有附件列表 -->
		<div v-if="existingList.length" class="existing">
			<div v-for="f in existingList" :key="f.id" class="existing-row">
				<el-link type="primary" :href="f.download_url || f.file_url" target="_blank">
					{{ f.file_name || '附件' }}
				</el-link>
				<el-button link type="danger" @click="removeExisting(f.id)">移除</el-button>
			</div>
		</div>

		<!-- 文件选择 -->
		<el-upload
			ref="uploadRef"
			:auto-upload="false"
			multiple
			:limit="20"
			accept=".zip,.iso,.7z,.rar,.tar,.gz,.tgz,.bz2,.xz,.img"
			:on-change="handleChange"
			:on-remove="handleRemove"
			:disabled="uploading"
		>
			<el-button type="primary" :disabled="uploading">选择文件（可多选）</el-button>
			<template #tip>
				<div class="el-upload__tip">
					支持 .zip / .iso / .7z / .rar / .tar.gz 等格式；支持大文件分片上传 / 断点续传
				</div>
			</template>
		</el-upload>

		<!-- 分片上传进度 -->
		<div v-if="progressList.length" class="progress-area">
			<div v-for="p in progressList" :key="p.fileName" class="progress-row">
				<div class="progress-label">
					<span class="file-name" :title="p.fileName">{{ p.fileName }}</span>
					<span class="progress-text">
						{{ formatSize(p.loaded) }} / {{ formatSize(p.total) }}
					</span>
				</div>
				<el-progress
					:percentage="p.percent"
					:status="p.status === 'success' ? 'success' : p.status === 'error' ? 'exception' : undefined"
					:stroke-width="14"
				/>
				<div v-if="p.status === 'error'" class="error-msg">{{ p.message || '上传失败' }}</div>
			</div>
		</div>
	</div>
</template>

<script lang="ts" setup>
import { computed, ref, watch } from 'vue';
import type { UploadFile, UploadFiles } from 'element-plus';
import type { ChunkUploadProgress } from './api';

export type ExistingZip = {
	id: number;
	file_name?: string;
	file_url?: string;
	download_url?: string;
};

export type ZipBundle = {
	newFiles: File[];
	removedIds: number[];
	existingFiles: ExistingZip[];
};

const props = defineProps<{
	modelValue?: ZipBundle | null;
}>();

const emit = defineEmits<{
	(e: 'update:modelValue', v: ZipBundle): void;
}>();

const uploadRef = ref();

const uploading = ref(false);
const progressList = ref<ChunkUploadProgress[]>([]);

defineExpose({ uploading, progressList });

const bundle = computed(() => {
	const v = props.modelValue;
	if (v && typeof v === 'object' && 'newFiles' in v) {
		return v;
	}
	return {
		newFiles: [] as File[],
		removedIds: [] as number[],
		existingFiles: [] as ExistingZip[],
	};
});

const existingList = computed(() => {
	const removed = new Set(bundle.value.removedIds || []);
	return (bundle.value.existingFiles || []).filter((x) => !removed.has(x.id));
});

function emitNext(partial: Partial<ZipBundle>) {
	emit('update:modelValue', {
		newFiles: partial.newFiles ?? bundle.value.newFiles,
		removedIds: partial.removedIds ?? bundle.value.removedIds,
		existingFiles: partial.existingFiles ?? bundle.value.existingFiles,
	});
}

function removeExisting(id: number) {
	const removed = [...(bundle.value.removedIds || [])];
	if (!removed.includes(id)) {
		removed.push(id);
	}
	emitNext({ removedIds: removed });
}

function syncNewFilesFromUpload(uploadFiles: UploadFiles) {
	const files = uploadFiles
		.map((u) => u.raw)
		.filter((r) => r != null) as File[];
	emitNext({ newFiles: files });
}

function handleChange(_file: UploadFile, uploadFiles: UploadFiles) {
	syncNewFilesFromUpload(uploadFiles);
}

function handleRemove(_file: UploadFile, uploadFiles: UploadFiles) {
	syncNewFilesFromUpload(uploadFiles);
}

function formatSize(bytes: number): string {
	if (bytes < 1024) return bytes + ' B';
	if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
	if (bytes < 1024 * 1024 * 1024) return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
	return (bytes / (1024 * 1024 * 1024)).toFixed(2) + ' GB';
}

watch(
	() => props.modelValue,
	(v) => {
		if (v && (!v.newFiles || v.newFiles.length === 0) && uploadRef.value) {
			uploadRef.value.clearFiles();
		}
	},
	{ deep: true }
);
</script>

<style scoped>
.zip-upload {
	width: 100%;
}
.existing {
	margin-bottom: 12px;
}
.existing-row {
	display: flex;
	align-items: center;
	gap: 12px;
	margin-bottom: 6px;
}
.progress-area {
	margin-top: 12px;
}
.progress-row {
	margin-bottom: 10px;
}
.progress-label {
	display: flex;
	justify-content: space-between;
	align-items: center;
	margin-bottom: 4px;
	font-size: 13px;
}
.file-name {
	max-width: 280px;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.progress-text {
	color: #909399;
	flex-shrink: 0;
	margin-left: 8px;
}
.error-msg {
	color: #f56c6c;
	font-size: 12px;
	margin-top: 2px;
}
</style>
