<template>
	<!--
		与编辑页共用 wangEditor 的 Editor 实例（只读），排版与编辑态一致，
		避免手写 CSS 与官方样式冲突、来回修补。
	-->
	<div class="notice-html-readonly" :class="{ 'notice-html-readonly--detail': variant === 'detail' }">
		<Editor
			v-model="editorHtml"
			mode="default"
			:defaultConfig="editorConfig"
			@onCreated="handleCreated"
		/>
	</div>
</template>

<script lang="ts" setup>
import '@wangeditor/editor/dist/css/style.css';
import { Editor } from '@wangeditor/editor-for-vue';
import type { IDomEditor } from '@wangeditor/editor';
import { nextTick, onBeforeUnmount, ref, shallowRef, watch } from 'vue';
import { getMediaURL } from '/@/utils/baseUrl';

const props = withDefaults(
	defineProps<{
		html?: string;
		/** detail：详情页阅读，保持与 .detail-body 一致的最小高度 */
		variant?: 'default' | 'detail';
	}>(),
	{ html: '', variant: 'default' }
);

const SIZE_STYLE_PROPS = /^(width|height|min-width|max-width|min-height|max-height)$/i;

/** 去掉媒体节点上的固有尺寸属性；图片保留编辑态 inline 宽高（如 width: 30%） */
function stripMediaSizeAttrs(el: Element) {
	const tag = el.tagName.toLowerCase();
	const isImg = tag === 'img';

	el.removeAttribute('width');
	el.removeAttribute('height');

	const style = el.getAttribute('style');
	if (!style) return;

	const kept = style
		.split(';')
		.map((s) => s.trim())
		.filter((s) => {
			if (!s) return false;
			const colon = s.indexOf(':');
			const prop = colon >= 0 ? s.slice(0, colon).trim() : '';
			if (!prop) return false;
			// 图片在编辑器中缩放的宽高需原样保留
			if (isImg && SIZE_STYLE_PROPS.test(prop)) return true;
			return !SIZE_STYLE_PROPS.test(prop);
		});
	if (kept.length) el.setAttribute('style', kept.join('; '));
	else el.removeAttribute('style');
}

function normalizeReadonlyHtml(html: string): string {
	const raw = (html || '').trim();
	if (!raw) return '';

	try {
		const doc = new DOMParser().parseFromString(raw, 'text/html');

		doc.querySelectorAll('img, video, iframe, embed, object').forEach(stripMediaSizeAttrs);
		doc.querySelectorAll('img[src], video[src], source[src]').forEach((node) => {
			const raw = node.getAttribute('src');
			if (!raw) return;
			const resolved = getMediaURL(raw);
			if (resolved) node.setAttribute('src', resolved);
		});
		doc.querySelectorAll('video').forEach((el) => {
			el.setAttribute('controls', '');
			el.setAttribute('playsinline', '');
			el.setAttribute('preload', 'metadata');
		});
		doc.querySelectorAll('[style]').forEach((el) => {
			const htmlEl = el as HTMLElement;
			const style = htmlEl.getAttribute('style') || '';
			const hasMediaChild = !!htmlEl.querySelector('img, video, iframe, embed, object');
			const hasBgImage = /background(-image)?\s*:/i.test(style);
			if (!hasMediaChild && !hasBgImage) return;
			// 子图已带编辑宽高时，勿清掉包裹层尺寸相关样式
			const imgWithEditorSize = htmlEl.querySelector('img[style*="width"], img[style*="height"]');
			if (!imgWithEditorSize) stripMediaSizeAttrs(el);
			if (hasBgImage) {
				htmlEl.style.backgroundSize = 'contain';
				htmlEl.style.backgroundRepeat = 'no-repeat';
				htmlEl.style.backgroundPosition = 'center';
			}
		});

		return doc.body.innerHTML;
	} catch {
		return raw;
	}
}

/** 与 editor-for-vue 的 v-model 同步，由组件内部 watch 驱动 setHtml */
const editorHtml = ref(normalizeReadonlyHtml(props.html || ''));
const editorRef = shallowRef<IDomEditor | null>(null);

const editorConfig = {
	readOnly: true,
	autoFocus: false,
};

function markVideoPlaybackFailed(video: HTMLVideoElement) {
	const wrap = video.parentElement;
	if (!wrap || wrap.querySelector('.notice-video-playback-hint')) return;
	const hint = document.createElement('p');
	hint.className = 'notice-video-playback-hint';
	hint.textContent =
		'视频无法播放：多为 H.265/HEVC 编码或文件过大。请用剪映/格式工厂等转为 H.264 的 MP4 后重新上传，或在新标签页直接打开视频地址试播。';
	video.insertAdjacentElement('afterend', hint);
}

