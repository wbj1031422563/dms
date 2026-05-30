<template>
	<div class="module-editor">
		<div class="module-header">
			<div class="title">模块参数</div>
			<el-button v-if="!readonly" type="primary" plain @click="handleAdd">新增参数</el-button>
		</div>
		<el-table :data="innerValue" border>
			<el-table-column label="模块名称" min-width="140">
				<template #default="{ row, $index }">
					<el-input
						v-if="!readonly"
						:model-value="innerValue[$index].module_name"
						placeholder="请输入模块名称"
						@update:model-value="handleModuleNameChange($index, $event)"
					/>
					<span v-else>{{ row.module_name }}</span>
				</template>
			</el-table-column>
			<el-table-column label="模块参数" min-width="140">
				<template #default="{ row, $index }">
					<el-input
						v-if="!readonly"
						:model-value="innerValue[$index].module_param"
						placeholder="请输入模块参数"
						@update:model-value="handleModuleParamChange($index, $event)"
					/>
					<span v-else>{{ row.module_param }}</span>
				</template>
			</el-table-column>
			<el-table-column label="参数值" min-width="160">
				<template #default="{ row, $index }">
					<el-input
						v-if="!readonly"
						:model-value="innerValue[$index].param_value"
						placeholder="请输入参数值"
						@update:model-value="handleParamValueChange($index, $event)"
					/>
					<span v-else>{{ row.param_value }}</span>
				</template>
			</el-table-column>
			<el-table-column v-if="!readonly" label="操作" width="90" fixed="right">
				<template #default="{ $index }">
					<el-button type="danger" link @click="handleDelete($index)">删除</el-button>
				</template>
			</el-table-column>
		</el-table>
	</div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue';
import type { VehicleModuleItem } from '../api';

const props = defineProps<{
	modelValue: VehicleModuleItem[];
	readonly?: boolean;
}>();

const emit = defineEmits<{
	(e: 'update:modelValue', value: VehicleModuleItem[]): void;
}>();

const innerValue = ref<VehicleModuleItem[]>([]);

function cloneList(list?: VehicleModuleItem[]) {
	return (list || []).map((item) => ({ ...item }));
}

watch(
	() => props.modelValue,
	(val) => {
		innerValue.value = cloneList(val);
	},
	{ immediate: true, deep: true }
);

function emitChange() {
	emit('update:modelValue', cloneList(innerValue.value));
}

function handleFieldChange(index: number, key: 'module_name' | 'module_param' | 'param_value', value: string) {
	const next = cloneList(innerValue.value);
	next[index] = {
		...next[index],
		[key]: value,
	};
	innerValue.value = next;
	emitChange();
}

function handleModuleNameChange(index: number, value: string | number) {
	handleFieldChange(index, 'module_name', `${value ?? ''}`);
}

function handleModuleParamChange(index: number, value: string | number) {
	handleFieldChange(index, 'module_param', `${value ?? ''}`);
}

function handleParamValueChange(index: number, value: string | number) {
	handleFieldChange(index, 'param_value', `${value ?? ''}`);
}

function handleAdd() {
	innerValue.value = [
		...cloneList(innerValue.value),
		{
			module_name: '',
			module_param: '',
			param_value: '',
		},
	];
	emitChange();
}

function handleDelete(index: number) {
	const next = cloneList(innerValue.value);
	next.splice(index, 1);
	innerValue.value = next;
	emitChange();
}
</script>

<style scoped lang="scss">
.module-header {
	display: flex;
	align-items: center;
	justify-content: space-between;
	margin-bottom: 10px;
}

.title {
	font-size: 14px;
	font-weight: 600;
}
</style>
