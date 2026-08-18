<template>
		<fs-page class="bi-report-manage-page">
			<fs-crud ref="crudRef" v-bind="crudBinding">
				<!-- 自定义图标上传插槽（复用 FsIconUpload 组件） -->
				<template #form_icon_image="{ form }">
					<FsIconUpload v-model="form.icon_image" :uploadFn="biReportUploadIcon" />
				</template>
			</fs-crud>
			<AuthScopeDrawer
				v-model="authDrawerVisible"
				:report-id="authReportId"
				:report-name="authReportName"
				@refreshed="crudExpose.doRefresh()"
			/>
		</fs-page>
	</template>

	<script lang="ts" setup name="biReportManage">
	import { onMounted, reactive, ref } from 'vue';
	import { useFs } from '@fast-crud/fast-crud';
	import AuthScopeDrawer from './AuthScopeDrawer.vue';
	import { createCrudOptions } from './crud';
	import { UploadIcon } from './api';
	import FsIconUpload from '/@/components/fsIconUpload/index.vue';

	const authDrawerVisible = ref(false);
	const authReportId = ref<number | null>(null);
	const authReportName = ref('');

	function openAuthManage(row: { id: number; name?: string }) {
		authReportId.value = row.id;
		authReportName.value = row.name || '';
		authDrawerVisible.value = true;
	}

	/** BI 报表图标上传函数（传给 FsIconUpload） */
	const biReportUploadIcon = (file: File) => UploadIcon(file);

	const context = reactive<any>({ openAuthManage });
	const { crudBinding, crudRef, crudExpose } = useFs({ createCrudOptions, context });
	context.crudExpose = crudExpose;

	onMounted(() => {
		crudExpose.doRefresh();
	});
	</script>

	<style scoped>
	.bi-report-manage-page :deep(.el-form-item.bi-rpt-form-switch .el-form-item__content) {
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		min-height: 32px;
		line-height: 1;
	}
	.bi-report-manage-page :deep(.bi-rpt-form-radio-group .el-radio-group) {
		display: flex;
		flex-wrap: wrap;
		gap: 10px;
		align-items: center;
	}
	.bi-report-manage-page :deep(.bi-rpt-form-switch .el-switch__core) {
		border: 1px solid var(--el-border-color);
	}
	</style>

	<style>
	.el-form-item.bi-rpt-form-switch .el-form-item__content {
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		min-height: 32px;
		line-height: 1;
	}
	.el-form-item.bi-rpt-form-switch .el-switch__core {
		border: 1px solid var(--el-border-color);
	}
	.el-form-item.bi-rpt-form-table-selector .el-form-item__content {
		display: block;
		width: 100%;
	}
	.el-form-item.bi-rpt-form-table-selector .el-form-item__content > .tableSelector {
		width: 100%;
		max-width: 100%;
	}
	</style>
