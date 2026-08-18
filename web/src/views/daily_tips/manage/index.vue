<template>
	<fs-page>
		<div class="toolbar">
			<el-button type="primary" @click="openCreate">新增贴士</el-button>
			<el-button type="success" @click="goDutySchedule">领导排班</el-button>
			<el-button @click="categoryDialogVisible = true">分类管理</el-button>
			<el-button type="success" :disabled="!canBatchPublish" @click="batchPublish">批量发布</el-button>
			<el-button type="danger" :disabled="!selectedIds.length" @click="batchDel">批量删除</el-button>
			<el-button @click="fetchList">刷新</el-button>
		</div>
		<el-form :inline="true" class="query-form">
			<el-form-item label="状态">
				<el-select v-model="status" clearable placeholder="全部" style="width: 120px" @change="fetchList">
					<el-option label="草稿" value="draft" />
					<el-option label="已发布" value="published" />
					<el-option label="已下架" value="offline" />
				</el-select>
			</el-form-item>
			<el-form-item label="分类">
				<el-select v-model="categoryFilter" clearable placeholder="全部" style="width: 150px" @change="fetchList">
					<el-option v-for="c in categories" :key="c.id" :label="c.name" :value="c.code" />
				</el-select>
			</el-form-item>
			<el-form-item label="标题">
				<el-input v-model="keyword" clearable placeholder="关键词" @keyup.enter="fetchList" />
			</el-form-item>
			<el-form-item>
				<el-button type="primary" @click="fetchList">查询</el-button>
			</el-form-item>
		</el-form>

		<el-table
			v-loading="loading"
			:data="rows"
			border
			stripe
			@selection-change="onSel"
			@row-click="(row) => openEdit(row.id)"
		>
			<el-table-column type="selection" width="48" />
			<el-table-column prop="title" label="标题" min-width="160" show-overflow-tooltip />
			<el-table-column prop="category_name" label="分类" width="110" />
			<el-table-column prop="importance" label="重要" width="72" align="center">
				<template #default="{ row }">{{ row.importance === 'important' ? '是' : '—' }}</template>
			</el-table-column>
			<el-table-column prop="status" label="状态" width="90">
				<template #default="{ row }">
					<el-tag :type="statusTagType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
				</template>
			</el-table-column>
			<el-table-column prop="weight" label="权重" width="72" align="center" />
			<el-table-column label="置顶" width="72" align="center">
				<template #default="{ row }">{{ row.is_pinned ? '是' : '否' }}</template>
			</el-table-column>
			<el-table-column prop="publish_start" label="生效开始" width="120" />
			<el-table-column prop="publish_end" label="生效结束" width="120" />
			<el-table-column label="操作" width="280" fixed="right">
				<template #default="{ row }">
					<el-button link type="primary" @click.stop="openEdit(row.id)">编辑</el-button>
					<el-button
						v-if="row.status === 'draft' || row.status === 'offline'"
						link
						type="success"
						@click.stop="onPublish(row.id)"
					>
						发布
					</el-button>
					<el-button v-if="row.status === 'published'" link type="warning" @click.stop="onOffline(row.id)">
						下线
					</el-button>
					<el-button v-if="row.status === 'published'" link type="primary" @click.stop="onRePush(row)">
						补推
					</el-button>
					<el-button link type="danger" @click.stop="onDelete(row.id)">删除</el-button>
				</template>
			</el-table-column>
		</el-table>
		<div class="pager">
			<el-pagination
				v-model:current-page="page"
				v-model:page-size="limit"
				:total="total"
				layout="total, sizes, prev, pager, next"
				@current-change="fetchList"
				@size-change="fetchList"
			/>
		</div>

		<el-dialog
			v-model="dialogVisible"
			class="daily-tip-form-dialog"
			:title="dialogTitle"
			width="1040px"
			top="5vh"
			destroy-on-close
			:close-on-click-modal="false"
			@closed="resetForm"
		>
			<el-form ref="formRef" :model="form" :rules="rules" label-width="110px" class="daily-tip-form">
				<el-form-item label="标题" prop="title">
					<el-input v-model="form.title" maxlength="120" show-word-limit />
				</el-form-item>
				<el-form-item label="分类" prop="category">
					<el-select v-model="form.category" style="width: 100%" placeholder="选择分类">
						<el-option v-for="c in activeCategories" :key="c.id" :label="c.name" :value="c.id" />
					</el-select>
				</el-form-item>
				<el-form-item label="接收范围" prop="scope_type">
					<el-select v-model="form.scope_type" style="width: 100%" @change="onScopeChange">
						<el-option :value="0" label="指定用户" />
						<el-option :value="2" label="按部门" />
						<el-option :value="3" label="全员" />
						<el-option :value="4" label="指定用户+部门" />
					</el-select>
				</el-form-item>
				<el-form-item
					v-if="form.scope_type === 0 || form.scope_type === 4"
					label="目标用户"
					prop="target_user"
				>
					<OrgUserPicker v-model="form.target_user" />
				</el-form-item>
				<el-form-item
					v-if="form.scope_type === 2 || form.scope_type === 4"
					label="目标部门"
					prop="target_dept"
				>
					<el-tree-select
						v-model="form.target_dept"
						:data="deptTreeData"
						multiple
						show-checkbox
						node-key="id"
						:props="{ label: 'name', children: 'children' }"
						filterable
						:filter-node-method="filterDeptTree"
						default-expand-all
						placeholder="选择部门（自动包含其下所有子部门人员）"
						style="width: 100%"
					/>
				</el-form-item>
				<el-form-item label="摘要" prop="summary">
					<el-input v-model="form.summary" type="textarea" :rows="2" maxlength="255" show-word-limit />
				</el-form-item>
				<el-form-item label="重要程度">
					<el-radio-group v-model="form.importance">
						<el-radio value="normal">一般</el-radio>
						<el-radio value="important">重要</el-radio>
					</el-radio-group>
				</el-form-item>
				<el-form-item label="权重">
					<el-input-number v-model="form.weight" :min="0" />
				</el-form-item>
				<el-form-item label="置顶">
					<el-switch v-model="form.is_pinned" />
				</el-form-item>
				<el-form-item label="首页展示">
					<el-switch v-model="form.show_on_home" />
				</el-form-item>
				<el-form-item label="生效开始">
					<el-date-picker
						v-model="form.publish_start"
						type="date"
						value-format="YYYY-MM-DD"
						placeholder="选择日期"
						style="width: 100%"
						clearable
					/>
				</el-form-item>
				<el-form-item label="生效结束">
					<el-date-picker
						v-model="form.publish_end"
						type="date"
						value-format="YYYY-MM-DD"
						placeholder="选择日期"
						style="width: 100%"
						clearable
					/>
				</el-form-item>
				<el-form-item label="正文" prop="content" class="daily-tip-content-form-item">
					<DailyTipWangEditor5
						:get-html="form.content"
						:tip-id="editingId"
						height="360px"
						placeholder="请输入正文，可与摘要至少填一项"
						@update:getHtml="onEditorHtml"
						@createdTipId="onCreatedTipId"
					/>
				</el-form-item>
				<el-form-item label="附件">
					<el-upload :show-file-list="false" :http-request="onUploadAtt">
						<el-button type="primary" plain :loading="uploading">上传附件</el-button>
					</el-upload>
					<ul v-if="form.attachments.length" class="att-edit-list">
						<li v-for="(att, i) in form.attachments" :key="att.id || i">
							<span>{{ att.file_name }}</span>
							<el-button text type="danger" size="small" @click="removeAtt(i)">移除</el-button>
						</li>
					</ul>
				</el-form-item>
			</el-form>
			<template #footer>
				<el-button @click="dialogVisible = false">取消</el-button>
				<el-button type="primary" :loading="saving" @click="submitForm">保存</el-button>
			</template>
		</el-dialog>

		<el-dialog
			v-model="categoryDialogVisible"
			title="贴士分类管理"
			width="1040px"
			top="6vh"
			destroy-on-close
			:close-on-click-modal="false"
			@open="loadCategories"
		>
			<div class="cat-toolbar">
				<el-button type="primary" size="small" @click="openCategoryForm()">新增分类</el-button>
			</div>
			<el-table :data="categories" border size="small" max-height="calc(75vh - 200px)">
				<el-table-column prop="name" label="名称" min-width="160" />
				<el-table-column prop="code" label="编码" width="180" />
				<el-table-column label="颜色" width="80" align="center">
					<template #default="{ row }">
						<span
							v-if="row.color"
							class="cat-color-swatch"
							:style="{ background: row.color }"
							:title="row.color"
						/>
						<span v-else>—</span>
					</template>
				</el-table-column>
				<el-table-column prop="sort" label="排序" width="64" align="center" />
				<el-table-column label="启用" width="64" align="center">
					<template #default="{ row }">{{ row.is_active ? '是' : '否' }}</template>
				</el-table-column>
				<el-table-column label="操作" width="120" fixed="right">
					<template #default="{ row }">
						<el-button link type="primary" size="small" @click="openCategoryForm(row)">编辑</el-button>
						<el-button link type="danger" size="small" @click="onCategoryDelete(row)">删除</el-button>
					</template>
				</el-table-column>
			</el-table>
			<template #footer>
				<el-button @click="categoryDialogVisible = false">关闭</el-button>
			</template>
		</el-dialog>

		<el-dialog
			v-model="categoryFormVisible"
			:title="categoryForm.id ? '编辑分类' : '新增分类'"
			width="640px"
			top="12vh"
			append-to-body
			destroy-on-close
		>
			<el-form :model="categoryForm" label-width="80px">
				<el-form-item label="名称" required>
					<el-input v-model="categoryForm.name" />
				</el-form-item>
				<el-form-item label="编码" required>
					<el-input v-model="categoryForm.code" :disabled="!!categoryForm.id" />
				</el-form-item>
				<el-form-item label="颜色">
					<div class="cat-color-field">
						<el-color-picker
							v-model="categoryForm.color"
							color-format="hex"
							:predefine="categoryColorPresets"
						/>
						<el-input
							v-model="categoryForm.color"
							class="cat-color-input"
							placeholder="#409EFF"
							clearable
							maxlength="16"
						/>
					</div>
				</el-form-item>
				<el-form-item label="排序">
					<el-input-number v-model="categoryForm.sort" :min="0" />
				</el-form-item>
				<el-form-item label="启用">
					<el-switch v-model="categoryForm.is_active" />
				</el-form-item>
			</el-form>
			<template #footer>
				<el-button @click="categoryFormVisible = false">取消</el-button>
				<el-button type="primary" @click="saveCategory">保存</el-button>
			</template>
		</el-dialog>

		<el-dialog
			v-model="rePushVisible"
			title="补推日常贴士"
			width="680px"
			destroy-on-close
			@closed="resetRePushForm"
		>
			<el-form :model="rePushForm" label-width="110px">
				<el-form-item label="接收范围">
					<el-select v-model="rePushForm.scope_type" style="width: 100%" @change="onRePushScopeChange">
						<el-option :value="0" label="指定用户" />
						<el-option :value="2" label="按部门" />
						<el-option :value="3" label="全员" />
						<el-option :value="4" label="指定用户+部门" />
					</el-select>
				</el-form-item>
				<el-form-item
					v-if="rePushForm.scope_type === 0 || rePushForm.scope_type === 4"
					label="目标用户"
				>
					<OrgUserPicker v-model="rePushForm.target_user" />
				</el-form-item>
				<el-form-item
					v-if="rePushForm.scope_type === 2 || rePushForm.scope_type === 4"
					label="目标部门"
				>
					<el-tree-select
						v-model="rePushForm.target_dept"
						:data="deptTreeData"
						multiple
						show-checkbox
						node-key="id"
						:props="{ label: 'name', children: 'children' }"
						filterable
						:filter-node-method="filterDeptTree"
						default-expand-all
						placeholder="选择部门（自动包含其下所有子部门人员）"
						style="width: 100%"
					/>
				</el-form-item>
			</el-form>
			<template #footer>
				<el-button @click="rePushVisible = false">取消</el-button>
				<el-button type="primary" :loading="rePushLoading" @click="submitRePush">确定补推</el-button>
			</template>
		</el-dialog>
	</fs-page>
