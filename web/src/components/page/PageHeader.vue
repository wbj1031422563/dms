<template>
	<header class="dms-page-header">
		<div class="dms-page-header__copy">
			<h1 class="dms-page-header__title">{{ title }}</h1>
			<p v-if="description" class="dms-page-header__description">{{ description }}</p>
		</div>
		<div v-if="$slots.actions" class="dms-page-header__actions"><slot name="actions" /></div>
	</header>
</template>

<script setup lang="ts">
defineProps<{ title: string; description?: string }>();
</script>

<style scoped lang="scss">
.dms-page-header {
	display: flex;
	flex-wrap: wrap;
	align-items: flex-start;
	justify-content: space-between;
	gap: var(--dms-space-4);
	min-width: 0;
	&__copy {
		flex: 1 1 var(--dms-page-header-copy-width);
		min-width: 0;
	}
	&__title {
		margin: 0;
		color: var(--dms-text-primary);
		font-size: var(--dms-font-xxl);
		font-weight: var(--dms-card-header-weight);
		overflow-wrap: anywhere;
	}
	&__description {
		margin: var(--dms-space-2) 0 0;
		color: var(--dms-text-secondary);
		font-size: var(--dms-font-md);
		line-height: 1.6;
		overflow-wrap: anywhere;
	}
	&__actions {
		display: flex;
		flex-wrap: wrap;
		gap: var(--dms-space-2);
		max-width: 100%;
		align-items: center;
	}
	&__actions :deep(.el-button + .el-button) {
		margin-left: 0;
	}
}
</style>
