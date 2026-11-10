<template>
	<div class="dms-page-toolbar" role="group" :aria-label="label">
		<div class="dms-page-toolbar__main"><slot /></div>
		<div v-if="$slots.actions" class="dms-page-toolbar__actions"><slot name="actions" /></div>
	</div>
</template>

<script setup lang="ts">
withDefaults(defineProps<{ label?: string }>(), { label: '筛选与操作' });
</script>

<style scoped lang="scss">
.dms-page-toolbar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	flex-wrap: wrap;
	gap: var(--dms-space-3);
	min-width: 0;
	&__main {
		flex: 1 1 auto;
	}
	&__main,
	&__actions {
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		gap: var(--dms-space-2);
		min-width: 0;
		max-width: 100%;
	}
	:deep(.el-button + .el-button) {
		margin-left: 0;
	}
}
</style>
