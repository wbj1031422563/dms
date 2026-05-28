<template>
	<div v-loading="loading" class="file-preview-wrap">
		<template v-if="!loading && src">
			<component :is="previewComponent" v-if="previewComponent" :src="src" class="file-preview-body" />
			<div v-else class="file-preview-fallback">
				<el-text type="info">当前格式暂不支持在线预览，请下载后查看。</el-text>
				<el-button type="primary" link @click="openDownload">下载文件</el-button>
			</div>
		</template>
	</div>
</template>

<script lang="ts" setup>
import { computed, defineAsyncComponent, ref, watch } from 'vue';

const props = defineProps<{
	src: string;
	fileName?: string;
	mimeType?: string;
}>();

const loading = ref(true);

const ext = computed(() => {
	const name = props.fileName || props.src || '';
	const m = name.match(/\.([a-z0-9]+)(?:\?|$)/i);
	return (m?.[1] || '').toLowerCase();
});

const kind = computed(() => {
	const mt = (props.mimeType || '').toLowerCase();
	if (mt.includes('pdf') || ext.value === 'pdf') return 'pdf';
	if (mt.includes('spreadsheet') || mt.includes('excel') || ['xlsx', 'xls'].includes(ext.value))
		return 'excel';
	if (mt.includes('word') || mt.includes('document') || ['docx', 'doc'].includes(ext.value))
		return 'docx';
	return '';
});

const PREVIEW_MAX_BYTES = 20 * 1024 * 1024;

const previewComponent = computed(() => {
	if (!props.src) return null;
	if (kind.value === 'pdf') {
		return defineAsyncComponent(() => import('@vue-office/pdf').then((m) => m.default));
	}
	if (kind.value === 'excel') {
		return defineAsyncComponent(() => import('@vue-office/excel').then((m) => m.default));
	}
	if (kind.value === 'docx') {
		return defineAsyncComponent(() => import('@vue-office/docx').then((m) => m.default));
	}
	return null;
});

watch(
	() => props.src,
	() => {
		loading.value = true;
		setTimeout(() => {
			loading.value = false;
		}, 300);
	},
	{ immediate: true }
);

function openDownload() {
	if (props.src) window.open(props.src, '_blank');
}
</script>

<style scoped lang="scss">
.file-preview-wrap {
	min-height: 320px;
	max-height: 70vh;
	overflow: auto;
}
.file-preview-body {
	width: 100%;
	min-height: 300px;
}
.file-preview-fallback {
	display: flex;
	flex-direction: column;
	align-items: center;
	gap: 12px;
	padding: 48px 16px;
}
</style>