</template>

<script lang="ts" setup name="dailyTipsManage">
import { computed, nextTick, onMounted, reactive, ref } from 'vue';
import { useRouter } from 'vue-router';
import {
	ElMessage,
	ElMessageBox,
	type FormInstance,
	type FormRules,
	type UploadRequestOptions,
} from 'element-plus';
import * as api from '/@/views/daily_tips/api';
import { DUTY_SCHEDULE_PATH } from '/@/views/daily_tips/routes';
import DailyTipWangEditor5 from '/@/views/daily_tips/components/DailyTipWangEditor5.vue';
import OrgUserPicker from '/@/components/OrgUserPicker/index.vue';
import { GetDept } from '/@/views/system/user/api';

const router = useRouter();
function goDutySchedule() {
	router.push(DUTY_SCHEDULE_PATH);
}

function formatPublishDate(val: string | null | undefined): string {
	if (!val) return '';
	return String(val).slice(0, 10);
}

function isRichContentEmpty(html: string | null | undefined): boolean {
	const h = (html || '').trim();
	if (!h) return true;
	if (/<img[\s\S]*?>/i.test(h)) return false;
	const text = h
		.replace(/<[^>]+>/g, '')
		.replace(/&nbsp;/gi, ' ')
		.replace(/\u200b/g, '')
		.trim();
	return !text.length;
}

