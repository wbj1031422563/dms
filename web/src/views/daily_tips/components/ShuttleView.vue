<template>
	<div class="shuttle-view">
		<el-card v-for="(line, idx) in lines" :key="idx" shadow="never" class="shuttle-line-card">
			<template #header>
				<span class="line-name">{{ line.name || `线路 ${idx + 1}` }}</span>
				<el-tag v-if="line.effective_days" size="small" type="info" class="line-tag">
					{{ formatDays(line.effective_days) }}
				</el-tag>
			</template>
			<p v-if="line.stops?.length" class="line-stops">
				<el-text type="info" size="small">途经：{{ (line.stops || []).join(' → ') }}</el-text>
			</p>
			<el-table :data="departureRows(line)" border size="small">
				<el-table-column prop="time" label="发车时刻" min-width="120" />
			</el-table>
			<p v-if="line.remark" class="line-remark">
				<el-text type="warning" size="small">{{ line.remark }}</el-text>
			</p>
		</el-card>
		<el-empty v-if="!lines.length" description="暂无班车线路" :image-size="64" />
	</div>
</template>

<script lang="ts" setup>
import { computed } from 'vue';

const props = defineProps<{
	data?: Record<string, any> | null;
}>();

const lines = computed(() => {
	const raw = props.data?.lines;
	return Array.isArray(raw) ? raw : [];
});

const DAY_LABELS: Record<string, string> = {
	'1': '周一',
	'2': '周二',
	'3': '周三',
	'4': '周四',
	'5': '周五',
	'6': '周六',
	'7': '周日',
};

function formatDays(effectiveDays: string) {
	const parts = String(effectiveDays)
		.split(',')
		.map((s) => s.trim())
		.filter(Boolean);
	if (!parts.length) return '每天';
	return parts.map((p) => DAY_LABELS[p] || p).join('、');
}

function departureRows(line: Record<string, any>) {
	const deps = line.departures || [];
	return (Array.isArray(deps) ? deps : []).map((time: string) => ({ time }));
}
</script>

<style scoped lang="scss">
.shuttle-view {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.shuttle-line-card {
	.line-name {
		font-weight: 600;
	}
	.line-tag {
		margin-left: 8px;
	}
	.line-stops {
		margin: 0 0 8px;
	}
	.line-remark {
		margin: 8px 0 0;
	}
}
</style>
