<template>
	<fs-page>
		<div class="product-basic-page">
			<el-card shadow="never" class="query-card">
				<el-form :inline="true" :model="queryForm">
					<el-form-item label="关键字">
						<el-input v-model="queryForm.keyword" clearable placeholder="节点编码/节点名称" @keyup.enter="handleQuery" />
					</el-form-item>
					<el-form-item label="状态">
						<el-select v-model="queryForm.status" style="width: 130px">
							<el-option label="全部" value="" />
							<el-option label="启用" :value="0" />
							<el-option label="禁用" :value="1" />
						</el-select>
					</el-form-item>
					<el-form-item>
						<el-button type="primary" :loading="loading" @click="handleQuery">查询节点</el-button>
						<el-button @click="handleResetQuery">重置</el-button>
					</el-form-item>
				</el-form>
			</el-card>

			<el-card shadow="never" class="content-card">
				<template #header>
					<div class="card-header">
						<div class="page-title">平台基础数据</div>
						<div class="header-actions">
								<el-button  @click="handleToggleExpand">
									{{ isAllExpanded ? '全部折叠' : '全部展开' }}
								</el-button>
							<el-button type="primary"  class="root-create-btn" v-show="auth('ProductBasic:Create')" @click="openCreateDialog(null)">新增根节点</el-button>
							<el-button type="primary"  v-show="auth('ProductBasic:Create')" :disabled="!currentNode" @click="openCreateDialog(currentNode?.id ?? null)">
								新增子节点
							</el-button>
							<el-button type="primary" v-show="auth('ProductBasic:Update')" :disabled="!currentNode" @click="openEditDialog">修改节点</el-button>
							<el-button type="danger"  v-show="auth('ProductBasic:Delete')" :disabled="!currentNode" @click="handleDeleteNode">删除节点</el-button>
						</div>
					</div>
				</template>

				<div class="path-breadcrumb">
					<span class="path-label">当前路径：</span>
					<el-breadcrumb v-if="currentBreadcrumb.length" separator="/">
						<el-breadcrumb-item v-for="item in currentBreadcrumb" :key="item.id">
							{{ item.node_name }}
						</el-breadcrumb-item>
					</el-breadcrumb>
					<span v-else class="path-empty">请先选择左侧节点</span>
				</div>

				<el-tree
					ref="treeRef"
					v-loading="loading"
					:data="treeData"
					:props="treeProps"
					node-key="id"
					highlight-current
					default-expand-all
					expand-on-click-node="false"
					@node-click="handleNodeClick"
				>
					<template #default="{ data }">
						<div class="tree-node">
							<span class="node-main">
								{{ data.node_name }}
								<!-- <el-tag size="small" type="info">{{ data.node_code }}</el-tag> -->
							</span>
							<div class="node-right">
								<!-- <el-tag v-if="data.description" size="small" type="warning">有描述</el-tag> -->
								<el-tag size="small" :type="data.status === 0 ? 'success' : 'danger'">
									{{ data.status === 0 ? '启用' : '禁用' }}
								</el-tag>
							</div>
						</div>
					</template>
				</el-tree>
			</el-card>
		</div>

		<el-dialog v-model="dialogVisible" :title="isEdit ? '修改节点' : '新增节点'" width="560px" destroy-on-close>
			<el-form ref="formRef" :model="formData" :rules="formRules" label-width="88px">
				<el-form-item label="父节点">
					<el-tree-select
						v-model="formData.parent_id"
						:data="parentTreeOptions"
						:props="{ label: 'node_name', value: 'id', children: 'children' }"
						value-key="id"
						clearable
						check-strictly
						placeholder="不选即根节点"
						style="width: 100%"
					/>
				</el-form-item>
				<el-form-item label="节点编码" prop="node_code">
					<el-input v-model="formData.node_code" maxlength="64" show-word-limit placeholder="请输入节点编码" />
				</el-form-item>
				<el-form-item label="节点名称" prop="node_name">
					<el-input v-model="formData.node_name" maxlength="128" show-word-limit placeholder="请输入节点名称" />
				</el-form-item>
				<el-form-item label="描述">
					<el-input v-model="formData.description" type="textarea" :rows="3" maxlength="255" show-word-limit placeholder="请输入描述" />
				</el-form-item>
				<el-form-item label="排序" prop="sort_order">
					<el-input-number v-model="formData.sort_order" :min="0" :max="99999" style="width: 100%" />
				</el-form-item>
				<el-form-item label="状态" prop="status">
					<el-radio-group v-model="formData.status">
						<el-radio :value="0">启用</el-radio>
						<el-radio :value="1">禁用</el-radio>
					</el-radio-group>
				</el-form-item>
			</el-form>
			<template #footer>
				<el-button @click="dialogVisible = false">取消</el-button>
				<el-button type="primary" :loading="submitLoading" @click="handleSubmit">
					{{ isEdit ? '保存修改' : '确认新增' }}
				</el-button>
			</template>
		</el-dialog>
	</fs-page>
