<template>
	<fs-page class="ai-assistant-manage-page">
		<fs-crud ref="crudRef" v-bind="crudBinding">
			<template #form_icon_image="{ form }">
				<FsIconUpload v-model="form.icon_image" />
			</template>
		</fs-crud>
		<AuthScopeDrawer
			v-model="authDrawerVisible"
			:assistant-id="authAssistantId"
			:assistant-name="authAssistantName"
			@refreshed="crudExpose.doRefresh()"
		/>
	</fs-page>
</template>

<script lang="ts" setup name="aiAssistantManage">
import { onMounted, ref } from 'vue';
import { useFs } from '@fast-crud/fast-crud';
import AuthScopeDrawer from './AuthScopeDrawer.vue';
import { createCrudOptions } from './crud';
import FsIconUpload from '/@/components/fsIconUpload/index.vue';

const authDrawerVisible = ref(false);
const authAssistantId = ref<number | null>(null);
const authAssistantName = ref('');

function openAuthManage(row: { id: number; name?: string }) {
	authAssistantId.value = row.id;
	authAssistantName.value = row.name || '';
	authDrawerVisible.value = true;
}

const context = { openAuthManage };
const { crudBinding, crudRef, crudExpose } = useFs({ createCrudOptions, context });

onMounted(() => {
	crudExpose.doRefresh();
});
</script>

<style scoped>
/* 编辑弹窗：仅开关表单项垂直居中（类挂在 el-form-item 上，勿用过于宽泛的后代选择器，以免 tableSelector 等错位） */
.ai-assistant-manage-page :deep(.el-form-item.ai-asst-form-switch .el-form-item__content) {
	display: flex;
	align-items: center;
	flex-wrap: wrap;
	min-height: 32px;
	line-height: 1;
}
.ai-assistant-manage-page :deep(.ai-asst-form-radio-group .el-radio-group) {
	display: flex;
	flex-wrap: wrap;
	gap: 10px;
	align-items: center;
}
.ai-assistant-manage-page :deep(.ai-asst-form-switch .el-switch__core) {
	border: 1px solid var(--el-border-color);
}
</style>

<!-- 弹窗常 teleport 到 body，与 .ai-assistant-manage-page 无 DOM 父子关系，需单独写 -->
<style>
.el-form-item.ai-asst-form-switch .el-form-item__content {
	display: flex;
	align-items: center;
	flex-wrap: wrap;
	min-height: 32px;
	line-height: 1;
}
.el-form-item.ai-asst-form-switch .el-switch__core {
	border: 1px solid var(--el-border-color);
}
.el-form-item.ai-asst-form-table-selector .el-form-item__content {
	display: block;
	width: 100%;
}
.el-form-item.ai-asst-form-table-selector .el-form-item__content > .tableSelector {
	width: 100%;
	max-width: 100%;
}
</style>
