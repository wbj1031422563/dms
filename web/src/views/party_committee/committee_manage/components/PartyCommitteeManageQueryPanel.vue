<template>
	<el-tabs :model-value="statusTab" class="party-committee-tabs" @update:model-value="onStatusTabChange">
		<el-tab-pane label="草稿" name="draft" />
		<el-tab-pane label="已发布" name="published" />
		<el-tab-pane label="已下架" name="offline" />
		<el-tab-pane label="已归档" name="archived" />
	</el-tabs>

	<div class="toolbar">
		<el-button type="primary" v-auth="'partyCommitteeManage:Create'" @click="$emit('create')">新建党委宣传</el-button>
		<el-button type="success" :disabled="!selectedCount" v-auth="'partyCommitteeManage:BatchPublish'" @click="$emit('batch-publish')">
			批量发布
		</el-button>
		<el-button type="danger" :disabled="!selectedCount" v-auth="'partyCommitteeManage:Delete'" @click="$emit('batch-delete')">
			批量删除
		</el-button>
		<el-button @click="$emit('refresh')">刷新</el-button>
	</div>

	<el-form :inline="true" :model="filters" class="query-form">
		<el-form-item label="标题">
			<el-input
				:model-value="filters.title"
				clearable
				placeholder="关键词"
				style="width: 220px"
				@update:model-value="onTitleChange"
				@keyup.enter="$emit('search')"
			/>
		</el-form-item>
		<el-form-item label="分类">
			<el-select
				:model-value="filters.categoryId"
				clearable
				placeholder="全部"
				style="width: 180px"
				@update:model-value="onCategoryChange"
			>
				<el-option v-for="c in categoryOptions" :key="c.id" :label="c.name" :value="c.id" />
			</el-select>
		</el-form-item>
		<el-form-item label="发布状态">
			<el-select
				:model-value="filters.lifecycle"
				:disabled="statusTab !== 'published'"
				placeholder="全部"
				style="width: 180px"
				@update:model-value="onLifecycleChange"
			>
				<el-option label="全部" value="all" />
				<el-option label="有效（未过期）" value="active" />
				<el-option label="已过期" value="expired" />
			</el-select>
		</el-form-item>
		<el-form-item label="发布时间">
			<el-date-picker
				:model-value="filters.publishRange"
				type="datetimerange"
				value-format="YYYY-MM-DD HH:mm:ss"
				range-separator="至"
				start-placeholder="开始时间"
				end-placeholder="结束时间"
				style="width: 360px"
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
				style="width: 360px"
				@update:model-value="onCreateRangeChange"
			/>
		</el-form-item>
		<el-form-item>
			<el-button type="primary" @click="$emit('search')">查询</el-button>
			<el-button @click="$emit('reset')">重置</el-button>
		</el-form-item>
	</el-form>
</template>

<script lang="ts" setup>
type StatusTab = 'draft' | 'published' | 'offline' | 'archived';

type QueryFilters = {
	title: string;
	categoryId: number | '' | null;
	lifecycle: 'all' | 'active' | 'expired';
	publishRange: string[];
	createRange: string[];
};

const props = defineProps<{
	statusTab: StatusTab;
	filters: QueryFilters;
	selectedCount: number;
	categoryOptions: { id: number; name: string }[];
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

function onCategoryChange(value: number | '' | null | undefined) {
	emit('update:filters', { ...props.filters, categoryId: value === undefined ? '' : value });
}

function onLifecycleChange(value: 'all' | 'active' | 'expired' | undefined) {
	emit('update:filters', { ...props.filters, lifecycle: value || 'all' });
}

function onPublishRangeChange(value: string[] | null) {
	emit('update:filters', { ...props.filters, publishRange: value || [] });
}

function onCreateRangeChange(value: string[] | null) {
	emit('update:filters', { ...props.filters, createRange: value || [] });
}
</script>

<style scoped lang="scss">
.party-committee-tabs {
	margin-bottom: 8px;
}
.toolbar {
	margin-bottom: 12px;
	display: flex;
	gap: 8px;
	justify-content: flex-start;
}
.query-form {
	margin-bottom: 12px;
}
</style>