function applyMediaConstraints(editor: IDomEditor | null) {
	if (!editor) return;
	try {
		const root = editor.getEditableContainer() as HTMLElement | null;
		if (!root) return;
		root.querySelectorAll('img, video, iframe, embed, object').forEach((node) => {
			const el = node as HTMLElement;
			const isImg = el.tagName.toLowerCase() === 'img';
			el.removeAttribute('width');
			el.removeAttribute('height');
			if (!isImg) {
				el.style.width = '';
				el.style.height = '';
			}
			el.style.maxWidth = '100%';
		});
		root.querySelectorAll('video').forEach((node) => {
			const video = node as HTMLVideoElement;
			video.controls = true;
			video.playsInline = true;
			video.preload = 'metadata';
			video.style.width = '100%';
			video.style.maxWidth = '100%';
			video.style.minHeight = '240px';
			video.style.background = '#000';
			video.onerror = () => markVideoPlaybackFailed(video);
		});
		root.querySelectorAll('[data-w-e-type="image"], [style]').forEach((node) => {
			const el = node as HTMLElement;
			if (!el.querySelector('img, video, iframe')) return;
			const img = el.querySelector('img') as HTMLElement | null;
			if (!img?.style.width && !img?.style.height) {
				el.style.width = '';
			}
			el.style.maxWidth = '100%';
		});
	} catch {
		/* ignore */
	}
}

function handleCreated(editor: IDomEditor) {
	editorRef.value = editor;
	nextTick(() => applyMediaConstraints(editor));
}

watch(
	() => props.html,
	async (val) => {
		editorHtml.value = normalizeReadonlyHtml(val ?? '');
		await nextTick();
		applyMediaConstraints(editorRef.value);
	},
	{ immediate: true }
);

onBeforeUnmount(() => {
	const ed = editorRef.value;
	if (ed == null) return;
	ed.destroy();
	editorRef.value = null;
});
</script>

<style scoped lang="scss">
.notice-html-readonly {
	width: 100%;
	max-width: 100%;
	min-width: 0;
	overflow-x: hidden;
	box-sizing: border-box;
}

/*
 * editor-for-vue 根节点写死 height:100%，详情页父级多为 auto；
 * 内层 w-e 也默认 100% 高度，只读展示改为随内容增高，避免裁切或空白过高。
 * 同时限制横向宽度，防止大图把外层阅读栏撑破。
 */
.notice-html-readonly :deep(> div) {
	height: auto !important;
	min-height: 48px;
	width: 100% !important;
	max-width: 100% !important;
	min-width: 0 !important;
	box-sizing: border-box;
}

.notice-html-readonly :deep(.w-e-text-container) {
	height: auto !important;
	width: 100% !important;
	max-width: 100% !important;
	min-width: 0 !important;
	overflow-x: hidden !important;
	box-sizing: border-box;
}

.notice-html-readonly :deep(.w-e-scroll) {
	height: auto !important;
	width: 100% !important;
	max-width: 100% !important;
	min-width: 0 !important;
	overflow-x: hidden !important;
	overflow-y: visible !important;
	box-sizing: border-box;
}

.notice-html-readonly :deep([data-slate-editor]) {
	min-height: 0 !important;
	width: 100% !important;
	max-width: 100% !important;
	min-width: 0 !important;
	overflow-x: hidden !important;
	box-sizing: border-box;
	word-wrap: break-word;
	overflow-wrap: break-word;
}

/* 详情页：与 detail-page.scss 中 --notice-detail-min-height 联动，短正文也占满默认高度 */
.notice-html-readonly--detail {
	min-height: var(--notice-detail-min-height, 800px);
	box-sizing: border-box;
}

.notice-html-readonly--detail :deep(> div),
.notice-html-readonly--detail :deep(.w-e-text-container),
.notice-html-readonly--detail :deep(.w-e-scroll),
.notice-html-readonly--detail :deep([data-slate-editor]) {
	min-height: var(--notice-detail-min-height, 800px) !important;
	height: auto !important;
	box-sizing: border-box;
}

/* 详情阅读：段落、图片、表格在居中栏内自适应 */
.notice-html-readonly :deep([data-slate-editor] p) {
	margin: 0.65em 0;
}

.notice-html-readonly :deep([data-slate-editor] img),
.notice-html-readonly :deep([data-slate-editor] iframe) {
	display: inline-block;
	vertical-align: middle;
	max-width: 100% !important;
	height: auto;
	margin-top: 12px;
	margin-bottom: 12px;
	border-radius: 4px;
	box-sizing: border-box;
	object-fit: contain;
}

.notice-html-readonly :deep([data-slate-editor] video) {
	display: block;
	width: 100% !important;
	max-width: 100% !important;
	min-height: 240px;
	height: auto;
	margin: 12px auto;
	border-radius: 4px;
	box-sizing: border-box;
	object-fit: contain;
	background: #000;
}

.notice-html-readonly :deep(.notice-video-playback-hint) {
	margin: 8px 0 16px;
	padding: 10px 12px;
	font-size: 13px;
	line-height: 1.6;
	color: var(--el-color-warning);
	background: var(--el-color-warning-light-9);
	border-radius: 6px;
}

.notice-html-readonly :deep([data-w-e-type='image']),
.notice-html-readonly :deep([data-slate-editor] span:has(> img)),
.notice-html-readonly :deep([data-slate-editor] div:has(> img)) {
	max-width: 100% !important;
	box-sizing: border-box;
}

.notice-html-readonly :deep([data-slate-editor] table) {
	display: block;
	max-width: 100%;
	overflow-x: auto;
}

.notice-html-readonly :deep([data-slate-editor] pre),
.notice-html-readonly :deep([data-slate-editor] blockquote) {
	max-width: 100%;
	overflow-x: auto;
}

.notice-html-readonly :deep([data-slate-editor] [style*='background']) {
	max-width: 100% !important;
	width: auto !important;
	min-height: 0;
	background-size: contain !important;
	background-repeat: no-repeat !important;
	background-position: center !important;
	box-sizing: border-box;
}
</style>