</template>

<script setup lang="ts" name="productBasic">
import { computed, nextTick, onMounted, reactive, ref } from 'vue';
import { ElMessageBox, type FormInstance, type FormRules } from 'element-plus';
import { addNode, deleteNode, getTree, updateNode, type ProductBasicNode } from './api';
import { errorNotification, successNotification, warningNotification } from '/@/utils/message';
import { auth } from '/@/utils/authFunction';

type QueryStatus = '' | 0 | 1;

interface QueryForm {
	keyword: string;
	status: QueryStatus;
}

interface NodeForm {
	id?: number;
	node_code: string;
	node_name: string;
	description: string;
	parent_id: number | null;
	sort_order: number;
	status: 0 | 1;
}

const loading = ref(false);
const submitLoading = ref(false);
const treeRef = ref();
const treeData = ref<ProductBasicNode[]>([]);
const currentNode = ref<ProductBasicNode | null>(null);
const dialogVisible = ref(false);
const isEdit = ref(false);
const formRef = ref<FormInstance>();

const queryForm = reactive<QueryForm>({
	keyword: '',
	status: '',
});

const formData = reactive<NodeForm>({
	node_code: '',
	node_name: '',
	description: '',
	parent_id: null,
	sort_order: 0,
	status: 0,
});

const treeProps = {
	label: 'node_name',
	children: 'children',
};

const formRules: FormRules<NodeForm> = {
	node_code: [{ required: true, message: '请输入节点编码', trigger: 'blur' }],
	node_name: [{ required: true, message: '请输入节点名称', trigger: 'blur' }],
	sort_order: [{ required: true, message: '请输入排序', trigger: 'change' }],
	status: [{ required: true, message: '请选择状态', trigger: 'change' }],
};

const parentTreeOptions = computed(() => {
	if (!isEdit.value || !formData.id) {
		return treeData.value;
	}
	return removeNodeById(treeData.value, formData.id);
});

const currentBreadcrumb = computed(() => {
	if (!currentNode.value?.path) {
		return [];
	}
	const ids = currentNode.value.path
		.split('/')
		.filter(Boolean)
		.map((item) => Number(item))
		.filter((id) => Number.isFinite(id));
	return ids.map((id) => findNodeById(treeData.value, id)).filter(Boolean) as ProductBasicNode[];
});

const isAllExpanded = ref(true);

function setTreeExpanded(expanded: boolean) {
	const treeStore = (treeRef.value as any)?.store;
	const nodesMap = treeStore?.nodesMap;
	if (!nodesMap) return;

	const getStoreNode = (id: number) => {
		if (typeof (nodesMap as any).get === 'function') return (nodesMap as any).get(id);
		return nodesMap[id];
	};

	const walk = (list: ProductBasicNode[]) => {
		for (const n of list) {
			const storeNode = getStoreNode(n.id);
			if (storeNode) {
				storeNode.expanded = expanded;
			}
			if (n.children?.length) walk(n.children);
		}
	};

	walk(treeData.value);
}

async function handleToggleExpand() {
	isAllExpanded.value = !isAllExpanded.value;
	await nextTick();
	setTreeExpanded(isAllExpanded.value);
}

function removeNodeById(list: ProductBasicNode[], id: number): ProductBasicNode[] {
	return list
		.filter((item) => item.id !== id)
		.map((item) => ({
			...item,
			children: item.children ? removeNodeById(item.children, id) : [],
		}));
}

function findNodeById(list: ProductBasicNode[], id: number): ProductBasicNode | null {
	for (const node of list) {
		if (node.id === id) {
			return node;
		}
		if (node.children?.length) {
			const child = findNodeById(node.children, id);
			if (child) return child;
		}
	}
	return null;
}

async function fetchTree() {
	loading.value = true;
	try {
		const res = await getTree({
			keyword: queryForm.keyword || undefined,
			status: queryForm.status,
		});
		if (res?.code === 2000 && Array.isArray(res.data)) {
			treeData.value = res.data;
			if (currentNode.value?.id) {
				currentNode.value = findNodeById(treeData.value, currentNode.value.id);
			}
			if (!currentNode.value) {
				currentNode.value = null;
			}
			// 保持“全部展开/折叠”切换状态
			await nextTick();
			setTreeExpanded(isAllExpanded.value);
		} else {
			treeData.value = [];
			currentNode.value = null;
			warningNotification(res?.msg || '查询节点失败');
		}
	} catch (error) {
		treeData.value = [];
		currentNode.value = null;
		errorNotification('查询节点失败');
	} finally {
		loading.value = false;
	}
}

