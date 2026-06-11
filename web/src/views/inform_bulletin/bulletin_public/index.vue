<template>
	<fs-page>
		<p class="page-lead">
			<el-text type="info" size="small">
				氛围型资讯（活动、表彰、部门动态等），与「通知公告」数据独立；无需未读角标，按需浏览即可。
			</el-text>
		</p>
		<div class="toolbar">
			<el-button @click="fetchList">刷新</el-button>
		</div>
		<el-form :inline="true" class="query-form">
			<el-form-item label="分类">
				<el-select
					v-model="categoryId"
					clearable
					placeholder="全部"
					style="width: 160px"
					@change="onCategoryChange"
				>
					<el-option v-for="opt in categoryOptions" :key="String(opt.id)" :label="opt.name" :value="opt.id" />
				</el-select>
			</el-form-item>
			<el-form-item label="标题">
				<el-input
					v-model="keyword"
					clearable
					placeholder="关键词"
					style="width: 220px"
					@keyup.enter="onSearch"
				/>
			</el-form-item>
			<el-form-item>
				<el-button type="primary" @click="onSearch">查询</el-button>
				<el-button @click="onResetSearch">重置</el-button>
			</el-form-item>
		</el-form>

		<el-table v-loading="loading" :data="rows" border stripe style="width: 100%" @row-click="onRowClick">
			<el-table-column label="封面" width="76" align="center">
				<template #default="{ row }">
					<el-image
						v-if="row.cover"
						:src="rowCoverSrc(row)"
						fit="cover"
						class="list-cover-thumb"
						:preview-src-list="[rowCoverSrc(row)]"
						preview-teleported
						@click.stop
					/>
					<span v-else class="list-cover-placeholder">—</span>
				</template>
			</el-table-column>
			<el-table-column prop="title" label="标题" min-width="200" show-overflow-tooltip />
			<el-table-column prop="category_name" label="分类" width="120" show-overflow-tooltip />
			<el-table-column prop="summary" label="摘要" min-width="180" show-overflow-tooltip />
			<el-table-column prop="publish_at" label="发布时间" width="170" />
		</el-table>

		<div class="pager">
			<el-pagination
				v-model:current-page="page"
				v-model:page-size="limit"
				:total="total"
				:page-sizes="[10, 20, 50]"
				layout="total, sizes, prev, pager, next"
				@current-change="fetchList"
				@size-change="fetchList"
			/>
		</div>
	</fs-page>
</template>

<script lang="ts" setup name="bulletinPublic">
import { onActivated, onMounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import * as api from '/@/views/inform_bulletin/api';
import { BULLETIN_PUBLIC_DETAIL_NAME } from '/@/views/inform_bulletin/routes';
import { getMediaURL } from '/@/utils/baseUrl';

const router = useRouter();
const route = useRoute();

const loading = ref(false);
const rows = ref<any[]>([]);
const page = ref(1);
const limit = ref(10);
const total = ref(0);
const keyword = ref('');
const categoryId = ref<number | undefined>(undefined);
const categoryOptions = ref<{ id: number; name: string }[]>([]);

function mergeCategoryOptionsFromRows(list: any[]) {
	const map = new Map<number, string>();
	for (const opt of categoryOptions.value) {
		map.set(opt.id, opt.name);
	}
	for (const r of list || []) {
		const id = r?.category;
		const name = (r?.category_name || '').trim();
		if (id != null && name) map.set(Number(id), name);
	}
	categoryOptions.value = [...map.entries()]
		.map(([id, name]) => ({ id, name }))
		.sort((a, b) => a.name.localeCompare(b.name, 'zh-CN'));
}

async function loadCategoryOptions() {
	try {
		const res: any = await api.bulletinPublicList({ page: 1, limit: 200 });
		const list = res.data || [];
		mergeCategoryOptionsFromRows(list);
	} catch {
		/* 列表页不阻断 */
	}
}

async function fetchList() {
	loading.value = true;
	try {
		const q: Record<string, any> = {
			page: page.value,
			limit: limit.value,
			title: keyword.value.trim() || undefined,
		};
		if (categoryId.value != null) {
			q.category_id = categoryId.value;
		}
		const res: any = await api.bulletinPublicList(q);
		rows.value = res.data || [];
		total.value = res.total ?? 0;
		mergeCategoryOptionsFromRows(rows.value);
	} finally {
		loading.value = false;
	}
}

function onSearch() {
	page.value = 1;
	fetchList();
}

function onCategoryChange() {
	page.value = 1;
	fetchList();
}

function onResetSearch() {
	keyword.value = '';
	categoryId.value = undefined;
	page.value = 1;
	fetchList();
}

function rowCoverSrc(row: any) {
	const u = ((row?.cover_url as string) || (row?.cover as string) || '').trim();
	if (!u) return '';
	return getMediaURL(u);
}

function openDetail(row: any) {
	if (row?.id == null) return;
	router
		.push({
			name: BULLETIN_PUBLIC_DETAIL_NAME,
			params: { bulletinId: String(row.id) },
			query: { from: encodeURIComponent(route.fullPath) },
		})
		.catch(() => {});
}

function onRowClick(row: any, column: any) {
	if (column?.type === 'selection') return;
	openDetail(row);
}

function applyCategoryFromRouteQuery() {
	const qName = String(route.query.category_name || '').trim();
	if (!qName) return;
	const opt = categoryOptions.value.find((c) => c.name === qName);
	if (opt) categoryId.value = opt.id;
}

onMounted(async () => {
	await loadCategoryOptions();
	applyCategoryFromRouteQuery();
	fetchList();
});

onActivated(async () => {
	await loadCategoryOptions();
	applyCategoryFromRouteQuery();
	fetchList();
});
</script>

<style scoped lang="scss">
.page-lead {
	margin: 0 0 12px;
	line-height: 1.5;
}
.toolbar {
	margin-bottom: 12px;
}
.query-form {
	margin-bottom: 12px;
}
.pager {
	margin-top: 16px;
	display: flex;
	justify-content: flex-end;
}
.list-cover-thumb {
	width: 52px;
	height: 36px;
	border-radius: 6px;
	border: 1px solid var(--el-border-color-lighter);
	vertical-align: middle;
}
.list-cover-placeholder {
	color: var(--el-text-color-placeholder);
	font-size: 12px;
}
</style>
