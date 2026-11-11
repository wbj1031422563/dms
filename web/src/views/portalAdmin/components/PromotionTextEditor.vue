<template>
	<div class="promotion-editor">
		<div ref="toolbar" aria-label="文字格式">
			<span class="ql-formats">
				<select class="ql-size" aria-label="字号">
					<option value="small">小号</option>
					<option selected>标准</option>
					<option value="large">大号</option>
					<option value="huge">特大</option>
				</select>
				<select class="ql-color" aria-label="文字颜色"></select>
			</span>
			<span class="ql-formats">
				<button type="button" class="ql-bold" aria-label="加粗" title="加粗"></button>
				<button type="button" class="ql-italic" aria-label="斜体" title="斜体"></button>
				<button type="button" class="ql-underline" aria-label="下划线" title="下划线"></button>
				<button type="button" class="ql-clean" aria-label="清除格式" title="清除格式"></button>
			</span>
		</div>
		<div ref="host" />
	</div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue';
import Quill, { Delta } from 'quill';
import 'quill/dist/quill.snow.css';
import type { PromotionTextRun } from '/@/api/portalPromotions';

const props = defineProps<{ modelValue: PromotionTextRun[]; disabled?: boolean }>();
const emit = defineEmits<{ (e: 'update:modelValue', value: PromotionTextRun[]): void }>();
const toolbar = ref<HTMLElement>();
const host = ref<HTMLElement>();
let editor: Quill | undefined;

function changed() {
	const runs = editor?.getContents().ops.filter((op) => typeof op.insert === 'string') as PromotionTextRun[] | undefined;
	emit('update:modelValue', runs || []);
}

onMounted(() => {
	if (!host.value || !toolbar.value) return;
	editor = new Quill(host.value, {
		theme: 'snow',
		placeholder: '输入文字，选中内容后调整格式',
		formats: ['size', 'color', 'bold', 'italic', 'underline'],
		modules: { toolbar: toolbar.value },
		readOnly: props.disabled,
	});
	editor.root.setAttribute('aria-label', '投放文字');
	editor.root.setAttribute('role', 'textbox');
	editor.root.setAttribute('aria-multiline', 'true');
	editor.setContents(new Delta(props.modelValue), 'silent');
	editor.on('text-change', changed);
});

watch(
	() => props.modelValue,
	(value) => {
		if (editor && JSON.stringify(value) !== JSON.stringify(editor.getContents().ops)) editor.setContents(new Delta(value), 'silent');
	}
);
watch(
	() => props.disabled,
	(value) => editor?.enable(!value)
);
onBeforeUnmount(() => editor?.off('text-change', changed));
</script>

<style scoped lang="scss">
.promotion-editor {
	min-width: 0;
}
.promotion-editor :deep(.ql-editor) {
	min-height: 7rem;
	max-height: 16rem;
}
</style>
