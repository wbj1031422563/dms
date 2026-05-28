<template>
	<fs-page>
		<div class="toolbar">
			<el-button type="primary" @click="openCreate">新增贴士</el-button>
			<el-button :disabled="!selectedIds.length" @click="batchDel">批量删除</el-button>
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
				<el-select v-model="category" clearable placeholder="全部" style="width: 130px" @change="fetchList">
					<el-option v-for="c in categoryOptions" :key="c.value" :label="c.label" :value="c.value" />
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
			<el-table-column prop="category_label" label="分类" width="100" />
			<el-table-column prop="status" label="状态" width="90">
				<template #default="{ row }">
					<el-tag :type="statusTagType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
				</template>
			</el-table-column>
			<el-table-column prop="weight" label="权重" width="72" align="center" />
			<el-table-column label="置顶" width="72" align="center">
				<template #default="{ row }">{{ row.is_pinned ? '是' : '否' }}</template>
			</el-table-column>
			<el-table-column prop="publish_start" label="生效开始" width="170" />
			<el-table-column prop="publish_end" label="生效结束" width="170" />
			<el-table-column label="操作" width="220" fixed="right">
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

		<el-drawer v-model="drawerVisible" :title="drawerTitle" size="55%" destroy-on-close @closed="resetForm">
			<el-form ref="formRef" :model="form" :rules="rules" label-width="110px">
				<el-form-item label="标题" prop="title">
					<el-input v-model="form.title" maxlength="120" show-word-limit />
				</el-form-item>
				<el-form-item label="分类" prop="category">
					<el-select v-model="form.category" style="width: 100%" @change="onCategoryChange">
						<el-option v-for="c in categoryOptions" :key="c.value" :label="c.label" :value="c.value" />
					</el-select>
				</el-form-item>
				<el-form-item label="类型" prop="tip_type">
					<el-radio-group v-model="form.tip_type">
						<el-radio value="regular">常规</el-radio>
						<el-radio value="temporary">临时调整</el-radio>
						<el-radio value="attachment">附件主导</el-radio>
					</el-radio-group>
				</el-form-item>
				<el-form-item v-if="form.tip_type === 'temporary'" label="覆盖贴士" prop="override_of">
					<el-select
						v-model="form.override_of"
						filterable
						placeholder="选择被覆盖的常规贴士"
						style="width: 100%"
					>
						<el-option
							v-for="t in regularTipOptions"
							:key="t.id"
							:label="`${t.title}（${t.category_label || t.category}）`"
							:value="t.id"
						/>
					</el-select>
					<el-text type="warning" size="small">发布后将临时覆盖所选常规贴士的展示</el-text>
				</el-form-item>
				<el-form-item label="摘要">
					<el-input v-model="form.summary" type="textarea" :rows="2" maxlength="255" show-word-limit />
				</el-form-item>

				<template v-if="form.category === 'meal'">
					<el-divider content-position="left">就餐时段（工作日）</el-divider>
					<el-form-item label="早餐">
						<el-input v-model="mealForm.weekday.breakfast" placeholder="如 07:00-08:30" />
					</el-form-item>
					<el-form-item label="午餐">
						<el-input v-model="mealForm.weekday.lunch" placeholder="如 11:30-13:00" />
					</el-form-item>
					<el-form-item label="晚餐">
						<el-input v-model="mealForm.weekday.dinner" placeholder="如 17:30-19:00" />
					</el-form-item>
					<el-divider content-position="left">就餐时段（周末）</el-divider>
					<el-form-item label="早餐">
						<el-input v-model="mealForm.weekend.breakfast" placeholder="可留空" />
					</el-form-item>
					<el-form-item label="午餐">
						<el-input v-model="mealForm.weekend.lunch" />
					</el-form-item>
					<el-form-item label="晚餐">
						<el-input v-model="mealForm.weekend.dinner" />
					</el-form-item>
					<el-form-item label="备注">
						<el-input v-model="mealForm.remark" type="textarea" :rows="2" />
					</el-form-item>
				</template>

				<template v-else-if="form.category === 'shuttle'">
					<div v-for="(line, idx) in shuttleLines" :key="idx" class="shuttle-line-edit">
						<el-divider content-position="left">线路 {{ idx + 1 }}</el-divider>
						<el-form-item label="线路名称">
							<el-input v-model="line.name" />
						</el-form-item>
						<el-form-item label="发车时刻">
							<el-input v-model="line.departuresText" placeholder="多个时刻用逗号分隔，如 07:30,08:00" />
						</el-form-item>
						<el-form-item label="途经站">
							<el-input v-model="line.stopsText" placeholder="逗号分隔" />
						</el-form-item>
						<el-form-item label="生效日">
							<el-input v-model="line.effective_days" placeholder="1-7 表示周一至周日，逗号分隔" />
						</el-form-item>
						<el-form-item label="备注">
							<el-input v-model="line.remark" />
						</el-form-item>
						<el-button v-if="shuttleLines.length > 1" type="danger" text @click="removeShuttleLine(idx)">
							删除本线路
						</el-button>
					</div>
					<el-button type="primary" plain @click="addShuttleLine">添加线路</el-button>
				</template>

				<el-form-item v-else label="正文">
					<el-input v-model="form.content" type="textarea" :rows="6" placeholder="富文本 HTML 或纯文本" />
				</el-form-item>

				<el-form-item v-if="form.category === 'meal' || form.category === 'shuttle'" label="补充说明">
					<el-input v-model="form.content" type="textarea" :rows="3" />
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
						type="datetime"
						value-format="YYYY-MM-DD HH:mm:ss"
						style="width: 100%"
						clearable
					/>
				</el-form-item>
				<el-form-item label="生效结束">
					<el-date-picker
						v-model="form.publish_end"
						type="datetime"
						value-format="YYYY-MM-DD HH:mm:ss"
						style="width: 100%"
						clearable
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
				<el-form-item>
					<el-button type="primary" :loading="saving" @click="submitForm">保存</el-button>
					<el-button @click="drawerVisible = false">取消</el-button>
				</el-form-item>
			</el-form>
		</el-drawer>
	</fs-page>
