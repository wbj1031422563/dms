<template>
	<div class="dms-page-state" :data-state="kind" :role="kind === 'error' ? 'alert' : 'status'" :aria-busy="kind === 'loading'">
		<template v-if="kind === 'loading'">
			<p class="dms-page-state__detail">{{ title }}</p>
			<el-skeleton :rows="4" animated />
		</template>
		<el-empty v-else :image-size="80">
			<template v-if="kind === 'error' || kind === 'forbidden'" #image>
				<el-icon class="dms-page-state__icon"><WarningFilled /></el-icon>
			</template>
			<template #description>
				<p class="dms-page-state__title">{{ title }}</p>
				<p v-if="description" class="dms-page-state__detail">{{ description }}</p>
			</template>
			<el-button v-if="actionLabel" type="primary" plain @click="$emit('action')">{{ actionLabel }}</el-button>
		</el-empty>
	</div>
</template>

<script setup lang="ts">
import { WarningFilled } from '@element-plus/icons-vue';
withDefaults(defineProps<{ kind?: 'loading' | 'empty' | 'error' | 'forbidden'; title: string; description?: string; actionLabel?: string }>(), {
	kind: 'empty',
});
defineEmits<{ (e: 'action'): void }>();
</script>

<style scoped lang="scss">
.dms-page-state {
	min-width: 0;
	padding: var(--dms-space-4);
	&__title {
		margin: 0;
		color: var(--dms-text-primary);
		font-size: var(--dms-font-md);
		overflow-wrap: anywhere;
	}
	&__detail {
		margin: var(--dms-space-2) 0;
		color: var(--dms-text-secondary);
		font-size: var(--dms-font-sm);
		line-height: 1.6;
		overflow-wrap: anywhere;
	}
	&__icon {
		font-size: var(--dms-page-state-icon-size);
		color: var(--dms-color-warning);
	}
}
</style>
