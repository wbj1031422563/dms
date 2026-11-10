<template>
	<PageTable
		:loading="loading"
		:error="error"
		:rows="rows"
		selection
		label="通知列表"
		error-title="通知列表加载失败"
		retry-label="重新加载通知"
		border
		stripe
		class="notice-manage-table"
		style="width: 100%"
		@selection-change="onSelectionChange"
		@row-click="onRowClick"
		@retry="$emit('refresh')"
	>
		<template #empty>
			<PageState
				:title="hasFilters ? '没有匹配的通知' : '暂无通知'"
				:action-label="hasFilters ? '清空筛选' : '刷新通知'"
				@action="hasFilters ? $emit('reset') : $emit('refresh')"
			/>
		</template>
		<el-table-column type="selection" width="48" :selectable="() => !loading && !busy" />
		<el-table-column prop="title" label="标题" min-width="160" show-overflow-tooltip />
		<el-table-column prop="notice_type" label="类型" width="100">
			<template #default="{ row }">
				<el-tag :type="row.notice_type === 'urgent' ? 'danger' : 'info'" size="small">
					{{ row.notice_type === 'urgent' ? '紧急' : '普通' }}
				</el-tag>
			</template>
		</el-table-column>
		<el-table-column prop="status" label="状态" width="90">
			<template #default="{ row }">{{ statusLabel(row.status) }}</template>
		</el-table-column>
		<el-table-column prop="category_name" label="分类" width="100" show-overflow-tooltip />
		<el-table-column prop="publish_at" label="发布时间" width="170" />
		<el-table-column prop="create_datetime" label="创建时间" width="170" />
		<el-table-column label="操作" width="340" :fixed="compact ? false : 'right'">
			<template #default="{ row }">
				<PageTableActions :disabled="loading || busy">
					<el-button
						v-if="row.status === 'draft' || row.status === 'revoked'"
						type="primary"
						link
						v-auth="'noticeManage:Update'"
						@click="$emit('edit', row)"
					>
						编辑
					</el-button>
					<el-button
						v-if="row.status === 'draft' || row.status === 'revoked'"
						type="primary"
						link
						v-auth="'noticeManage:Publish'"
						@click="$emit('publish', row)"
					>
						发布
					</el-button>
					<el-button v-if="row.status === 'published'" type="warning" link v-auth="'noticeManage:Revoke'" @click="$emit('revoke', row)">
						撤回
					</el-button>
					<el-button v-if="row.status === 'published'" type="success" link v-auth="'noticeManage:RePush'" @click="$emit('re-push', row)">
						补推
					</el-button>
					<el-button v-if="row.status === 'published'" type="primary" link v-auth="'noticeManage:Archive'" @click="$emit('archive', row)">
						归档
					</el-button>
					<el-button v-if="row.status === 'published'" type="primary" link v-auth="'noticeManage:ReadStats'" @click="$emit('stats', row)">
						阅读统计
					</el-button>
					<el-button type="danger" link v-auth="'noticeManage:Delete'" @click="$emit('delete', row)">删除</el-button>
				</PageTableActions>
			</template>
		</el-table-column>
	</PageTable>
	<PagePagination
		:page="page"
		:page-size="limit"
		:total="total"
		:disabled="loading || error || busy"
		:unavailable="error"
		label="通知分页"
		@change="$emit('change-page', $event)"
	/>
</template>

<script lang="ts" setup>
import PageState from '/@/components/page/PageState.vue';
import PageTable from '/@/components/page/PageTable.vue';
import PageTableActions from '/@/components/page/PageTableActions.vue';
import PagePagination from '/@/components/page/PagePagination.vue';
import type { PageChange } from '/@/components/page/usePagedList';
import { useCompactPage } from '/@/components/page/useCompactPage';
const compact = useCompactPage();
const props = defineProps<{
	loading: boolean;
	error?: boolean;
	busy?: boolean;
	rows: any[];
	page: number;
	limit: number;
	total: number;
	statusLabel: (status: string) => string;
	hasFilters?: boolean;
}>();

const emit = defineEmits<{
	(e: 'selection-change', rows: any[]): void;
	(e: 'row-click', row: any, column: any, event?: MouseEvent): void;
	(e: 'edit', row: any): void;
	(e: 'publish', row: any): void;
	(e: 'revoke', row: any): void;
	(e: 're-push', row: any): void;
	(e: 'archive', row: any): void;
	(e: 'stats', row: any): void;
	(e: 'delete', row: any): void;
	(e: 'change-page', value: PageChange): void;
	(e: 'reset'): void;
	(e: 'refresh'): void;
}>();

function onSelectionChange(rows: any[]) {
	emit('selection-change', rows);
}

function onRowClick(row: any, column: any, event?: MouseEvent) {
	if (props.loading || props.busy) return;
	emit('row-click', row, column, event);
}
</script>

<style scoped lang="scss">
.notice-manage-table :deep(.el-table__body tr) {
	cursor: pointer;
}
</style>
