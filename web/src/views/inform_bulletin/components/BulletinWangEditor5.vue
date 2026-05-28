<template>
	<div class="bulletin-wang5-editor">
		<Toolbar :editor="editorRef" :mode="mode" />
		<Editor
			:mode="mode"
			:defaultConfig="editorConfig"
			:style="{ height }"
			v-model="editorHtml"
			@onCreated="handleCreated"
			@onChange="handleChange"
		/>
	</div>
</template>

<script setup lang="ts">
/**
 * 宣传栏富文本：与通知模块相同技术栈，上传走宣传栏草稿接口。
 */
import '@wangeditor/editor/dist/css/style.css';
import { reactive, shallowRef, ref, watch, onBeforeUnmount } from 'vue';
import type { IDomEditor } from '@wangeditor/editor';
import { Toolbar, Editor } from '@wangeditor/editor-for-vue';
import { buildEditorMediaMenuConf } from '/@/views/inform_notic/utils/editorMediaUpload';

const props = withDefaults(
	defineProps<{
		getHtml?: string;
		bulletinId?: number | null;
		disable?: boolean;
		placeholder?: string;
		mode?: string;
		height?: string;
		enableImageUpload?: boolean;
	}>(),
	{
		getHtml: '',
		bulletinId: null,
		disable: false,
		placeholder: '请输入正文...',
		mode: 'default',
		height: '420px',
		enableImageUpload: true,
	}
);

const emit = defineEmits<{
	'update:getHtml': [string];
	'update:getText': [string];
	createdBulletinId: [number];
}>();

const editorRef = shallowRef<IDomEditor | undefined>();
const editorHtml = ref(props.getHtml || '');

const editorConfig = reactive({
	placeholder: props.placeholder,
	MENU_CONF: {} as Record<string, unknown>,
});

if (props.enableImageUpload) {
	editorConfig.MENU_CONF = buildEditorMediaMenuConf({
		uploadUrl: '/api/bulletin/admin/items/upload_editor_image/',
		entityIdField: 'bulletin_id',
		createdEntityIdKey: 'bulletin_id',
		getEntityId: () => props.bulletinId ?? null,
		onEntityCreated: (id) => emit('createdBulletinId', id),
	});
}

function handleCreated(editor: IDomEditor) {
	editorRef.value = editor;
	if (props.disable) {
		editor.disable();
	}
}

function handleChange(editor: IDomEditor) {
	emit('update:getHtml', editor.getHtml());
	emit('update:getText', editor.getText());
}

onBeforeUnmount(() => {
	const ed = editorRef.value;
	if (ed == null) return;
	ed.destroy();
	editorRef.value = undefined;
});

watch(
	() => props.disable,
	(disabled) => {
		const ed = editorRef.value;
		if (ed == null) return;
		disabled ? ed.disable() : ed.enable();
	}
);

watch(
	() => props.getHtml,
	(val) => {
		editorHtml.value = val ?? '';
	},
	{ deep: true }
);

watch(
	() => props.placeholder,
	(p) => {
		editorConfig.placeholder = p || '请输入正文...';
	}
);
</script>

<style scoped lang="scss">
.bulletin-wang5-editor {
	width: 100%;
	border: 1px solid var(--el-border-color-light, #ebeef5);
	border-radius: 4px;
	overflow: visible;

	:deep(.w-e-toolbar) {
		border-bottom: 1px solid var(--el-border-color-light, #ebeef5) !important;
	}
	:deep(.w-e-text-container) {
		border-top: none !important;
	}
	:deep([data-slate-editor] video) {
		display: block;
		max-width: 100%;
		min-height: 120px;
		margin: 12px 0;
		background: #000;
	}
}
</style>
