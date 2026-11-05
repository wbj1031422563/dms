<template>
	<div class="file-preview-wrap" :class="wrapClass">
		<template v-if="src">
			<div
				v-if="kind === 'pdf'"
				ref="pdfHostRef"
				v-loading="loading"
				class="file-preview-pdf-host"
			>
				<component
					:is="pdfComponent"
					:key="pdfRenderKey"
					:src="src"
					:options="pdfOptions"
					class="file-preview-pdf-viewer"
					@rendered="onPdfRendered"
					@error="onPdfError"
				/>
			</div>
			<div v-else v-loading="loading" class="file-preview-office-host">
				<component
					v-if="previewComponent"
					:is="previewComponent"
					:key="src"
					:src="src"
					class="file-preview-body"
				/>
				<div v-else class="file-preview-fallback">
					<el-text type="info">当前格式暂不支持在线预览，请下载后查看。</el-text>
					<el-button type="primary" link @click="openDownload">下载文件</el-button>
				</div>
			</div>
		</template>
	</div>
</template>

<script lang="ts" setup>
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, ref, watch } from 'vue';
import { ElMessage } from 'element-plus';

const props = defineProps<{
	src: string;
	fileName?: string;
	mimeType?: string;
}>();

const loading = ref(true);
const pdfHostRef = ref<HTMLElement | null>(null);
/** 默认宽度，避免抽屉未展开时 clientWidth 为 0 导致不渲染 */
const pdfPageWidth = ref(720);

// 当前 @vue-office/pdf 2.x 包的根入口声明指向缺失的 lib/index.js，显式使用 Vue 3 构建产物。
const pdfComponent = defineAsyncComponent(() => import('@vue-office/pdf/lib/v3/index.js').then((m) => m.default));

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

const wrapClass = computed(() => ({
	'file-preview-wrap--pdf': kind.value === 'pdf',
}));

const pdfOptions = computed(() => ({
	width: pdfPageWidth.value,
	gap: 12,
}));

const pdfRenderKey = computed(() => `${props.src}@${pdfPageWidth.value}`);

const previewComponent = computed(() => {
	if (!props.src || kind.value === 'pdf') return null;
	if (kind.value === 'excel') {
		return defineAsyncComponent(() => import('@vue-office/excel/lib/v3/index.js').then((m) => m.default));
	}
	if (kind.value === 'docx') {
		return defineAsyncComponent(() => import('@vue-office/docx/lib/v3/index.js').then((m) => m.default));
	}
	return null;
});

let loadingTimer: ReturnType<typeof setTimeout> | null = null;
let failSafeTimer: ReturnType<typeof setTimeout> | null = null;

function clearTimers() {
	if (loadingTimer) clearTimeout(loadingTimer);
	if (failSafeTimer) clearTimeout(failSafeTimer);
	loadingTimer = null;
	failSafeTimer = null;
}

function startLoading() {
	clearTimers();
	loading.value = true;
	loadingTimer = setTimeout(() => {
		loading.value = false;
	}, 400);
	failSafeTimer = setTimeout(() => {
		if (loading.value) {
			loading.value = false;
			ElMessage.warning('预览加载超时，请尝试下载后查看');
		}
	}, 30000);
}

function updatePdfPageWidth() {
	const el = pdfHostRef.value;
	if (!el) return;
	const w = el.clientWidth;
	if (w > 0) {
		const next = Math.max(360, Math.floor(w - 24));
		if (next !== pdfPageWidth.value) pdfPageWidth.value = next;
	}
}

function schedulePdfLayout() {
	nextTick(() => {
		updatePdfPageWidth();
		requestAnimationFrame(updatePdfPageWidth);
		setTimeout(updatePdfPageWidth, 200);
	});
}

function onPdfRendered() {
	clearTimers();
	loading.value = false;
}

function onPdfError() {
	clearTimers();
	loading.value = false;
	ElMessage.warning('PDF 预览失败，请尝试下载后查看');
}

watch(
	() => props.src,
	() => {
		if (!props.src) return;
		startLoading();
		if (kind.value === 'pdf') {
			schedulePdfLayout();
		}
	},
	{ immediate: true }
);

let resizeObserver: ResizeObserver | null = null;

onBeforeUnmount(() => {
	clearTimers();
	resizeObserver?.disconnect();
});

if (typeof ResizeObserver !== 'undefined') {
	resizeObserver = new ResizeObserver(() => {
		if (kind.value === 'pdf') updatePdfPageWidth();
	});
}

watch(pdfHostRef, (el) => {
	resizeObserver?.disconnect();
	if (el) resizeObserver?.observe(el);
});

function openDownload() {
	if (props.src) window.open(props.src, '_blank');
}
</script>

<style scoped lang="scss">
.file-preview-wrap {
	box-sizing: border-box;
}

.file-preview-wrap--pdf {
	display: flex;
	flex-direction: column;
	min-height: 0;
	height: 100%;
}

.file-preview-pdf-host {
	flex: 1;
	width: 100%;
	min-height: 480px;
	height: 100%;
	box-sizing: border-box;
}

.file-preview-office-host {
	min-height: 320px;
	max-height: 70vh;
	overflow: auto;
}

.file-preview-pdf-viewer {
	width: 100%;
	height: 100%;
}

.file-preview-pdf-host :deep(.vue-office-pdf) {
	width: 100% !important;
	height: 100% !important;
	min-height: 460px;
	overflow-x: hidden !important;
	overflow-y: auto !important;
	text-align: center;
}

.file-preview-pdf-host :deep(.vue-office-pdf-wrapper) {
	margin: 0 auto;
	padding: 12px 0 !important;
	background: var(--el-fill-color-light) !important;
	box-sizing: border-box;
}

.file-preview-pdf-host :deep(canvas) {
	display: block;
	margin: 0 auto;
	box-shadow: 0 1px 6px rgba(0, 0, 0, 0.12);
}

.file-preview-body {
	width: 100%;
	min-height: 200px;
}

.file-preview-fallback {
	display: flex;
	flex-direction: column;
	align-items: center;
	gap: 12px;
	padding: 48px 16px;
}
</style>
