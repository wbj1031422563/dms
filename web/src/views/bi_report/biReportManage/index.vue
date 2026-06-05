<template>
	<fs-page class="bi-report-manage-page">
		<!-- 类型切换 -->
		<div class="manage-type-bar">
			<el-radio-group v-model="activeType" @change="onTypeChange">
				<el-radio-button value="bi_report">BI报表</el-radio-button>
				<el-radio-button value="ai_assistant">AI助手</el-radio-button>
			</el-radio-group>
		</div>

		<fs-crud ref="crudRef" v-bind="crudBinding">
			<template #form_icon_image="{ form }">
				<FsIconUpload v-model="form.icon_image" />
			</template>
		</fs-crud>
		<AuthScopeDrawer
			v-model="authDrawerVisible"
			:report-id="authReportId"
			:report-name="authReportName"
			:type="activeType"
			@refreshed="crudExpose.doRefresh()"
		/>
	</fs-page>
</template>

<script lang="ts" setup name="biReportManage">
import { onMounted, ref, nextTick } from 'vue';
import { useFs } from '@fast-crud/fast-crud';
import AuthScopeDrawer from './AuthScopeDrawer.vue';
import { createCrudOptions } from './crud';
import FsIconUpload from '/@/components/fsIconUpload/index.vue';

const activeType = ref<'bi_report' | 'ai_assistant'>('bi_report');

const authDrawerVisible = ref(false);
const authReportId = ref<number | null>(null);
const authReportName = ref('');

function openAuthManage(row: { id: number; name?: string }) {
	authReportId.value = row.id;
	authReportName.value = row.name || '';
	authDrawerVisible.value = true;
}

function onTypeChange() {
	crudExpose.doRefresh();
}

const context = { openAuthManage, activeType };
const { crudBinding, crudRef, crudExpose } = useFs({ createCrudOptions, context });

onMounted(() => {
	crudExpose.doRefresh();
});
</script>

<style scoped>
.manage-type-bar {
	margin-bottom: 12px;
}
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
