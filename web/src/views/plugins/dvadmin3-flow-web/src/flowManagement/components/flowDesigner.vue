<template>
	<div>
		<el-drawer
			v-model="designerShow"
			size="80%"
			title="流程配置"
			class="flow-designer-drawer"
			append-to-body
			:close-on-click-modal="false"
			:close-on-press-escape="false"
			@close="closeClick"
		>
			<form-process-designer v-if="designData" v-model="designData"></form-process-designer>
		</el-drawer>
	</div>
</template>

<script lang="ts" setup>
import FormProcessDesigner from '../../wflow/admin/FormProcessDesigner.vue';
import { computed, onMounted, ref } from 'vue';
import request from '../../api/request.js';
import nodeType from '../../wflow/design/process/ProcessNodes.js';

const defaultFormConf = () => ({
	conf: {
		labelPosition: 'right',
		labelWidth: 100,
		size: 'default',
	},
	components: [],
});

function normalizeDesignData(data: Record<string, unknown> | undefined) {
	if (!data) return undefined;
	const process = data.process;
	return {
		...data,
		icon:
			data.icon ??
			({
				name: 'file-icons:omnigraffle',
				bgc: '#4C87F3',
				color: '#FFFFFF',
			} as const),
		formConf: data.formConf ?? defaultFormConf(),
		process: Array.isArray(process) && process.length > 0 ? process : [nodeType.Start.create()],
	};
}

const designData = ref<Record<string, unknown>>();

const props = defineProps({
	modelValue: Boolean,
	mainId: Number,
});
const emit = defineEmits(['update:modelValue', 'onClose', 'close']);

const designerShow = computed({
	get() {
		return props.modelValue;
	},
	set(val) {
		emit('update:modelValue', val);
	},
});

const getDesignData = () => {
	request({
		url: `/api/dvadmin3_flow/flow_info/${props.mainId}/`,
		method: 'get',
	})
		.then((res) => {
			designData.value = normalizeDesignData(res.data);
		})
		.catch(() => {
			designData.value = normalizeDesignData({
				name: '未命名流程',
				process: [nodeType.Start.create()],
			});
		});
};

const closeClick = () => {
	emit('close');
};

onMounted(() => {
	getDesignData();
});
</script>

<style scoped>
:deep(.flow-designer-drawer .el-drawer__body) {
	height: calc(100% - 55px);
	padding: 0;
	overflow: hidden;
}
:deep(.flow-designer-drawer .w-designer) {
	height: 100%;
}
:deep(.flow-designer-drawer .el-container) {
	height: 100%;
}
</style>
