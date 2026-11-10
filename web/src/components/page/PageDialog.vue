<template>
	<el-dialog
		v-bind="$attrs"
		class="dms-page-dialog"
		:model-value="modelValue"
		:title="title"
		:width="width"
		@update:model-value="$emit('update:modelValue', $event)"
	>
		<slot />
		<template v-if="$slots.footer" #footer><slot name="footer" /></template>
	</el-dialog>
</template>

<script setup lang="ts">
defineOptions({ inheritAttrs: false });
withDefaults(defineProps<{ modelValue: boolean; title?: string; width?: string | number }>(), { width: '640px' });
defineEmits<{ (e: 'update:modelValue', value: boolean): void }>();
</script>

<style lang="scss">
.el-dialog.dms-page-dialog {
	display: flex;
	flex-direction: column;
	max-width: calc(100vw - 2 * var(--dms-space-4));
	max-height: calc(100vh - 2 * var(--dms-space-5));
	max-height: calc(100dvh - 2 * var(--dms-space-5));
	margin: var(--dms-space-5) auto;
	.el-dialog__header,
	.el-dialog__footer {
		flex-shrink: 0;
	}
	.el-dialog__body {
		min-height: 0;
		min-width: 0;
		overflow: auto;
	}
}
.el-dialog.dms-page-dialog.is-fullscreen {
	max-width: 100vw;
	max-height: 100dvh;
	margin: 0;
}
</style>
