<template>
	<el-tabs :model-value="statusTab" class="notice-tabs" @update:model-value="onStatusTabChange">
		<el-tab-pane label="草稿" name="draft" />
		<el-tab-pane label="已发布" name="published" />
		<el-tab-pane label="已撤回" name="revoked" />
		<el-tab-pane label="已归档" name="archived" />
	</el-tabs>

	<div class="toolbar">
		<el-button type="primary" v-auth="'noticeManage:Create'" @click="$emit('create')">新建通知</el-button>
		<el-button type="success" :disabled="!selectedCount" v-auth="'noticeManage:BatchPublish'" @click="$emit('batch-publish')">
			批量发布
		</el-button>
		<el-button type="danger" :disabled="!selectedCount" v-auth="'noticeManage:BatchDelete'"  @click="$emit('batch-delete')">
			批量删除
		</el-button>
		<el-button @click="$emit('refresh')">刷新</el-button>
	</div>

	<el-form :inline="true" :model="filters" class="query-form">
		<el-form-item label="标题">
			<el-input
				:model-value="filters.title"
				clearable
				placeholder="请输入标题关键词"
				style="width: 220px"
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
	margin-bottom: 12px;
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