const loading = ref(false);
const saving = ref(false);
const uploading = ref(false);
const rows = ref<any[]>([]);
const categories = ref<any[]>([]);
const page = ref(1);
const limit = ref(10);
const total = ref(0);
const status = ref('');
const categoryFilter = ref('');
const keyword = ref('');
const selectedIds = ref<number[]>([]);
const dialogVisible = ref(false);
const categoryDialogVisible = ref(false);
const categoryFormVisible = ref(false);
const editingId = ref<number | null>(null);
const deptFlat = ref<{ label: string; value: number }[]>([]);
const deptTreeData = ref<any[]>([]);

const rePushVisible = ref(false);
const rePushLoading = ref(false);
const rePushId = ref<number | null>(null);
const rePushForm = reactive({
	scope_type: 3,
	target_user: [] as number[],
	target_dept: [] as number[],
});
const formRef = ref<FormInstance>();
const categoryColorPresets = [
	'#409EFF',
	'#67C23A',
	'#E6A23C',
	'#F56C6C',
	'#909399',
	'#9B59B6',
	'#1ABC9C',
	'#FF6B6B',
];

const categoryForm = reactive({
	id: null as number | null,
	name: '',
	code: '',
	color: '#409EFF',
	sort: 0,
	is_active: true,
});

const form = reactive({
	title: '',
	category: null as number | null,
	summary: '',
	content: '',
	importance: 'normal',
	weight: 0,
	is_pinned: false,
	show_on_home: true,
	publish_start: '',
	publish_end: '',
	scope_type: 3,
	target_user: [] as number[],
	target_dept: [] as number[],
	attachments: [] as any[],
});

