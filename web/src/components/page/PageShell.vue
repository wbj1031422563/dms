<template>
	<section class="dms-page-shell" :aria-label="title">
		<PageHeader :title="title" :description="description">
			<template v-if="$slots.actions" #actions><slot name="actions" /></template>
		</PageHeader>
		<slot />
	</section>
</template>

<script setup lang="ts">
import PageHeader from './PageHeader.vue';
defineProps<{ title: string; description?: string }>();
</script>

<style scoped lang="scss">
.dms-page-shell {
	display: flex;
	flex-direction: column;
	gap: var(--dms-space-5);
	min-width: 0;
	max-width: 100%;
	min-height: 100%;
	box-sizing: border-box;
	padding: var(--dms-space-5);
	background: var(--dms-page-bg);
	> :deep(*) {
		min-width: 0;
	}
}
@media (max-width: 768px) {
	.dms-page-shell {
		padding: var(--dms-space-3);
		gap: var(--dms-space-4);
	}
}
</style>
