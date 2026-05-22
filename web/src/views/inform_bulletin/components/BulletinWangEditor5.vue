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
import { ElMessage } from 'element-plus';
import type { IDomEditor } from '@wangeditor/editor';
import { Toolbar, Editor } from '@wangeditor/editor-for-vue';
import { request } from '/@/utils/service';
import { getBaseURL } from '/@/utils/baseUrl';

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
	editorConfig.MENU_CONF = {
		uploadImage: {
			maxFileSize: 5 * 1024 * 1024,
			allowedFileTypes: ['image/*'],
			async customUpload(file: File, insertFn: (url: string, alt: string, href: string) => void) {
				const data = new FormData();
				data.append('file', file);
				try {
					let currentId = props.bulletinId || null;
					const res: any = await request({
						url: '/api/bulletin/admin/items/upload_editor_image/',
						method: 'post',
						timeout: 60000,
						headers: { 'Content-Type': 'multipart/form-data' },
						data: (() => {
							if (currentId) {
								data.append('bulletin_id', String(currentId));
							}
							return data;
						})(),
					});
					const createdId = Number(res?.data?.bulletin_id || 0);
					if (!currentId && createdId > 0) {
						currentId = createdId;
						emit('createdBulletinId', createdId);
						ElMessage.success('已自动创建草稿');
					}
					const raw = res?.data?.url;
					if (!raw) {
						ElMessage.error('上传失败：未返回文件地址');
						return;
					}
					const url = getBaseURL(raw);
					insertFn(url, file.name || 'image', url);
				} catch {
					ElMessage.error('图片上传失败');
				}
			},
		},
	};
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
}
</style>
