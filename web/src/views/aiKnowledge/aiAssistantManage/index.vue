<template>
	<fs-page>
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
