<template>
	<fs-page>
		<fs-crud ref="crudRef" v-bind="crudBinding">
			<template #cell_icon="scope" style="text-align: center">
				<div style="text-align: center; margin-left: 25px">
					<iconify :icon="scope.row.icon.name" :style="{ background: scope.row.icon.bgc, color: scope.row.icon.color }" height="20" />
				</div>
			</template>
			<template #actionbar-left>
				<el-button type="primary" @click="onCreate">新建流程</el-button>
			</template>
			<template #cell-rowHandle-left="scope">
				<el-button type="primary" text size="small" @click="onView(scope)"
					>查看
					<el-icon>
						<View />
					</el-icon>
				</el-button>
				<el-button type="primary" text size="small" @click="onEdit(scope)"
					>编辑
					<el-icon>
						<EditPen />
					</el-icon>
				</el-button>
			</template>
		</fs-crud>
		<flowProcess v-if="processShow" v-model="processShow" :mainId="mainId" @close="closeClick"></flowProcess>
		<flow-designer v-if="designerShow" v-model="designerShow" :mainId="mainId" @close="closeClick"></flow-designer>
	</fs-page>
</template>

<script lang="ts" setup>
import { ref, onMounted } from 'vue';
import { useFs } from '@fast-crud/fast-crud';
import { createCrudOptions } from './crud';

const { crudBinding, crudRef, crudExpose } = useFs({ createCrudOptions });
import request from '../api/request.js';
import nodeType from '../wflow/design/process/ProcessNodes.js';
import { Icon as iconify } from '@iconify/vue';
import flowProcess from './components/flowProcess.vue';
import FlowDesigner from './components/flowDesigner.vue';

const processShow = ref(false);
const designerShow = ref(false);
const mainId = ref();
const onCreate = () => {
	request({
		url: '/api/dvadmin3_flow/flow_info/',
		method: 'post',
		data: {
			name: '未命名流程',
			icon: {
				name: 'file-icons:omnigraffle',
				bgc: '#4C87F3',
				color: '#FFFFFF',
			},
			groupId: null,
			content_type: null,
			operation: null,
			formConf: {
				conf: {
					labelPosition: 'right', //标签位置
					labelWidth: 100, //标签宽度，
					size: 'default',
				},
				components: [],
			},
			//流程json
			process: [nodeType.Start.create()],
			remark: null,
		},
	}).then((res) => {
		// 与「编辑」一致：用抽屉打开设计器。/flowDesigner 未在动态路由中注册，新开页会 404。
		const flowId = res.data?.flow_id;
		if (flowId == null) return;
		mainId.value = flowId;
		designerShow.value = true;
	});
};

const onEdit = ({ row }) => {
	const { id } = row;
	mainId.value = id;
	designerShow.value = true;
	// router.push('/flowDesigner?id='+id)
};

const onView = ({ row }) => {
	const { id } = row;
	mainId.value = id;
	processShow.value = true;
};
const closeClick = () => {
  console.log(8888)
  crudExpose.doRefresh();
}
// 页面打开后获取列表数据
onMounted(() => {
	crudExpose.doRefresh();
});
</script>