const rules: FormRules = {
	title: [{ required: true, message: '请输入标题', trigger: 'blur' }],
	category: [{ required: true, message: '请选择分类', trigger: 'change' }],
	summary: [
		{
			validator: (_rule, _val, callback) => {
				if ((form.summary || '').trim() || !isRichContentEmpty(form.content)) {
					callback();
					return;
				}
				callback(new Error('摘要与正文至少填写一项'));
			},
			trigger: 'blur',
		},
	],
	content: [
		{
			validator: (_rule, _val, callback) => {
				if ((form.summary || '').trim() || !isRichContentEmpty(form.content)) {
					callback();
					return;
				}
				callback(new Error('摘要与正文至少填写一项'));
			},
			trigger: 'change',
		},
	],
};

function onEditorHtml(val: string) {
	form.content = val;
	nextTick(() => {
		formRef.value?.validateField('content').catch(() => {});
		formRef.value?.validateField('summary').catch(() => {});
	});
}

function onCreatedTipId(id: number) {
	if (!editingId.value && id > 0) {
		editingId.value = id;
	}
}

const activeCategories = computed(() => categories.value.filter((c) => c.is_active));
const dialogTitle = computed(() => (editingId.value ? '编辑贴士' : '新增贴士'));
const canBatchPublish = computed(() =>
	selectedIds.value.some((id) => {
		const row = rows.value.find((r) => r.id === id);
		return row && (row.status === 'draft' || row.status === 'offline');
	})
);

