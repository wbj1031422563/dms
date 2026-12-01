<template>
	<fs-page>
		<fs-crud ref="crudRef" v-bind="crudBinding">
			<template #header-middle>
				<el-tabs v-model="tabActivted" @tab-click="onTabClick">
					<el-tab-pane label="我的发布" name="send"></el-tab-pane>
					<el-tab-pane label="我的接收" name="receive"></el-tab-pane>
				</el-tabs>
			</template>
		</fs-crud>
	</fs-page>
</template>

<script lang="ts" setup name="messageCenter">
import { ref, onMounted } from 'vue';
import { useRoute } from 'vue-router';
import { useFs } from '@fast-crud/fast-crud';
import createCrudOptions from './crud';
import { MarkAllRead } from './api';
import { messageCenterStore } from '/@/stores/messageCenter';

//tab选择
const route = useRoute();
const tabActivted = ref(route.query.tab === 'receive' ? 'receive' : 'send');
const onTabClick = (tab: any) => {
	const { paneName } = tab;
	tabActivted.value = paneName;
	crudExpose.doRefresh();
};

const context: any = { tabActivted }; //将 tabActivted 通过context传递给crud.tsx
// 初始化crud配置
const { crudRef, crudBinding, crudExpose } = useFs({ createCrudOptions, context });

// 页面打开后：先一键标记全部已读（清除角标），再刷新列表保持"已读"状态一致
onMounted(() => {
	MarkAllRead()
		.then(() => {
			const store = messageCenterStore();
			store.setUnread(0);
			crudExpose.doRefresh();
		})
		.catch(() => {
			crudExpose.doRefresh();
		});
});
</script>
