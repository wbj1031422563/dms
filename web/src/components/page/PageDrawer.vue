<template>
	<el-drawer
		v-bind="$attrs"
		class="dms-page-drawer"
		:model-value="modelValue"
		:title="title"
		:size="size"
		@update:model-value="$emit('update:modelValue', $event)"
	>
		<slot />
		<template v-if="$slots.footer" #footer><slot name="footer" /></template>
	</el-drawer>
</template>

<script setup lang="ts">
defineOptions({ inheritAttrs: false });
withDefaults(defineProps<{ modelValue: boolean; title?: string; size?: string | number }>(), { size: '50%' });
defineEmits<{ (e: 'update:modelValue', value: boolean): void }>();
</script>

<style lang="scss">
.el-drawer.dms-page-drawer {
	max-width: 100vw;
	.el-drawer__body {
		min-width: 0;
		min-height: 0;
		overflow: auto;
	}
	.el-form-item__content {
		min-width: 0;
	}
}
@media (max-width: 768px) {
	.el-drawer.dms-page-drawer.rtl,
	.el-drawer.dms-page-drawer.ltr {
		width: 100% !important;
	}
}
</style>