function statusLabel(s: string) {
	const m: Record<string, string> = { draft: '草稿', published: '已发布', offline: '已下架' };
	return m[s] || s;
}
function statusTagType(s: string) {
	if (s === 'published') return 'success';
	if (s === 'offline') return 'info';
	return 'warning';
}

function onSel(sel: any[]) {
	selectedIds.value = sel.map((r) => r.id);
}

async function loadCategories() {
	const res: any = await api.dailyTipsCategories({ active_only: 0 });
	categories.value = res?.data ?? [];
}

function flattenDeptTree(list: any[], path: string[] = []) {
	const result: { label: string; value: number }[] = [];
	for (const item of list || []) {
		const chain = [...path, item.name];
		result.push({ label: chain.join(' / '), value: item.id });
		if (item.children?.length) {
			result.push(...flattenDeptTree(item.children, chain));
		}
	}
	return result;
}

function filterDeptTree(value: string, data: any) {
	if (!value) return true;
	return String(data.name || '').includes(value);
}

async function loadMetaOptions() {
	const depts = await GetDept({});
	deptFlat.value = flattenDeptTree(depts.data || []);
	deptTreeData.value = depts.data || [];
}

async function fetchList() {
	loading.value = true;
	try {
		const res: any = await api.dailyTipsGetList({
			page: page.value,
			limit: limit.value,
			status: status.value || undefined,
			category: categoryFilter.value || undefined,
			keyword: keyword.value || undefined,
		});
		const data = res?.data;
		rows.value = data?.data ?? data ?? [];
		total.value = data?.total ?? rows.value.length;
	} finally {
		loading.value = false;
	}
}

function resetForm() {
	editingId.value = null;
	const firstCat = activeCategories.value[0]?.id ?? null;
	Object.assign(form, {
		title: '',
		category: firstCat,
		summary: '',
		content: '',
		importance: 'normal',
		weight: 0,
		is_pinned: false,
		show_on_home: true,
		publish_start: '',
		publish_end: '',
		scope_type: 3,
		target_user: [],
		target_dept: [],
		attachments: [],
	});
}

async function openCreate() {
	resetForm();
	await loadMetaOptions();
	dialogVisible.value = true;
}

async function openEdit(id: number) {
	resetForm();
	editingId.value = id;
	await loadMetaOptions();
	const res: any = await api.dailyTipsGetDetail(id);
	const d = res?.data ?? res;
	Object.assign(form, {
		title: d.title,
		category: d.category,
		summary: d.summary,
		content: d.content,
		importance: d.importance || 'normal',
		weight: d.weight,
		is_pinned: d.is_pinned,
		show_on_home: d.show_on_home,
		publish_start: formatPublishDate(d.publish_start),
		publish_end: formatPublishDate(d.publish_end),
		scope_type: d.scope_type ?? 3,
		target_user: d.target_user || [],
		target_dept: d.target_dept || [],
		attachments: (d.attachments || []).map((a: any) => ({
			id: a.id,
			file_name: a.file_name,
			file_url: a.file_url,
			file_size: a.file_size,
			mime_type: a.mime_type,
			sort: a.sort,
		})),
	});
	dialogVisible.value = true;
}

function buildPayload() {
	const scope = form.scope_type;
	return {
		...form,
		id: editingId.value,
		target_user: scope === 0 || scope === 4 ? form.target_user : [],
		target_dept: scope === 2 || scope === 4 ? form.target_dept : [],
		attachments: form.attachments.map((a, i) => ({
			id: a.id,
			file_name: a.file_name,
			file_url: a.file_url,
			file_size: a.file_size,
			mime_type: a.mime_type,
			sort: i,
		})),
	};
}

async function submitForm() {
	await formRef.value?.validate();
	saving.value = true;
	try {
		const payload = buildPayload();
		if (editingId.value) {
			await api.dailyTipsUpdate(payload);
		} else {
			const res: any = await api.dailyTipsCreate(payload);
			editingId.value = res?.data?.id;
		}
		ElMessage.success('保存成功');
		dialogVisible.value = false;
		fetchList();
	} finally {
		saving.value = false;
	}
}

