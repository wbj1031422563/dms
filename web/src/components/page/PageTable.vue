<template>
	<section class="dms-page-table" :aria-label="label" :aria-busy="loading">
		<p v-if="compact && scrollHint && !error" class="dms-page-table__hint">左右滑动表格查看完整内容和操作</p>
		<div v-if="selection && !error" class="dms-page-table__selection">
			<span role="status">已选 {{ selectedCount }} 条（仅当前页）</span>
			<el-button size="small" text :disabled="loading || !selectedCount" @click="clearSelection">清空选择</el-button>
		</div>
		<PageState v-if="error" kind="error" :title="errorTitle" :action-label="retryLabel" @action="$emit('retry')" />
		<el-table v-else ref="table" v-bind="$attrs" v-loading="loading" :data="rows" :row-key="rowKey" @selection-change="onSelection">
			<slot />
			<template #empty
				><slot name="empty"><PageState :title="emptyTitle" :action-label="emptyAction" @action="$emit('empty-action')" /></slot
			></template>
		</el-table>
	</section>
</template>

<script setup lang="ts">
import { nextTick, ref, watch } from 'vue';
import type { TableInstance } from 'element-plus';
import PageState from './PageState.vue';
import { useCompactPage } from './useCompactPage';
defineOptions({ inheritAttrs: false });
const props = withDefaults(
	defineProps<{
		rows: object[];
		loading?: boolean;
		error?: boolean;
		selection?: boolean;
		scrollHint?: boolean;
		rowKey?: string;
		label: string;
		errorTitle?: string;
		retryLabel?: string;
		emptyTitle?: string;
		emptyAction?: string;
	}>(),
	{ rowKey: 'id', scrollHint: true, errorTitle: '列表加载失败', retryLabel: '重新加载', emptyTitle: '暂无数据' }
);
const emit = defineEmits<{ (e: 'selection-change', value: object[]): void; (e: 'retry'): void; (e: 'empty-action'): void }>();
const table = ref<TableInstance>();
const selectedCount = ref(0),
	compact = useCompactPage();
function onSelection(rows: object[]) {
	selectedCount.value = rows.length;
	emit('selection-change', rows);
}
function clearSelection() {
	table.value?.clearSelection();
	onSelection([]);
}
watch(
	() => [props.rows, props.loading, props.error],
	async () => {
		clearSelection();
		await nextTick();
		table.value?.clearSelection();
	}
);
defineExpose({ clearSelection });
</script>

<style scoped lang="scss">
.dms-page-table {
	min-width: 0;
	width: 100%;
	&__hint,
	&__selection {
		color: var(--dms-text-secondary);
		font-size: var(--dms-font-sm);
		margin: 0 0 var(--dms-space-2);
	}
	&__selection {
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		gap: var(--dms-space-2);
	}
}
</style>