</template>

<script lang="ts" setup name="dailyTipsManage">
import { computed, onMounted, reactive, ref } from 'vue';
import {
	ElMessage,
	ElMessageBox,
	type FormInstance,
	type FormRules,
	type UploadRequestOptions,
} from 'element-plus';
import * as api from '/@/views/daily_tips/api';

const CATEGORY_OPTIONS = [
	{ value: 'meal', label: '就餐时间' },
	{ value: 'shuttle', label: '班车信息' },
	{ value: 'office', label: '办公提示' },
	{ value: 'other', label: '其他' },
];

const loading = ref(false);
const saving = ref(false);
const uploading = ref(false);
const rows = ref<any[]>([]);
const page = ref(1);
const limit = ref(10);
const total = ref(0);
const status = ref('');
const category = ref('');
const keyword = ref('');
const selectedIds = ref<number[]>([]);
const drawerVisible = ref(false);
const editingId = ref<number | null>(null);
const formRef = ref<FormInstance>();
const regularTipOptions = ref<any[]>([]);
const categoryOptions = CATEGORY_OPTIONS;

const defaultMeal = () => ({
	weekday: { breakfast: '', lunch: '', dinner: '' },
	weekend: { breakfast: '', lunch: '', dinner: '' },
	remark: '',
});
const mealForm = reactive(defaultMeal());

type ShuttleLineEdit = {
	name: string;
	departuresText: string;
	stopsText: string;
	effective_days: string;
	remark: string;
};
const shuttleLines = ref<ShuttleLineEdit[]>([
	{ name: '', departuresText: '', stopsText: '', effective_days: '1,2,3,4,5', remark: '' },
]);

const form = reactive({
	title: '',
	category: 'meal',
	tip_type: 'regular',
	summary: '',
	content: '',
	weight: 0,
	is_pinned: false,
	show_on_home: true,
	publish_start: '',
	publish_end: '',
	override_of: null as number | null,
	attachments: [] as any[],
});

const rules: FormRules = {
	title: [{ required: true, message: '请输入标题', trigger: 'blur' }],
	category: [{ required: true, message: '请选择分类', trigger: 'change' }],
};

const drawerTitle = computed(() => (editingId.value ? '编辑贴士' : '新增贴士'));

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

async function fetchList() {
	loading.value = true;
	try {
		const res: any = await api.dailyTipsGetList({
			page: page.value,
			limit: limit.value,
			status: status.value || undefined,
			category: category.value || undefined,
			keyword: keyword.value || undefined,
		});
		const data = res?.data;
		rows.value = data?.data ?? data ?? [];
		total.value = data?.total ?? rows.value.length;
	} finally {
		loading.value = false;
	}
}

