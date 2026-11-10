<template>
	<nav class="dms-page-pagination" :aria-label="label">
		<span class="dms-page-pagination__summary" role="status">{{
			unavailable ? '总数暂不可用' : `共 ${total} 条 · 第 ${page} / ${Math.max(1, Math.ceil(total / pageSize))} 页`
		}}</span>
		<div class="dms-page-pagination__controls">
			<el-select :model-value="pageSize" :disabled="disabled" aria-label="每页条数" class="dms-page-pagination__size" @change="resize">
				<el-option v-for="size in PAGE_SIZES" :key="size" :value="size" :label="`${size} 条/页`" />
			</el-select>
			<el-pagination
				:current-page="page"
				:page-size="pageSize"
				:total="total"
				:disabled="disabled"
				:small="compact"
				:pager-count="compact ? 5 : 7"
				layout="prev, pager, next"
				@update:current-page="navigate"
			/>
		</div>
	</nav>
</template>

<script setup lang="ts">
import { PAGE_SIZES, type PageChange } from './usePagedList';
import { useCompactPage } from './useCompactPage';
const props = withDefaults(
	defineProps<{ page: number; pageSize: number; total: number; disabled?: boolean; unavailable?: boolean; label?: string }>(),
	{ label: '列表分页' }
);
const emit = defineEmits<{ (e: 'change', value: PageChange): void }>();
const compact = useCompactPage();
function navigate(page: number) {
	if (!props.disabled && page !== props.page) emit('change', { page, pageSize: props.pageSize });
}
function resize(pageSize: number) {
	if (!props.disabled && pageSize !== props.pageSize) emit('change', { page: 1, pageSize });
}
</script>

<style scoped lang="scss">
.dms-page-pagination {
	display: flex;
	align-items: center;
	justify-content: space-between;
	flex-wrap: wrap;
	gap: var(--dms-space-3);
	margin-top: var(--dms-space-4);
	min-width: 0;
	&__summary {
		white-space: nowrap;
		color: var(--dms-text-secondary);
		font-size: var(--dms-font-sm);
	}
	&__controls {
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		gap: var(--dms-space-2);
		max-width: 100%;
	}
	&__size {
		width: var(--dms-page-control-width);
	}
}
</style>
