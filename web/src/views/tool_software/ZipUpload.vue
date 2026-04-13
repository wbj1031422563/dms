<template>
	<div class="zip-upload">
		<div v-if="existingList.length" class="existing">
			<div v-for="f in existingList" :key="f.id" class="existing-row">
				<el-link type="primary" :href="f.download_url || f.file_url" target="_blank">
					{{ f.file_name || '附件' }}
				</el-link>
				<el-button link type="danger" @click="removeExisting(f.id)">移除</el-button>
			</div>
		</div>
		<el-upload
			ref="uploadRef"
			:auto-upload="false"
			multiple
			:limit="20"
			accept=".zip,application/zip,application/x-zip-compressed"
			:on-change="handleChange"
			:on-remove="handleRemove"
		>
			<el-button type="primary">选择 ZIP（可多选）</el-button>
			<template #tip>
				<div class="el-upload__tip">
					仅支持 .zip；新建至少选一个文件；编辑可追加或移除已有附件（移除在保存时生效）
				</div>
			</template>
		</el-upload>
	</div>
</template>

<script lang="ts" setup>
import { computed, ref, watch } from 'vue';
import type { UploadFile, UploadFiles } from 'element-plus';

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
</style>
