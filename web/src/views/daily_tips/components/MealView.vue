<template>
	<div class="meal-view">
		<el-tabs v-model="dayTab" class="meal-tabs">
			<el-tab-pane label="工作日" name="weekday" />
			<el-tab-pane label="周末" name="weekend" />
		</el-tabs>
		<el-table :data="mealRows" border size="small" class="meal-table">
			<el-table-column prop="label" label="餐次" width="100" />
			<el-table-column prop="time" label="时段" min-width="160">
				<template #default="{ row }">
					<span>{{ row.time || '—' }}</span>
				</template>
			</el-table-column>
		</el-table>
		<p v-if="data?.remark" class="meal-remark">
			<el-text type="info" size="small">{{ data.remark }}</el-text>
		</p>
	</div>
</template>

<script lang="ts" setup>
import { computed, ref } from 'vue';

const props = defineProps<{
	data?: Record<string, any> | null;
}>();

const dayTab = ref<'weekday' | 'weekend'>('weekday');

const MEALS = [
	{ key: 'breakfast', label: '早餐' },
	{ key: 'lunch', label: '午餐' },
	{ key: 'dinner', label: '晚餐' },
];

const mealRows = computed(() => {
	const block = props.data?.[dayTab.value] || {};
	return MEALS.map((m) => ({
		label: m.label,
		time: block[m.key] ?? '',
	}));
});
</script>

<style scoped lang="scss">
.meal-view {
	.meal-table {
		margin-top: 8px;
	}
	.meal-remark {
		margin: 12px 0 0;
	}
}
</style>
