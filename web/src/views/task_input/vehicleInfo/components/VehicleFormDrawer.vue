<template>
	<el-drawer v-model="visible" :title="title" size="65%" destroy-on-close>
		<el-form ref="formRef" :model="formData" :rules="rules" label-width="110px">
			<el-row :gutter="16">
				<el-col :span="12"><el-form-item label="产品类别" prop="product_type"><el-input v-model="formData.product_type" :disabled="readonly" /></el-form-item></el-col>
				<el-col :span="12"><el-form-item label="平台" prop="platform"><el-input v-model="formData.platform" :disabled="readonly" /></el-form-item></el-col>
				<el-col :span="12"><el-form-item label="机型" prop="model_type"><el-input v-model="formData.model_type" :disabled="readonly" /></el-form-item></el-col>
				<el-col :span="12"><el-form-item label="出场编号" prop="dispatch_number"><el-input v-model="formData.dispatch_number" :disabled="readonly" /></el-form-item></el-col>
				<el-col :span="12"><el-form-item label="长*宽*高(m)"><el-input v-model="formData.dimension" :disabled="readonly" /></el-form-item></el-col>
				<el-col :span="12"><el-form-item label="整机重量" prop="weight"><el-input v-model="formData.weight" :disabled="readonly" /></el-form-item></el-col>
				<el-col :span="12"><el-form-item label="前/后轴荷"><el-input v-model="formData.axle_load" :disabled="readonly" /></el-form-item></el-col>
				<el-col :span="12"><el-form-item label="前/后轮荷"><el-input v-model="formData.wheel_load" :disabled="readonly" /></el-form-item></el-col>
				<el-col :span="24"><el-form-item label="质心参数"><el-input v-model="formData.center" :disabled="readonly" /></el-form-item></el-col>
			</el-row>
		</el-form>

		<module-table-editor v-model="formData.modules" :readonly="readonly" />

		<template #footer>
			<el-button @click="visible = false">关闭</el-button>
			<el-button v-if="!readonly" type="primary" :loading="submitLoading" @click="handleSubmit">保存</el-button>
		</template>
	</el-drawer>
</template>

<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue';
import type { FormInstance, FormRules } from 'element-plus';
import ModuleTableEditor from './ModuleTableEditor.vue';
import type { VehicleBasicItem, VehicleModuleItem } from '../api';

const props = defineProps<{
	modelValue: boolean;
	mode: 'create' | 'edit' | 'view';
	data?: Partial<VehicleBasicItem> | null;
	submitLoading?: boolean;
}>();

const emit = defineEmits<{
	(e: 'update:modelValue', value: boolean): void;
	(e: 'submit', payload: Partial<VehicleBasicItem>): void;
}>();

const formRef = ref<FormInstance>();
const visible = computed({
	get: () => props.modelValue,
	set: (val: boolean) => emit('update:modelValue', val),
});
const readonly = computed(() => props.mode === 'view');
const title = computed(() => (props.mode === 'create' ? '新增车辆信息' : props.mode === 'edit' ? '修改车辆信息' : '查看车辆信息'));

const formData = reactive<{
	product_type: string;
	platform: string;
	model_type: string;
	dispatch_number: string;
	dimension: string;
	weight: string;
	axle_load: string;
	wheel_load: string;
	center: string;
	modules: VehicleModuleItem[];
}>({
	product_type: '',
	platform: '',
	model_type: '',
	dispatch_number: '',
	dimension: '',
	weight: '',
	axle_load: '',
	wheel_load: '',
	center: '',
	modules: [],
});

function assignFormData(val?: Partial<VehicleBasicItem> | null) {
	formData.product_type = val?.product_type || '';
	formData.platform = val?.platform || '';
	formData.model_type = val?.model_type || '';
	formData.dispatch_number = val?.dispatch_number || '';
	formData.dimension = val?.dimension || '';
	formData.weight = `${val?.weight ?? ''}`;
	formData.axle_load = val?.axle_load || '';
	formData.wheel_load = val?.wheel_load || '';
	formData.center = val?.center || '';
	formData.modules = (val?.modules || []).map((item) => ({
		id: item.id,
		module_name: item.module_name || '',
		module_param: item.module_param || '',
		param_value: item.param_value || '',
	}));
}

const rules: FormRules = {
	product_type: [{ required: true, message: '请输入产品类别', trigger: 'blur' }],
	platform: [{ required: true, message: '请输入平台', trigger: 'blur' }],
	model_type: [{ required: true, message: '请输入机型', trigger: 'blur' }],
	dispatch_number: [{ required: true, message: '请输入出场编号', trigger: 'blur' }],
	weight: [{ required: true, message: '请输入整机重量', trigger: 'blur' }],
};

watch(
	() => props.data,
	(val) => {
		assignFormData(val);
	},
	{ immediate: true, deep: true }
);

watch(
	() => props.modelValue,
	async (opened) => {
		if (opened) {
			assignFormData(props.data);
			await nextTick();
			formRef.value?.clearValidate();
		} else {
			await nextTick();
			formRef.value?.resetFields();
			formRef.value?.clearValidate();
			assignFormData(null);
		}
	}
);

async function handleSubmit() {
	if (!formRef.value) return;
	await formRef.value.validate();
	emit('submit', {
		product_type: formData.product_type,
		platform: formData.platform,
		model_type: formData.model_type,
		dispatch_number: formData.dispatch_number,
		dimension: formData.dimension,
		weight: formData.weight,
		axle_load: formData.axle_load,
		wheel_load: formData.wheel_load,
		center: formData.center,
		modules: formData.modules,
	});
}
</script>