function handleNodeClick(data: ProductBasicNode) {
	currentNode.value = data;
}

function handleQuery() {
	fetchTree();
}

function handleResetQuery() {
	queryForm.keyword = '';
	queryForm.status = '';
	fetchTree();
}

function resetFormData() {
	formData.id = undefined;
	formData.node_code = '';
	formData.node_name = '';
	formData.description = '';
	formData.parent_id = null;
	formData.sort_order = 0;
	formData.status = 0;
}

function openCreateDialog(parentId: number | null) {
	isEdit.value = false;
	resetFormData();
	formData.parent_id = parentId;
	dialogVisible.value = true;
}

function openEditDialog() {
	if (!currentNode.value) {
		warningNotification('请先选择需要修改的节点');
		return;
	}
	isEdit.value = true;
	formData.id = currentNode.value.id;
	formData.node_code = currentNode.value.node_code;
	formData.node_name = currentNode.value.node_name;
	formData.description = currentNode.value.description || '';
	formData.parent_id = currentNode.value.parent_id;
	formData.sort_order = currentNode.value.sort_order;
	formData.status = currentNode.value.status;
	dialogVisible.value = true;
}

async function handleSubmit() {
	if (!formRef.value) return;
	await formRef.value.validate();
	submitLoading.value = true;
	try {
		const payload = {
			node_code: formData.node_code,
			node_name: formData.node_name,
			description: formData.description,
			parent_id: formData.parent_id,
			sort_order: formData.sort_order,
			status: formData.status,
		};
		const res = isEdit.value && formData.id ? await updateNode(formData.id, payload) : await addNode(payload);
		if (res?.code === 2000) {
			successNotification(isEdit.value ? '修改节点成功' : '新增节点成功');
			dialogVisible.value = false;
			await fetchTree();
		} else {
			warningNotification(res?.msg || (isEdit.value ? '修改节点失败' : '新增节点失败'));
		}
	} catch (error: any) {
		const msg = error?.response?.data?.msg || error?.response?.data?.detail || (isEdit.value ? '修改节点失败' : '新增节点失败');
		errorNotification(msg);
	} finally {
		submitLoading.value = false;
	}
}

async function handleDeleteNode() {
	if (!currentNode.value) {
		warningNotification('请先选择需要删除的节点');
		return;
	}
	try {
		await ElMessageBox.confirm(`确认删除节点【${currentNode.value.node_name}】吗？`, '删除确认', {
			type: 'warning',
			confirmButtonText: '确认',
			cancelButtonText: '取消',
		});
		const res = await deleteNode(currentNode.value.id);
		if (res?.code === 2000) {
			successNotification('删除节点成功');
			currentNode.value = null;
			await fetchTree();
		} else {
			warningNotification(res?.msg || '删除节点失败');
		}
	} catch (error: any) {
		if (error !== 'cancel') {
			const msg = error?.response?.data?.msg || '删除节点失败';
			errorNotification(msg);
		}
	}
}

onMounted(() => {
	fetchTree();
});
</script>

<style scoped lang="scss">
.product-basic-page {
	height: 100%;
	display: flex;
	flex-direction: column;
}

.query-card {
	margin-bottom: 12px;
}

.content-row {
	flex: 1;
	min-height: 0;
}

.full-height {
	height: 100%;
}

.content-card {
	flex: 1;
	min-height: 0;
}

.path-breadcrumb {
	display: flex;
	align-items: center;
	gap: 8px;
	padding: 0 4px 12px;
}

.path-label {
	color: var(--el-text-color-secondary);
}

.path-empty {
	color: var(--el-text-color-placeholder);
}

.card-header {
	display: flex;
	align-items: center;
	justify-content: space-between;
	width: 100%;
}

.header-actions {
	display: flex;
	gap: 10px;
}

.tree-node {
	width: 100%;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	padding-right: 8px;
	box-sizing: border-box;
}

.node-main {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	min-width: 0;
}

.node-right {
	display: inline-flex;
	align-items: center;
	gap: 8px;
}
.page-title {
  font-size: 22px;
  font-weight: 700;
}

/* Element Plus tree 默认行高较小，透传放大以适配“明显变大”需求 */
:deep(.el-tree-node__content) {
	height: 48px !important;
}

:deep(.el-tree-node__label) {
	font-size: 16px;
}

.tree-node {
	font-size: 16px;
}

.root-create-btn {
  --el-button-bg-color: #1677ff;
  --el-button-border-color: #1677ff;
  --el-button-hover-bg-color: #4096ff;
  --el-button-hover-border-color: #4096ff;
  --el-button-active-bg-color: #0958d9;
  --el-button-active-border-color: #0958d9;
  color: #fff;
  font-weight: 400;
}
</style>