async function loadRegularOptions() {
	const res: any = await api.dailyTipsGetList({
		limit: 200,
		status: 'published',
		category: form.category || undefined,
	});
	const list = res?.data?.data ?? res?.data ?? [];
	regularTipOptions.value = list.filter((t: any) => t.tip_type === 'regular');
}

function resetForm() {
	editingId.value = null;
	Object.assign(form, {
		title: '',
		category: 'meal',
		tip_type: 'regular',
		summary: '',
		content: '',
		weight: 0,
		is_pinned: false,
		show_on_home: true,
		publish_start: '',
		publish_end: '',
		override_of: null,
		attachments: [],
	});
	Object.assign(mealForm, defaultMeal());
	shuttleLines.value = [
		{ name: '', departuresText: '', stopsText: '', effective_days: '1,2,3,4,5', remark: '' },
	];
}

function onCategoryChange() {
	loadRegularOptions();
}

function openCreate() {
	resetForm();
	drawerVisible.value = true;
	loadRegularOptions();
}

async function openEdit(id: number) {
	resetForm();
	editingId.value = id;
	const res: any = await api.dailyTipsGetDetail(id);
	const d = res?.data ?? res;
	Object.assign(form, {
		title: d.title,
		category: d.category,
		tip_type: d.tip_type,
		summary: d.summary,
		content: d.content,
		weight: d.weight,
		is_pinned: d.is_pinned,
		show_on_home: d.show_on_home,
		publish_start: d.publish_start,
		publish_end: d.publish_end,
		override_of: d.override_of,
		attachments: (d.attachments || []).map((a: any) => ({
			id: a.id,
			file_name: a.file_name,
			file_url: a.file_url,
			file_size: a.file_size,
			mime_type: a.mime_type,
			sort: a.sort,
		})),
	});
	if (d.category === 'meal' && d.structured_data) {
		Object.assign(mealForm, defaultMeal(), d.structured_data);
	}
	if (d.category === 'shuttle' && d.structured_data?.lines) {
		shuttleLines.value = d.structured_data.lines.map((line: any) => ({
			name: line.name || '',
			departuresText: (line.departures || []).join(','),
			stopsText: (line.stops || []).join(','),
			effective_days: line.effective_days || '',
			remark: line.remark || '',
		}));
	}
	drawerVisible.value = true;
	loadRegularOptions();
}

function buildStructuredData() {
	if (form.category === 'meal') {
		return { ...mealForm };
	}
	if (form.category === 'shuttle') {
		return {
			lines: shuttleLines.value.map((line) => ({
				name: line.name,
				departures: line.departuresText
					.split(/[,，]/)
					.map((s) => s.trim())
					.filter(Boolean),
				stops: line.stopsText
					.split(/[,，]/)
					.map((s) => s.trim())
					.filter(Boolean),
				effective_days: line.effective_days,
				remark: line.remark,
			})),
		};
	}
	return null;
}

function buildPayload() {
	return {
		...form,
		id: editingId.value,
		structured_data: buildStructuredData(),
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
	if (form.tip_type === 'temporary' && !form.override_of) {
		ElMessage.warning('临时调整须选择被覆盖的常规贴士');
		return;
	}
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
		drawerVisible.value = false;
		fetchList();
	} finally {
		saving.value = false;
	}
}

async function onPublish(id: number) {
	await ElMessageBox.confirm('确认发布该贴士？', '提示');
	await api.dailyTipsPublish(id);
	ElMessage.success('发布成功');
	fetchList();
}

async function onOffline(id: number) {
	await api.dailyTipsOffline(id);
	ElMessage.success('已下线');
	fetchList();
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

function addShuttleLine() {
	shuttleLines.value.push({
		name: '',
		departuresText: '',
		stopsText: '',
		effective_days: '1,2,3,4,5',
		remark: '',
	});
}
function removeShuttleLine(idx: number) {
	shuttleLines.value.splice(idx, 1);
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

onMounted(fetchList);
</script>

<style scoped lang="scss">
.toolbar {
	margin-bottom: 12px;
	display: flex;
	gap: 8px;
}
.pager {
	margin-top: 12px;
	display: flex;
	justify-content: flex-end;
}
.shuttle-line-edit {
	margin-bottom: 8px;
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
</style>
