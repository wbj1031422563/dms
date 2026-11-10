<template>
	<el-tabs :model-value="statusTab" class="notice-tabs" @update:model-value="onStatusTabChange">
		<el-tab-pane label="草稿" name="draft" />
		<el-tab-pane label="已发布" name="published" />
		<el-tab-pane label="已撤回" name="revoked" />
		<el-tab-pane label="已归档" name="archived" />
	</el-tabs>

	<PageToolbar class="toolbar" label="通知批量操作">
		<el-button type="primary" v-auth="'noticeManage:Create'" @click="$emit('create')">新建通知</el-button>
		<el-button type="success" :disabled="!selectedCount || loading || busy" v-auth="'noticeManage:BatchPublish'" @click="$emit('batch-publish')">
			批量发布
		</el-button>
		<el-button type="danger" :disabled="!selectedCount || loading || busy" v-auth="'noticeManage:BatchDelete'" @click="$emit('batch-delete')">
			批量删除
		</el-button>
		<el-button :loading="loading" @click="$emit('refresh')">刷新</el-button>
	</PageToolbar>

	<el-form :inline="true" :model="filters" class="query-form">
		<el-form-item label="标题">
			<el-input
				:model-value="filters.title"
				clearable
				placeholder="请输入标题关键词"
				class="query-field"
				@update:model-value="onTitleChange"
				@keyup.enter="$emit('search')"
			/>
		</el-form-item>
		<el-form-item label="发布时间">
			<el-date-picker
				:model-value="filters.publishRange"
				type="datetimerange"
				value-format="YYYY-MM-DD HH:mm:ss"
				range-separator="至"
				start-placeholder="开始时间"
				end-placeholder="结束时间"
				class="query-range"
				@update:model-value="onPublishRangeChange"
			/>
		</el-form-item>
		<el-form-item label="创建时间">
			<el-date-picker
				:model-value="filters.createRange"
				type="datetimerange"
				value-format="YYYY-MM-DD HH:mm:ss"
				range-separator="至"
				start-placeholder="开始时间"
				end-placeholder="结束时间"
				class="query-range"
				@update:model-value="onCreateRangeChange"
			/>
		</el-form-item>
		<el-form-item>
			<el-button type="primary" @click="$emit('search')">查询</el-button>
			<el-button @click="$emit('reset')">重置</el-button>
		</el-form-item>
	</el-form>
	<p v-if="filtersPending" class="query-pending" role="status">筛选条件已修改，点击查询后生效</p>
</template>

<script lang="ts" setup>
import PageToolbar from '/@/components/page/PageToolbar.vue';
type StatusTab = 'draft' | 'published' | 'revoked' | 'archived';

type QueryFilters = {
	title: string;
	publishRange: string[];
	createRange: string[];
};

const props = defineProps<{
	statusTab: StatusTab;
	filters: QueryFilters;
	selectedCount: number;
	loading?: boolean;
	busy?: boolean;
	filtersPending?: boolean;
}>();

const emit = defineEmits<{
	(e: 'update:statusTab', value: StatusTab): void;
	(e: 'update:filters', value: QueryFilters): void;
	(e: 'create'): void;
	(e: 'batch-publish'): void;
	(e: 'batch-delete'): void;
	(e: 'refresh'): void;
	(e: 'search'): void;
	(e: 'reset'): void;
}>();

function onStatusTabChange(value: string | number) {
	emit('update:statusTab', value as StatusTab);
}

function onTitleChange(value: string) {
	emit('update:filters', { ...props.filters, title: value || '' });
}

function onPublishRangeChange(value: string[] | null) {
	emit('update:filters', { ...props.filters, publishRange: value || [] });
}

function onCreateRangeChange(value: string[] | null) {
	emit('update:filters', { ...props.filters, createRange: value || [] });
}
</script>

<style scoped lang="scss">
.notice-tabs {
	margin-bottom: var(--dms-space-3);
}
.toolbar {
	margin-bottom: var(--dms-space-3);
}
.query-pending {
	color: var(--dms-text-secondary);
	font-size: var(--dms-font-sm);
	margin: 0 0 var(--dms-space-3);
}
.query-form {
	display: flex;
	flex-wrap: wrap;
	gap: var(--dms-space-3);
	margin-bottom: var(--dms-space-4);
	:deep(.el-form-item) {
		margin: 0;
		max-width: 100%;
		min-width: 0;
	}
	:deep(.el-form-item__content) {
		min-width: 0;
	}
	.query-field {
		width: var(--dms-page-control-wide);
		max-width: 100%;
	}
	.query-range {
		width: var(--dms-page-control-range);
		max-width: 100%;
	}
}
@media (max-width: 768px) {
	.query-form {
		:deep(.el-form-item) {
			width: 100%;
		}
		:deep(.el-form-item__content) {
			flex: 1;
		}
		.query-field,
		.query-range {
			width: 100%;
		}
	}
}
</style>
