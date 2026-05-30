<template>

	<fs-page>

		<el-tabs v-model="filterTab" class="inbox-tabs">

			<el-tab-pane label="全部" name="all" />

			<el-tab-pane label="未读" name="unread" />

			<el-tab-pane label="紧急" name="urgent" />

		</el-tabs>



		<div class="toolbar">
			<el-button @click="fetchList">刷新</el-button>

		</div>
		<el-form :inline="true" class="query-form">
			<el-form-item label="标题">
				<el-input
					v-model="keyword"
					clearable
					placeholder="请输入通知标题关键词"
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

			<el-table-column prop="notice_title" label="标题" min-width="200" show-overflow-tooltip />

			<el-table-column prop="notice_type" label="类型" width="100">

				<template #default="{ row }">

					<el-tag :type="row.notice_type === 'urgent' ? 'danger' : 'info'" size="small">

						{{ row.notice_type === 'urgent' ? '紧急' : '普通' }}

					</el-tag>

				</template>

			</el-table-column>

			<el-table-column prop="publish_at" label="发布时间" width="170" />

			<el-table-column prop="read_status" label="状态" width="100">

				<template #default="{ row }">

					<el-tag v-if="row.read_status === 'unread'" type="warning" size="small">未读</el-tag>

					<el-tag v-else type="success" size="small">已读</el-tag>

				</template>

			</el-table-column>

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



<script lang="ts" setup name="noticeInbox">

import { onActivated, onMounted, ref, watch } from 'vue';

import { useRoute, useRouter } from 'vue-router';

import * as api from '/@/views/inform_notic/api';

import { NOTICE_INBOX_DETAIL_NAME } from '/@/views/inform_notic/routes';



const router = useRouter();

const route = useRoute();



const filterTab = ref<'all' | 'unread' | 'urgent'>('all');

const loading = ref(false);

const rows = ref<any[]>([]);

const page = ref(1);

const limit = ref(10);

const total = ref(0);
const keyword = ref('');
const publishRange = ref<string[]>([]);



function listParams() {

	const q: Record<string, any> = { page: page.value, limit: limit.value };
	const [publishStart, publishEnd] = publishRange.value || [];

	if (filterTab.value === 'unread') q.read_status = 'unread';

	if (filterTab.value === 'urgent') q.notice_type = 'urgent';
	if (keyword.value.trim()) q.title = keyword.value.trim();
	if (publishStart) q.publish_at_start = publishStart;
	if (publishEnd) q.publish_at_end = publishEnd;

	return q;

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



async function fetchList() {

	loading.value = true;

	try {

		const res: any = await api.inboxGetList(listParams());

		rows.value = res.data || [];

		total.value = res.total ?? 0;

	} finally {

		loading.value = false;

	}

}



function openDetail(row: any) {

	router

		.push({

			name: NOTICE_INBOX_DETAIL_NAME,

			params: { noticeId: String(row.notice) },

			query: { from: encodeURIComponent(route.fullPath) },

		})

		.catch(() => {});

}



function onRowClick(row: any) {

	openDetail(row);

}



onMounted(() => {

	fetchList();

});

// 收件箱在路由 meta 中可能开启 keep-alive，从通知管理等页返回时不会再次 onMounted，需在此刷新列表

onActivated(() => {

	fetchList();

});



watch(filterTab, () => {

	page.value = 1;

	fetchList();

});

</script>



<style scoped lang="scss">

.inbox-tabs {

	margin-bottom: 12px;

}

.toolbar {
	margin-bottom: 12px;
	display: flex;
	gap: 8px;
	align-items: center;
	flex-wrap: wrap;
	justify-content: flex-start;
}
.query-form {
	margin-bottom: 12px;
}

.pager {

	margin-top: 16px;

	display: flex;

	justify-content: flex-end;

}

</style>


