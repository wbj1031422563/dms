<template>
	<fs-page>
		<p class="page-lead">
			<el-text type="info" size="small">就餐时间、班车时刻等日常运行信息，结构化展示，便于快速查阅。</el-text>
		</p>
		<el-form :inline="true" class="query-form">
			<el-form-item label="分类">
				<el-select v-model="category" clearable placeholder="全部" style="width: 140px" @change="fetchList">
					<el-option v-for="c in categoryOptions" :key="c.value" :label="c.label" :value="c.value" />
				</el-select>
			</el-form-item>
			<el-form-item label="关键词">
				<el-input v-model="keyword" clearable placeholder="标题/摘要" style="width: 200px" @keyup.enter="onSearch" />
			</el-form-item>
			<el-form-item label="时间">
				<el-select v-model="timeRange" style="width: 120px" @change="fetchList">
					<el-option label="全部" value="all" />
					<el-option label="今日" value="today" />
					<el-option label="本周" value="week" />
				</el-select>
			</el-form-item>
			<el-form-item>
				<el-button type="primary" @click="onSearch">查询</el-button>
				<el-button @click="onReset">重置</el-button>
			</el-form-item>
		</el-form>

		<div v-loading="loading" class="category-blocks">
			<section v-for="block in groupedBlocks" :key="block.category" class="category-block">
				<h3 class="block-title">{{ block.label }}</h3>
				<ul v-if="block.items.length" class="tip-list">
					<li
						v-for="row in block.items"
						:key="row.id"
						class="tip-item"
						@click="openDetail(row.id)"
					>
						<div class="tip-item-head">
							<span class="tip-title">{{ row.title }}</span>
							<el-tag v-if="row.has_override" type="warning" size="small" effect="plain">临时调整</el-tag>
							<el-tag v-if="row.is_pinned" type="danger" size="small" effect="plain">置顶</el-tag>
						</div>
						<p v-if="row.summary" class="tip-summary">{{ row.summary }}</p>
					</li>
				</ul>
				<el-empty v-else :image-size="48" description="暂无贴士" />
			</section>
		</div>
	</fs-page>
</template>

<script lang="ts" setup name="dailyTipsCenter">
import { computed, onMounted, ref } from 'vue';
import { useRouter } from 'vue-router';
import * as api from '/@/views/daily_tips/api';
import { DAILY_TIPS_CENTER_DETAIL_NAME } from '/@/views/daily_tips/routes';

const CATEGORY_OPTIONS = [
	{ value: 'meal', label: '就餐时间' },
	{ value: 'shuttle', label: '班车信息' },
	{ value: 'office', label: '办公提示' },
	{ value: 'other', label: '其他' },
];

const router = useRouter();
const loading = ref(false);
const rows = ref<any[]>([]);
const category = ref('');
const keyword = ref('');
const timeRange = ref('all');
const categoryOptions = CATEGORY_OPTIONS;

const groupedBlocks = computed(() => {
	const map = new Map<string, any[]>();
	for (const c of CATEGORY_OPTIONS) {
		map.set(c.value, []);
	}
	for (const r of rows.value) {
		const cat = r.category || 'other';
		if (!map.has(cat)) map.set(cat, []);
		map.get(cat)!.push(r);
	}
	const cats = category.value ? [category.value] : CATEGORY_OPTIONS.map((c) => c.value);
	return cats.map((cat) => ({
		category: cat,
		label: CATEGORY_OPTIONS.find((c) => c.value === cat)?.label || cat,
		items: map.get(cat) || [],
	}));
});

async function fetchList() {
	loading.value = true;
	try {
		const res: any = await api.dailyTipsGetList({
			limit: 200,
			category: category.value || undefined,
			keyword: keyword.value || undefined,
			time_range: timeRange.value,
		});
		rows.value = res?.data?.data ?? res?.data ?? [];
	} finally {
		loading.value = false;
	}
}

function onSearch() {
	fetchList();
}

function onReset() {
	category.value = '';
	keyword.value = '';
	timeRange.value = 'all';
	fetchList();
}

function openDetail(id: number) {
	router.push({ name: DAILY_TIPS_CENTER_DETAIL_NAME, params: { tipId: String(id) } });
}

onMounted(fetchList);
</script>

<style scoped lang="scss">
.page-lead {
	margin: 0 0 12px;
}
.category-blocks {
	display: flex;
	flex-direction: column;
	gap: 20px;
}
.block-title {
	margin: 0 0 8px;
	font-size: 16px;
	font-weight: 600;
}
.tip-list {
	list-style: none;
	margin: 0;
	padding: 0;
}
.tip-item {
	padding: 12px 14px;
	border: 1px solid var(--el-border-color-lighter);
	border-radius: 8px;
	margin-bottom: 8px;
	cursor: pointer;
	transition: border-color 0.2s;
	&:hover {
		border-color: var(--el-color-primary);
	}
}
.tip-item-head {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.tip-title {
	font-weight: 500;
}
.tip-summary {
	margin: 6px 0 0;
	font-size: 13px;
	color: var(--el-text-color-secondary);
}
</style>
