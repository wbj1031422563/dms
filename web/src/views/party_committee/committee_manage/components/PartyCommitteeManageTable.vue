<template>
	<el-table
		v-loading="loading"
		:data="rows"
		border
		stripe
		class="party-committee-manage-table"
		style="width: 100%"
		@selection-change="onSelectionChange"
		@row-click="onRowClick"
	>
		<el-table-column type="selection" width="48" />
		<el-table-column label="封面" width="72" align="center">
			<template #default="{ row }">
				<el-image
					v-if="row.cover"
					:src="manageCoverSrc(row)"
					fit="cover"
					class="manage-cover-thumb"
					:preview-src-list="[manageCoverSrc(row)]"
					preview-teleported
					@click.stop
				/>
				<span v-else class="manage-cover-empty">—</span>
			</template>
		</el-table-column>
		<el-table-column prop="title" label="标题" min-width="160" show-overflow-tooltip />
		<el-table-column prop="category_name" label="分类" width="100" show-overflow-tooltip />
		<el-table-column prop="status" label="状态" width="96">
			<template #default="{ row }">{{ rowStatusLabel(row) }}</template>
		</el-table-column>
		<el-table-column prop="show_on_home" label="首页" width="72">
			<template #default="{ row }">
				<el-tag :type="row.show_on_home ? 'success' : 'info'" size="small">{{ row.show_on_home ? '是' : '否' }}</el-tag>
			</template>
		</el-table-column>
		<el-table-column prop="weight" label="权重" width="72" />
		<el-table-column prop="publish_at" label="发布时间" width="170" />
		<el-table-column prop="create_datetime" label="创建时间" width="170" />
		<el-table-column label="操作" width="260" fixed="right">
			<template #default="{ row }">
				<span class="op-cell" @click.stop>
					<el-button
						v-if="row.status === 'draft' || row.status === 'offline'"
						type="primary"
						link
						v-auth="'partyCommitteeManage:Update'"
						@click="$emit('edit', row)"
					>
						编辑
					</el-button>
					<el-button
						v-if="row.status === 'draft' || row.status === 'offline'"
						type="primary"
						link
						v-auth="'partyCommitteeManage:Publish'"
						@click="$emit('publish', row)"
					>
						发布
					</el-button>
					<el-button
						v-if="row.status === 'published'"
						type="success"
						link
						v-auth="'partyCommitteeManage:RePush'"
						@click="$emit('re-push', row)"
					>
						补推
					</el-button>
					<el-button
						v-if="row.status === 'published'"
						type="warning"
						link
						v-auth="'partyCommitteeManage:Offline'"
						@click="$emit('offline', row)"
					>
						下架
					</el-button>
					<el-button
						v-if="row.status === 'published' || row.status === 'offline'"
						type="primary"
						link
						v-auth="'partyCommitteeManage:Archive'"
						@click="$emit('archive', row)"
					>
						归档
					</el-button>
					<el-button type="danger" link v-auth="'partyCommitteeManage:Delete'" @click="$emit('delete', row)">删除</el-button>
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
import { getMediaURL } from '/@/utils/baseUrl';

function manageCoverSrc(row: any) {
	const u = ((row?.cover_url as string) || (row?.cover as string) || '').trim();
	if (!u) return '';
	return getMediaURL(u);
}

const props = defineProps<{
	loading: boolean;
	rows: any[];
	page: number;
	limit: number;
	total: number;
	rowStatusLabel: (row: any) => string;
}>();

const emit = defineEmits<{
	(e: 'selection-change', rows: any[]): void;
	(e: 'row-click', row: any, column: any, event?: MouseEvent): void;
	(e: 'edit', row: any): void;
	(e: 'publish', row: any): void;
	(e: 're-push', row: any): void;
	(e: 'offline', row: any): void;
	(e: 'archive', row: any): void;
	(e: 'delete', row: any): void;
	(e: 'update:page', value: number): void;
	(e: 'update:limit', value: number): void;
}>();

function onSelectionChange(rows: any[]) {
	emit('selection-change', rows);
}

function onRowClick(row: any, column: any, event?: MouseEvent) {
	emit('row-click', row, column, event);
}

function onPageChange(v: number) {
	emit('update:page', v);
}

function onLimitChange(v: number) {
	emit('update:limit', v);
}
</script>

<style scoped lang="scss">
.pager {
	margin-top: 12px;
	display: flex;
	justify-content: flex-end;
}
.manage-cover-thumb {
	width: 48px;
	height: 32px;
	border-radius: 6px;
	border: 1px solid var(--el-border-color-lighter);
	vertical-align: middle;
}
.manage-cover-empty {
	color: var(--el-text-color-placeholder);
	font-size: 12px;
}
</style>
