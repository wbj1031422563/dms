<template>
	<el-tabs :model-value="statusTab" class="bulletin-tabs" @update:model-value="onStatusTabChange">
		<el-tab-pane label="草稿" name="draft" />
		<el-tab-pane label="已发布" name="published" />
		<el-tab-pane label="已下架" name="offline" />
		<el-tab-pane label="已归档" name="archived" />
	</el-tabs>

	<div class="toolbar">
		<el-button type="primary" v-auth="'bulletinManage:Create'" @click="$emit('create')">新建宣传</el-button>
		<el-button type="danger" :disabled="!selectedCount" v-auth="'bulletinManage:Delete'" @click="$emit('batch-delete')">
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
</script>

<style scoped lang="scss">
.bulletin-tabs {
	margin-bottom: 8px;
}
.toolbar {
	margin-bottom: 12px;
	display: flex;
	gap: 8px;
}
.query-form {
	margin-bottom: 12px;
}
</style>
