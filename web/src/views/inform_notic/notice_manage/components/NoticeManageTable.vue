<template>
	<p v-if="compact" class="table-scroll-hint">左右滑动表格查看完整内容和操作</p>
	<el-table
		v-loading="loading"
		:data="rows"
		border
		stripe
		class="notice-manage-table"
		style="width: 100%"
		@selection-change="onSelectionChange"
		@row-click="onRowClick"
	>
		<template #empty>
			<PageState
				:title="hasFilters ? '没有匹配的通知' : '暂无通知'"
				:action-label="hasFilters ? '清空筛选' : '刷新通知'"
				@action="hasFilters ? $emit('reset') : $emit('refresh')"
			/>
		</template>
		<el-table-column type="selection" width="48" />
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
				<span class="op-cell" @click.stop>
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
				</span>
			</template>
		</el-table-column>
	</el-table>

	<div class="pager">
		<el-pagination
			:current-page="page"
			:page-size="limit"
			:total="total"
			:page-sizes="[10, 20, 50, 100]"
			layout="total, sizes, prev, pager, next"
			@update:current-page="onPageChange"
			@update:page-size="onLimitChange"
		/>
	</div>
</template>

<script lang="ts" setup>
import PageState from '/@/components/page/PageState.vue';
import { useCompactPage } from '/@/components/page/useCompactPage';
const compact = useCompactPage();
const props = defineProps<{
	loading: boolean;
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
	(e: 'update:page', value: number): void;
	(e: 'update:limit', value: number): void;
	(e: 'reset'): void;
	(e: 'refresh'): void;
}>();

function onSelectionChange(rows: any[]) {
	emit('selection-change', rows);
}

function onRowClick(row: any, column: any, event?: MouseEvent) {
	emit('row-click', row, column, event);
}

function onPageChange(value: number) {
	emit('update:page', value);
}

function onLimitChange(value: number) {
	emit('update:limit', value);
}
</script>

<style scoped lang="scss">
.table-scroll-hint {
	margin: 0 0 var(--dms-space-2);
	color: var(--dms-text-secondary);
	font-size: var(--dms-font-sm);
}
.pager {
	margin-top: var(--dms-space-4);
	display: flex;
	justify-content: flex-end;
	max-width: 100%;
	overflow-x: auto;
}
.notice-manage-table :deep(.el-table__body tr) {
	cursor: pointer;
}
.op-cell {
	display: inline-flex;
	flex-wrap: wrap;
	align-items: center;
	gap: var(--dms-space-1);
	:deep(.el-button + .el-button) {
		margin-left: 0;
	}
}
</style>