function onScopeChange() {
	const scope = form.scope_type;
	if (scope !== 0 && scope !== 4) form.target_user = [];
	if (scope !== 2 && scope !== 4) form.target_dept = [];
}

async function onPublish(id: number) {
	await ElMessageBox.confirm('确认发布该贴士？', '提示');
	await api.dailyTipsPublish(id);
	ElMessage.success('发布成功');
	fetchList();
}

async function batchPublish() {
	const eligibleIds = selectedIds.value.filter((id) => {
		const row = rows.value.find((r) => r.id === id);
		return row && (row.status === 'draft' || row.status === 'offline');
	});
	if (!eligibleIds.length) {
		ElMessage.warning('仅草稿或已下架状态的贴士可批量发布');
		return;
	}
	const skipped = selectedIds.value.length - eligibleIds.length;
	await ElMessageBox.confirm(
		`确定批量发布选中的 ${eligibleIds.length} 条贴士？${skipped ? `（已跳过 ${skipped} 条非草稿/非下架）` : ''}`,
		'确认批量发布',
		{ type: 'warning' }
	);
	const res: any = await api.dailyTipsBatchPublish(eligibleIds);
	const failed = res.data?.failed || [];
	if (failed.length) {
		ElMessage.warning(`成功发布 ${res.data?.published?.length || 0} 条，失败 ${failed.length} 条`);
	} else {
		ElMessage.success('批量发布成功');
	}
	selectedIds.value = [];
	fetchList();
}

async function onOffline(id: number) {
	await api.dailyTipsOffline(id);
	ElMessage.success('已下线');
	fetchList();
}

function onRePushScopeChange() {
	const scope = rePushForm.scope_type;
	if (scope !== 0 && scope !== 4) rePushForm.target_user = [];
	if (scope !== 2 && scope !== 4) rePushForm.target_dept = [];
}

function resetRePushForm() {
	rePushId.value = null;
	rePushForm.scope_type = 3;
	rePushForm.target_user = [];
	rePushForm.target_dept = [];
}

async function onRePush(row: any) {
	await loadMetaOptions();
	const res: any = await api.dailyTipsGetDetail(row.id);
	const d = res?.data ?? res;
	rePushId.value = d.id;
	rePushForm.scope_type = d.scope_type ?? 3;
	rePushForm.target_user = d.target_user || [];
	rePushForm.target_dept = d.target_dept || [];
	rePushVisible.value = true;
}

async function submitRePush() {
	if (!rePushId.value) return;
	const scope = rePushForm.scope_type;
	if (scope === 0 && !rePushForm.target_user.length) {
		ElMessage.warning('指定用户模式下至少选择一个目标用户');
		return;
	}
	if (scope === 2 && !rePushForm.target_dept.length) {
		ElMessage.warning('按部门模式下至少选择一个目标部门');
		return;
	}
	if (scope === 4 && !rePushForm.target_user.length && !rePushForm.target_dept.length) {
		ElMessage.warning('指定用户+部门模式下至少选择一个目标用户或部门');
		return;
	}
	rePushLoading.value = true;
	try {
		await api.dailyTipsRePush(rePushId.value, {
			scope_type: scope,
			target_user: scope === 0 || scope === 4 ? rePushForm.target_user : [],
			target_dept: scope === 2 || scope === 4 ? rePushForm.target_dept : [],
		});
		ElMessage.success('补推成功');
		rePushVisible.value = false;
		fetchList();
	} finally {
		rePushLoading.value = false;
	}
}

async function onDelete(id: number) {
	await ElMessageBox.confirm('确认删除？', '提示');
	await api.dailyTipsDelete(id);
	ElMessage.success('已删除');
	fetchList();
}

async function batchDel() {
	await ElMessageBox.confirm(`确认删除选中的 ${selectedIds.value.length} 条？`, '提示');
	await api.dailyTipsBatchDelete(selectedIds.value);
	ElMessage.success('已删除');
	fetchList();
}

