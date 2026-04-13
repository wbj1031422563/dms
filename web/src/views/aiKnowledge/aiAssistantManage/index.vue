<template>
	<fs-page class="ai-assistant-manage-page">
		<fs-crud ref="crudRef" v-bind="crudBinding" />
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
/* 编辑弹窗：标签与开关/单选垂直居中；开关轨道加描边，避免「悬浮无框」观感 */
.ai-assistant-manage-page :deep(.ai-asst-form-control .el-form-item__content) {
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
