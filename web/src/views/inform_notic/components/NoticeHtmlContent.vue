<template>
	<!--
		与编辑页共用 wangEditor 的 Editor 实例（只读），排版与编辑态一致，
		避免手写 CSS 与官方样式冲突、来回修补。
	-->
	<div class="notice-html-readonly">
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
import { onBeforeUnmount, ref, shallowRef, watch } from 'vue';

const props = withDefaults(
	defineProps<{
		html?: string;
	}>(),
	{ html: '' }
);

/** 与 editor-for-vue 的 v-model 同步，由组件内部 watch 驱动 setHtml */
const editorHtml = ref(props.html || '');
const editorRef = shallowRef<IDomEditor | null>(null);

const editorConfig = {
	readOnly: true,
	autoFocus: false,
};

function handleCreated(editor: IDomEditor) {
	editorRef.value = editor;
}

watch(
	() => props.html,
	(val) => {
		editorHtml.value = val ?? '';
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
}

/*
 * editor-for-vue 根节点写死 height:100%，详情页父级多为 auto；
 * 内层 w-e 也默认 100% 高度，只读展示改为随内容增高，避免裁切或空白过高。
 */
.notice-html-readonly :deep(> div) {
	height: auto !important;
	min-height: 48px;
}

.notice-html-readonly :deep(.w-e-text-container) {
	height: auto !important;
}

.notice-html-readonly :deep(.w-e-scroll) {
	height: auto !important;
	overflow-y: visible !important;
}

.notice-html-readonly :deep([data-slate-editor]) {
	min-height: 0 !important;
}
</style>