function openCategoryForm(row?: any) {
	if (row) {
		Object.assign(categoryForm, {
			id: row.id,
			name: row.name,
			code: row.code,
			color: row.color || '#409EFF',
			sort: row.sort,
			is_active: row.is_active,
		});
	} else {
		Object.assign(categoryForm, {
			id: null,
			name: '',
			code: '',
			color: '#409EFF',
			sort: categories.value.length + 1,
			is_active: true,
		});
	}
	categoryFormVisible.value = true;
}

async function saveCategory() {
	if (!categoryForm.name || !categoryForm.code) {
		ElMessage.warning('请填写名称与编码');
		return;
	}
	const payload = {
		...categoryForm,
		color: (categoryForm.color || '').trim() || '#409EFF',
	};
	if (categoryForm.id) {
		await api.dailyTipsCategoryUpdate(payload);
	} else {
		await api.dailyTipsCategoryCreate(payload);
	}
	ElMessage.success('保存成功');
	categoryFormVisible.value = false;
	await loadCategories();
}

async function onCategoryDelete(row: { id: number; name: string; code: string }) {
	await ElMessageBox.confirm(
		`确认删除分类「${row.name}」？删除后不可在筛选与新建中选择；已关联的贴士仍保留该分类信息。`,
		'删除分类',
		{ type: 'warning' }
	);
	await api.dailyTipsCategoryDelete(row.id);
	ElMessage.success('已删除');
	await loadCategories();
	if (categoryFilter.value === row.code) {
		categoryFilter.value = '';
		await fetchList();
	}
}

async function onUploadAtt(opt: UploadRequestOptions) {
	uploading.value = true;
	try {
		const fd = new FormData();
		fd.append('file', opt.file);
		if (editingId.value) fd.append('tip_id', String(editingId.value));
		const res: any = await api.dailyTipsUploadAttachment(fd);
		const d = res?.data;
		if (!editingId.value && d?.tip_id) editingId.value = d.tip_id;
		form.attachments.push({
			id: d.id,
			file_name: d.file_name,
			file_url: d.file_url,
			file_size: d.file_size,
			mime_type: d.mime_type,
		});
		ElMessage.success('上传成功');
	} finally {
		uploading.value = false;
	}
}

function removeAtt(idx: number) {
	form.attachments.splice(idx, 1);
}

onMounted(async () => {
	await loadCategories();
	await fetchList();
});
</script>

<style scoped lang="scss">
.toolbar {
	margin-bottom: 12px;
	display: flex;
	gap: 8px;
	flex-wrap: wrap;
}
.pager {
	margin-top: 12px;
	display: flex;
	justify-content: flex-end;
}
.att-edit-list {
	list-style: none;
	padding: 0;
	margin: 8px 0 0;
	li {
		display: flex;
		align-items: center;
		gap: 8px;
	}
}
.cat-toolbar {
	margin-bottom: 12px;
}
.cat-color-swatch {
	display: inline-block;
	width: 20px;
	height: 20px;
	border-radius: 4px;
	border: 1px solid var(--el-border-color-lighter);
	vertical-align: middle;
}
.cat-color-field {
	display: flex;
	align-items: center;
	gap: 12px;
	width: 100%;
}
.cat-color-input {
	flex: 1;
	min-width: 0;
}
.daily-tip-content-form-item {
	:deep(.el-form-item__content) {
		display: block;
	}
}
</style>

<style lang="scss">
.daily-tip-form-dialog {
	display: flex;
	flex-direction: column;
	max-height: 90vh;
	max-height: 90dvh;
	margin-bottom: 0;

	.el-dialog__body {
		flex: 1 1 auto;
		min-height: 0;
		max-height: calc(90vh - 120px);
		max-height: calc(90dvh - 120px);
		overflow-x: hidden;
		overflow-y: auto;
		box-sizing: border-box;
	}

	.w-e-drop-panel,
	.w-e-select-list,
	.w-e-modal,
	.w-e-hover-bar.w-e-bar-show {
		z-index: 10050 !important;
	}

	.daily-tip-wang5-editor {
		position: relative;
		z-index: 1;
		transform: translateZ(0);
	}
}
</style>
