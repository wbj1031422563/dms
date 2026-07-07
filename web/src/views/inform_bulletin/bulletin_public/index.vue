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
			<el-form-item label="标题">
				<el-input
					v-model="keyword"
					clearable
					placeholder="关键词"
					style="width: 220px"
					@keyup.enter="onSearch"
				/>
			</el-form-item>
			<el-form-item label="发布时间">
				<el-date-picker
					v-model="publishRange"
					type="datetimerange"
					value-format="YYYY-MM-DD HH:mm:ss"
					range-separator="至"
					start-placeholder="开始时间"
					end-placeholder="结束时间"
					style="width: 360px"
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
const publishRange = ref<string[]>([]);

async function fetchList() {
	loading.value = true;
	try {
		const [publishStart, publishEnd] = publishRange.value || [];
		const q: Record<string, any> = {
			page: page.value,
			limit: limit.value,
			title: keyword.value.trim() || undefined,
		};
		if (publishStart) q.publish_at_start = publishStart;
		if (publishEnd) q.publish_at_end = publishEnd;
		const res: any = await api.bulletinPublicList(q);
		rows.value = res.data || [];
		total.value = res.total ?? 0;
	} finally {
		loading.value = false;
	}
}

function onSearch() {
	page.value = 1;
	fetchList();
}

function onResetSearch() {
	keyword.value = '';
	publishRange.value = [];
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

onMounted(() => {
	fetchList();
});

onActivated(() => {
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
