<template>
	<fs-page>
		<div class="toolbar">
			<el-button type="primary" v-auth="'bulletinCategory:Create'" @click="openEdit()">新增分类</el-button>
			<el-button :disabled="!selectedIds.length" v-auth="'bulletinCategory:Delete'" @click="batchDel">批量删除</el-button>
			<el-button @click="fetchList">刷新</el-button>
		</div>
		<el-form :inline="true" class="query-form">
			<el-form-item label="关键词">
				<el-input
					v-model="keyword"
					clearable
					placeholder="分类名称或编码"
					style="width: 260px"
					@keyup.enter="onSearch"
				/>
			</el-form-item>
			<el-form-item>
				<el-button type="primary" @click="onSearch">查询</el-button>
				<el-button @click="onResetSearch">重置</el-button>
			</el-form-item>
		</el-form>

		<el-table v-loading="loading" :data="rows" border stripe @selection-change="onSel">
			<el-table-column type="selection" width="48" />
			<el-table-column prop="name" label="名称" min-width="140" />
			<el-table-column prop="code" label="编码" width="140" />
			<el-table-column prop="sort" label="排序" width="90" />
			<el-table-column prop="create_datetime" label="创建时间" width="170" />
			<el-table-column label="操作" width="160" fixed="right">
				<template #default="{ row }">
					<el-button type="primary" link v-auth="'bulletinCategory:Update'" @click="openEdit(row)">编辑</el-button>
					<el-button type="danger" link v-auth="'bulletinCategory:Delete'" @click="remove(row)">删除</el-button>
				</template>
			</el-table-column>
		</el-table>

		<div class="pager">
			<el-pagination
				v-model:current-page="page"
				v-model:page-size="limit"
				:total="total"
				:page-sizes="[10, 20, 50]"
				layout="total, sizes, prev, pager, next"
				@current-change="fetchList"
				@size-change="fetchList"
			/>
		</div>

		<el-dialog v-model="dialogVisible" :title="editId ? '编辑分类' : '新增分类'" width="480px" destroy-on-close @closed="resetForm">
			<el-form ref="formRef" :model="form" :rules="rules" label-width="88px">
				<el-form-item label="名称" prop="name">
					<el-input v-model="form.name" maxlength="64" show-word-limit />
				</el-form-item>
				<el-form-item label="编码" prop="code">
					<el-input v-model="form.code" maxlength="32" show-word-limit :disabled="!!editId" />
				</el-form-item>
				<el-form-item label="排序" prop="sort">
					<el-input-number v-model="form.sort" :min="0" :max="99999" />
				</el-form-item>
			</el-form>
			<template #footer>
				<el-button @click="dialogVisible = false">取消</el-button>
				<el-button type="primary" :loading="saving" @click="submit">保存</el-button>
			</template>
		</el-dialog>
	</fs-page>
</template>

<script lang="ts" setup name="bulletinCategory">
import { onActivated, onMounted, reactive, ref } from 'vue';
import { ElMessage, ElMessageBox, type FormInstance, type FormRules } from 'element-plus';
import * as api from '/@/views/inform_bulletin/api';

const loading = ref(false);
const rows = ref<any[]>([]);
const page = ref(1);
const limit = ref(10);
const total = ref(0);
const selectedIds = ref<number[]>([]);
const keyword = ref('');

const dialogVisible = ref(false);
const editId = ref<number | null>(null);
const saving = ref(false);
const formRef = ref<FormInstance>();
const form = reactive({ name: '', code: '', sort: 0 });
const rules: FormRules = {
	name: [{ required: true, message: '请输入名称', trigger: 'blur' }],
	code: [{ required: true, message: '请输入编码', trigger: 'blur' }],
};

async function fetchList() {
	loading.value = true;
	try {
		const res: any = await api.bulletinCategoryGetList({
			page: page.value,
			limit: limit.value,
			keyword: keyword.value.trim() || undefined,
		});
		rows.value = res.data || [];
		total.value = res.total ?? 0;
	} finally {
		loading.value = false;
	}
}

function onSearch() {
	page.value = 1;
	fetchList();
}

function onResetSearch() {
	keyword.value = '';
	page.value = 1;
	fetchList();
}

function onSel(sel: any[]) {
	selectedIds.value = sel.map((r) => r.id);
}

function resetForm() {
	editId.value = null;
	form.name = '';
	form.code = '';
	form.sort = 0;
	formRef.value?.clearValidate();
}

function openEdit(row?: any) {
	resetForm();
	if (row) {
		editId.value = row.id;
		form.name = row.name;
		form.code = row.code;
		form.sort = row.sort ?? 0;
	}
	dialogVisible.value = true;
}

async function submit() {
	await formRef.value?.validate();
	saving.value = true;
	try {
		if (editId.value) {
			await api.bulletinCategoryUpdate({ ...form, id: editId.value });
			ElMessage.success('保存成功');
		} else {
			await api.bulletinCategoryCreate({ ...form });
			ElMessage.success('新增成功');
		}
		dialogVisible.value = false;
		await fetchList();
	} finally {
		saving.value = false;
	}
}

async function remove(row: any) {
	await ElMessageBox.confirm('确定删除该分类？', '确认', { type: 'warning' });
	await api.bulletinCategoryDelete(row.id);
	ElMessage.success('已删除');
	await fetchList();
}

async function batchDel() {
	await ElMessageBox.confirm(`确定删除选中的 ${selectedIds.value.length} 条？`, '确认', { type: 'warning' });
	await api.bulletinCategoryBatchDelete(selectedIds.value);
	ElMessage.success('已删除');
	selectedIds.value = [];
	await fetchList();
}

onMounted(() => {
	fetchList();
});

onActivated(() => {
	fetchList();
});
</script>

<style scoped lang="scss">
.toolbar {
	margin-bottom: 12px;
	display: flex;
	gap: 8px;
}
.query-form {
	margin-bottom: 12px;
}
.pager {
	margin-top: 16px;
	display: flex;
	justify-content: flex-end;
}
</style>
