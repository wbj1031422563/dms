<template>
	<fieldset class="dms-page-table-actions" :disabled="disabled" :aria-label="label" @click.stop><slot /></fieldset>
</template>
<script setup lang="ts">
withDefaults(defineProps<{ disabled?: boolean; label?: string }>(), { label: '行操作' });
</script>
<style scoped lang="scss">
.dms-page-table-actions {
	display: flex;
	align-items: center;
	flex-wrap: wrap;
	gap: var(--dms-space-2);
	min-inline-size: 0;
	margin: 0;
	padding: 0;
	border: 0;
	:deep(.el-button + .el-button) {
		margin-left: 0;
	}
}
</style>
