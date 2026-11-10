<template>
	<section class="dms-page-section" :aria-label="label || title">
		<h2 v-if="title" class="dms-page-section__title">{{ title }}</h2>
		<slot />
	</section>
</template>

<script setup lang="ts">
defineProps<{ title?: string; label?: string }>();
</script>

<style scoped lang="scss">
.dms-page-section {
	min-width: 0;
	max-width: 100%;
	box-sizing: border-box;
	padding: var(--dms-space-4);
	border: 1px solid var(--dms-card-border);
	border-radius: var(--dms-radius-md);
	background: var(--dms-card-bg);
	box-shadow: var(--dms-shadow-card);
	&__title {
		margin: 0 0 var(--dms-space-4);
		color: var(--dms-text-primary);
		font-size: var(--dms-font-lg);
		font-weight: var(--dms-card-header-weight);
	}
}
</style>
