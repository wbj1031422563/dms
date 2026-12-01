<template>
	<div class="portal-card-order" role="group" :aria-label="'调整 ' + title">
		<el-button :icon="ArrowUp" :disabled="disabled || index === 0" :aria-label="title + '上移'" title="上移" @click="$emit('shift', -1)" />
		<el-button :icon="ArrowDown" :disabled="disabled || index === count - 1" :aria-label="title + '下移'" title="下移" @click="$emit('shift', 1)" />
		<el-dropdown v-if="destinations.length" trigger="click" @command="$emit('move', $event)">
			<el-button :icon="Switch" :disabled="disabled" :aria-label="'移动 ' + title + ' 到其他栏'" title="移到其他栏" />
			<template #dropdown>
				<el-dropdown-menu>
					<el-dropdown-item v-for="column in destinations" :key="column.flag" :command="column.flag">{{ column.label }}</el-dropdown-item>
				</el-dropdown-menu>
			</template>
		</el-dropdown>
	</div>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { ArrowDown, ArrowUp, Switch } from '@element-plus/icons-vue';

const props = defineProps<{
	title: string;
	index: number;
	count: number;
	column: string;
	columns: { flag: string; label: string }[];
	disabled?: boolean;
}>();
defineEmits<{ shift: [direction: -1 | 1]; move: [flag: string] }>();
const destinations = computed(() => props.columns.filter((column) => column.flag !== props.column));
</script>

<style scoped>
.portal-card-order {
	display: inline-flex;
	gap: var(--dms-space-1);
}
.portal-card-order :deep(.el-button) {
	margin: 0;
	padding-inline: var(--dms-space-2);
}
</style>
