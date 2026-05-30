<template>
	<fs-page>
		<fs-crud ref="crudRef" v-bind="crudBinding" />

		<vehicle-form-drawer
			v-model="drawerVisible"
			:mode="drawerMode"
			:data="currentRecord"
			:submit-loading="submitLoading"
			@submit="handleSubmit"
		/>

		<el-drawer v-model="moduleDrawerVisible" title="模块参数详情" size="60%" destroy-on-close>
			<module-table-editor v-model="modulePreviewData" readonly />
		</el-drawer>
	</fs-page>
</template>

<script setup lang="ts" name="vehicleInfo">
import { onMounted, ref } from 'vue';
import { useFs } from '@fast-crud/fast-crud';
import { errorNotification, successNotification, warningNotification } from '/@/utils/message';
import VehicleFormDrawer from './components/VehicleFormDrawer.vue';
import ModuleTableEditor from './components/ModuleTableEditor.vue';
import { createCrudOptions } from './crud';
import {
	createVehicle,
	getVehicleDetail,
	updateVehicle,
	type VehicleBasicItem,
	type VehicleModuleItem,
} from './api';

const submitLoading = ref(false);

const drawerVisible = ref(false);
const drawerMode = ref<'create' | 'edit' | 'view'>('create');
const currentRecord = ref<Partial<VehicleBasicItem> | null>(null);

const moduleDrawerVisible = ref(false);
const modulePreviewData = ref<VehicleModuleItem[]>([]);

const context = {
	openCreate,
	openView,
	openEdit,
	openModules,
};
const { crudBinding, crudRef, crudExpose } = useFs({ createCrudOptions, context });

function openCreate() {
	drawerMode.value = 'create';
	currentRecord.value = null;
	drawerVisible.value = true;
}

async function openView(row: VehicleBasicItem) {
	drawerMode.value = 'view';
	await openWithDetail(row.id);
}

async function openEdit(row: VehicleBasicItem) {
	drawerMode.value = 'edit';
	await openWithDetail(row.id);
}

async function openWithDetail(id: number) {
	try {
		const res = await getVehicleDetail(id);
		currentRecord.value = res?.data || null;
		drawerVisible.value = true;
	} catch (error) {
		errorNotification('获取详情失败');
	}
}

async function handleSubmit(payload: Partial<VehicleBasicItem>) {
	submitLoading.value = true;
	try {
		let res: any;
		if (drawerMode.value === 'edit' && currentRecord.value?.id) {
			res = await updateVehicle(currentRecord.value.id, payload);
		} else {
			res = await createVehicle(payload);
		}
		if (res?.code === 2000) {
			successNotification(drawerMode.value === 'edit' ? '修改成功' : '新增成功');
			drawerVisible.value = false;
			await crudExpose.doRefresh();
		} else {
			warningNotification(res?.msg || '保存失败');
		}
	} catch (error: any) {
		const msg = error?.response?.data?.msg || '保存失败';
		errorNotification(msg);
	} finally {
		submitLoading.value = false;
	}
}

async function openModules(row: VehicleBasicItem) {
	try {
		const res = await getVehicleDetail(row.id);
		const detail = res?.data || {};
		modulePreviewData.value = (detail.modules || []).map((item: VehicleModuleItem) => ({ ...item }));
		moduleDrawerVisible.value = true;
	} catch (error: any) {
		errorNotification(error?.response?.data?.msg || '获取模块参数失败');
	}
}

onMounted(() => {
	crudExpose.doRefresh();
});
</script>
