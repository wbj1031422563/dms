<template>
	<div class="office-requisition layout-padding">
		<div class="layout-padding-auto layout-padding-view">
			<el-row class="ml10 mb10" :gutter="10">
				<el-col :span="5">
					<el-input
						v-model="filters.search"
						clearable
						placeholder="单号、领用人、部门、创建人、用途、描述"
						@keyup.enter="onSearch"
					/>
				</el-col>
				<el-col :span="3">
					<el-select v-model="filters.status" clearable placeholder="状态" style="width: 100%" @change="fetchList">
						<el-option v-for="o in STATUS_OPTIONS" :key="o.value" :label="o.label" :value="o.value" />
					</el-select>
				</el-col>
				<el-col :span="8">
					<el-date-picker
						v-model="filters.createRange"
						type="datetimerange"
						value-format="YYYY-MM-DD HH:mm:ss"
						range-separator="至"
						start-placeholder="创建开始时间"
						end-placeholder="创建结束时间"
						style="width: 100%"
						@change="onSearch"
					/>
				</el-col>
				<el-col :span="8">
					<el-button type="primary" v-auth="'OfficeSupplyRequisition:Create'" @click="openCreate">新建领用单</el-button>
					<el-button type="success" plain v-auth="'OfficeSupplyRequisition:Export'" @click="onExport">导出</el-button>
					<el-button @click="onSearch">查询</el-button>
				</el-col>
			</el-row>

			<el-table v-loading="loading" :data="rows" border stripe style="width: 100%">
				<el-table-column prop="requisition_no" label="申请单号" min-width="150" show-overflow-tooltip />
				<el-table-column prop="applicant_name" label="领用人" width="100" />
				<el-table-column prop="dept_name" label="部门" width="120" show-overflow-tooltip />
				<el-table-column prop="purpose" label="用途" min-width="140" show-overflow-tooltip />
				<el-table-column prop="status_display" label="状态" width="100" />
				<el-table-column label="流程" width="90">
					<template #default="{ row }">
						<span v-if="row.flow_data_status === null">—</span>
						<el-tag v-else size="small" type="info">{{ flowStatusText(row.flow_data_status) }}</el-tag>
					</template>
				</el-table-column>
				<el-table-column label="创建人" width="100" show-overflow-tooltip>
					<template #default="{ row }">
						{{ row.creator_name || '—' }}
					</template>
				</el-table-column>
				<el-table-column prop="create_datetime" label="创建时间" width="170" />
				<el-table-column label="操作" fixed="right" width="320">
					<template #default="{ row }">
						<el-button type="primary" link v-auth="'OfficeSupplyRequisition:Retrieve'" @click="openDetail(row)">查看</el-button>
						<template v-if="row.status === 0">
							<el-button type="primary" link v-auth="'OfficeSupplyRequisition:Update'" @click="openEdit(row)">编辑</el-button>
							<el-button type="success" link v-auth="'OfficeSupplyRequisition:Submit'" @click="onSubmit(row)">提交审批</el-button>
							<el-button type="danger" link v-auth="'OfficeSupplyRequisition:Delete'" @click="onDelete(row)">删除</el-button>
						</template>
						<el-button
							v-if="row.status === 1"
							type="warning"
							link
							v-auth="'OfficeSupplyRequisition:Cancel'"
							@click="onCancel(row)"
						>
							撤销
						</el-button>
					</template>
				</el-table-column>
			</el-table>

			<div class="mt15 flex justify-end">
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
		</div>

		<!-- 新建 / 编辑 -->
		<el-dialog
			v-model="formVisible"
			:title="formTitle"
			width="1020px"
			destroy-on-close
			:close-on-click-modal="false"
			@closed="onFormDialogClosed"
		>
			<el-form ref="formRef" :model="form" :rules="formRules" label-width="100px">
				<el-form-item label="领用人" prop="applicant">
					<div class="applicant-picker-row">
						<el-input
							:model-value="applicantFieldDisplay"
							readonly
							:clearable="canClearApplicant"
							placeholder="请点击选择；选后可用退格/Delete 或右侧图标清空"
							class="applicant-input-clearable"
							style="flex: 1; min-width: 0"
							@clear="clearApplicantSelection"
							@keydown="onApplicantDisplayKeydown"
						/>
						<el-button type="primary" @click="openApplicantPicker">选择</el-button>
					</div>
					<p class="form-hint">在弹窗中按关键词搜索，每页 10 人。选好后可聚焦本框，按退格/Delete 清空，或点框内清除图标（无单独清空按钮）。</p>
				</el-form-item>
				<el-form-item label="创建人">
					<el-input :model-value="formCreatorDisplay" disabled style="width: 100%" />
				</el-form-item>
				<el-form-item label="申领部门" prop="dept">
					<el-select v-model="form.dept" clearable filterable placeholder="可选，默认本人部门" style="width: 100%">
						<el-option v-for="d in deptFlat" :key="d.id" :label="d.name" :value="d.id" />
					</el-select>
				</el-form-item>
				<el-form-item label="用途说明" prop="purpose">
					<el-input v-model="form.purpose" type="textarea" :rows="2" placeholder="选填" />
				</el-form-item>
				<el-form-item label="描述" prop="description">
					<el-input v-model="form.description" type="textarea" :rows="2" placeholder="选填" />
				</el-form-item>
				<el-form-item label="明细" prop="lines" required>
					<div class="mb8">
						<el-button type="primary" link @click="addLine">添加一行</el-button>
					</div>
					<el-table :data="form.lines" border size="small">
						<el-table-column label="分类" width="150">
							<template #default="{ row, $index }">
								<el-select
									v-model="row.category"
									clearable
									placeholder="先选分类"
									style="width: 100%"
									@change="onCategoryChange($index)"
								>
									<el-option v-for="c in categorySelectOptions" :key="c.value" :label="c.label" :value="c.value" />
								</el-select>
							</template>
						</el-table-column>
						<el-table-column label="耗材" min-width="280">
							<template #default="{ row, $index }">
								<el-select
									v-model="row.supply"
									filterable
									remote
									clearable
									reserve-keyword
									:disabled="row.category == null"
									:placeholder="row.category == null ? '请先选择分类' : '输入名称/品牌/规格搜索'"
									:remote-method="remoteMethodForLine($index)"
									:loading="row.supplyLoading"
									style="width: 100%"
									@visible-change="(v: boolean) => onSupplyDropdownVisible($index, v)"
									@change="onSupplyChange($index)"
								>
									<el-option
										v-for="s in supplyOptionsByIndex[$index] || []"
										:key="s.id"
										:label="`${s.name}（库存 ${s.quantity} ${s.unit}）`"
										:value="Number(s.id)"
									/>
								</el-select>
							</template>
						</el-table-column>
						<el-table-column label="数量" width="140">
							<template #default="{ row }">
								<el-input-number v-model="row.qty" :min="1" :step="1" controls-position="right" style="width: 100%" />
							</template>
						</el-table-column>
						<el-table-column label="备注" min-width="120">
							<template #default="{ row }">
								<el-input v-model="row.remark" placeholder="选填" />
							</template>
						</el-table-column>
						<el-table-column label="" width="70" fixed="right">
							<template #default="{ $index }">
								<el-button type="danger" link @click="removeLine($index)">删除</el-button>
							</template>
						</el-table-column>
					</el-table>
					<p class="form-hint">请先为每行选择分类，再在耗材框中输入关键字远程搜索；数据量大时不会一次加载全部。</p>
				</el-form-item>
			</el-form>
			<template #footer>
				<el-button @click="formVisible = false">取消</el-button>
				<el-button type="primary" :loading="saving" @click="saveForm">保存草稿</el-button>
			</template>
		</el-dialog>

		<!-- 领用人：搜索 + 分页（每页 10 人） -->
		<el-dialog
			v-model="applicantPickerVisible"
			title="选择领用人"
			width="720px"
			append-to-body
			destroy-on-close
			:close-on-click-modal="false"
		>
			<div class="applicant-picker-toolbar">
				<el-input
					v-model="applicantPickerSearch"
					clearable
					placeholder="姓名、账号、部门等关键词"
					style="flex: 1; min-width: 0"
					@clear="onApplicantPickerSearch"
					@keyup.enter="onApplicantPickerSearch"
				/>
				<el-button type="primary" :loading="applicantPickerLoading" @click="onApplicantPickerSearch">搜索</el-button>
			</div>
			<el-table
				v-loading="applicantPickerLoading"
				:data="applicantPickerRows"
				border
				stripe
				:row-class-name="applicantPickerRowClassName"
				class="applicant-picker-table"
				@row-click="onApplicantTableRowClick"
			>
				<el-table-column prop="name" label="姓名" width="120" show-overflow-tooltip />
				<el-table-column prop="username" label="账号" min-width="120" show-overflow-tooltip />
				<el-table-column prop="dept_name" label="部门" min-width="160" show-overflow-tooltip />
				<el-table-column label="操作" width="80" align="center" fixed="right">
					<template #default="{ row }">
						<el-button type="primary" link @click.stop="confirmApplicantFromPicker(row)">选择</el-button>
					</template>
				</el-table-column>
			</el-table>
			<div class="applicant-picker-pagination">
				<el-pagination
					v-model:current-page="applicantPickerPage"
					:page-size="APPLICANT_PICKER_PAGE_SIZE"
					:total="applicantPickerTotal"
					layout="total, prev, pager, next"
					:hide-on-single-page="false"
					@current-change="fetchApplicantPicker"
				/>
			</div>
		</el-dialog>

		<!-- 详情只读 -->
		<el-dialog v-model="detailVisible" title="领用单详情" width="720px" destroy-on-close>
			<el-descriptions v-if="detail" :column="1" border>
				<el-descriptions-item label="申请单号">{{ detail.requisition_no }}</el-descriptions-item>
				<el-descriptions-item label="领用人">{{ detail.applicant_name }}</el-descriptions-item>
				<el-descriptions-item label="部门">{{ detail.dept_name || '—' }}</el-descriptions-item>
				<el-descriptions-item label="创建人">{{ detail.creator_name || '—' }}</el-descriptions-item>
				<el-descriptions-item label="状态">{{ detail.status_display }}</el-descriptions-item>
				<el-descriptions-item label="用途">{{ detail.purpose || '—' }}</el-descriptions-item>
				<el-descriptions-item label="描述">{{ detail.description || '—' }}</el-descriptions-item>
				<el-descriptions-item label="流程状态">
					{{ detail.flow_data != null ? flowStatusText(detail.flow_data_status) : '未发起' }}
				</el-descriptions-item>
			</el-descriptions>
			<el-table v-if="detail?.lines?.length" :data="detail.lines" class="mt12" border size="small">
				<el-table-column prop="supply_name" label="耗材" />
				<el-table-column prop="category_snapshot_display" label="类别" width="120" />
				<el-table-column prop="qty" label="数量" width="90" />
				<el-table-column prop="remark" label="备注" show-overflow-tooltip />
			</el-table>
			<p v-else class="text-muted mt12">无明细</p>
			<template #footer>
				<el-button @click="detailVisible = false">关闭</el-button>
				<el-button
					v-if="detail && detail.status === 0"
					type="success"
					v-auth="'OfficeSupplyRequisition:Submit'"
					@click="detailSubmit"
				>
					提交审批
				</el-button>
				<el-button
					v-if="detail && detail.status === 1"
					type="warning"
					v-auth="'OfficeSupplyRequisition:Cancel'"
					@click="detailCancel"
				>
					撤销申请
				</el-button>
			</template>
		</el-dialog>
	</div>
</template>

<script lang="ts" setup name="OfficeSupplyRequisition">
import { computed, onMounted, reactive, ref, watch } from 'vue';
import type { FormInstance, FormRules } from 'element-plus';
import { ElMessage, ElMessageBox } from 'element-plus';
import { debounce } from 'lodash-es';
import * as userApi from '/@/views/system/user/api';
import * as api from './api';
import type { CatalogOptionParams } from './api';
import { useDeptInfoStore } from '/@/stores/modules/dept';
import { useUserInfo } from '/@/stores/userInfo';
import { dictionary } from '/@/utils/dictionary';

const OFFICE_SUPPLY_CATEGORY_DICT_KEY = 'office_supply_category';

const STATUS_OPTIONS = [
	{ value: 0, label: '待提交' },
	{ value: 1, label: '审批中' },
	{ value: 2, label: '已通过' },
	{ value: 3, label: '已驳回' },
	{ value: 4, label: '已撤销' },
];

/** 耗材分类：系统字典 office_supply_category */
const categorySelectOptions = computed(() => {
	const data = dictionary(OFFICE_SUPPLY_CATEGORY_DICT_KEY);
	const arr = Array.isArray(data) ? data : [];
	return arr.map((c: { value: unknown; label: string }) => ({
		label: c.label,
		value: String(c.value),
	}));
});

const FLOW_STATUS_MAP: Record<number, string> = {
	0: '进行中',
	1: '审核通过',
	2: '审核驳回',
	3: '审核撤销',
};

function flowStatusText(v: number | null | undefined) {
	if (v === null || v === undefined) return '—';
	return FLOW_STATUS_MAP[v] ?? String(v);
}

/** 详情里 supply 可能是 id 或嵌套对象，统一为 el-option 的 value（数字 id） */
function normalizeSupplyId(v: unknown): number | null {
	if (v == null || v === '') return null;
	if (typeof v === 'object' && v !== null && 'id' in (v as Record<string, unknown>)) {
		const id = Number((v as { id: number }).id);
		return Number.isFinite(id) ? id : null;
	}
	const n = Number(v);
	return Number.isFinite(n) ? n : null;
}

const deptStore = useDeptInfoStore();
const userInfoStore = useUserInfo();
const deptFlat = computed(() => (deptStore.list || []) as { id: number; name: string }[]);
const currentUserName = computed(
	() => userInfoStore.userInfos?.name || userInfoStore.userInfos?.username || '—'
);

/** 编辑时从详情接口回填；新建为当前登录人（与保存时后端 creator 一致） */
const editCreatorName = ref<string | null>(null);
const formCreatorDisplay = computed(() => {
	if (editingId.value != null) {
		const n = editCreatorName.value?.trim();
		return n || '—';
	}
	return currentUserName.value;
});

function currentUserId(): number | null {
	const n = Number(userInfoStore.userInfos?.id);
	return Number.isFinite(n) && n > 0 ? n : null;
}

const loading = ref(false);
const rows = ref<any[]>([]);
const page = ref(1);
const limit = ref(10);
const total = ref(0);
const filters = reactive({
	search: '',
	status: '' as number | '' | null,
	createRange: [] as string[],
});

type LineRow = {
	category: string | null;
	supply: number | null;
	qty: number;
	remark: string;
	supplyLoading?: boolean;
};

const supplyOptionsByIndex = reactive<Record<number, any[]>>({});

const formVisible = ref(false);
const formTitle = ref('新建领用单');
const saving = ref(false);
const editingId = ref<number | null>(null);
const formRef = ref<FormInstance>();
const form = reactive({
	applicant: null as number | null,
	dept: null as number | null,
	purpose: '',
	description: '',
	lines: [] as LineRow[],
});

/** 领用人显示名（与 form.applicant 对应） */
const applicantLabelFallback = ref('');

const applicantFieldDisplay = computed(() => {
	return (
		applicantLabelFallback.value || (form.applicant != null ? `用户#${form.applicant}` : '')
	);
});

const canClearApplicant = computed(() => form.applicant != null);

function clearApplicantSelection() {
	form.applicant = null;
	applicantLabelFallback.value = '';
	void formRef.value?.validateField('applicant');
}

function onApplicantDisplayKeydown(e: KeyboardEvent) {
	if (form.applicant == null) return;
	if (e.key === 'Backspace' || e.key === 'Delete') {
		e.preventDefault();
		clearApplicantSelection();
	}
}

const formRules: FormRules = {
	applicant: [
		{
			required: true,
			message: '请选择领用人',
			trigger: 'change',
		},
	],
	lines: [
		{
			validator: (_r, v, cb) => {
				if (!v || !v.length) {
					cb(new Error('请至少添加一行明细'));
					return;
				}
				for (const line of v as LineRow[]) {
					if (line.category == null || line.category === '') {
						cb(new Error('每行请先选择耗材分类'));
						return;
					}
					if (!line.supply || !line.qty || line.qty < 1) {
						cb(new Error('请选择耗材并填写有效数量'));
						return;
					}
				}
				cb();
			},
			trigger: 'change',
		},
	],
};

const APPLICANT_PICKER_PAGE_SIZE = 10;
const applicantPickerVisible = ref(false);
const applicantPickerSearch = ref('');
const applicantPickerPage = ref(1);
const applicantPickerTotal = ref(0);
const applicantPickerRows = ref<any[]>([]);
const applicantPickerLoading = ref(false);

function formatUserPickerLabel(row: any) {
	const name = String(row.name ?? '').trim();
	const un = String(row.username ?? '').trim();
	if (name && un && name !== un) return `${name}（${un}）`;
	return name || un || (row.id != null ? `用户#${row.id}` : '');
}

function applicantPickerRowClassName({ row }: { row: any }) {
	return form.applicant != null && Number(row.id) === form.applicant ? 'applicant-picker-row--active' : '';
}

function openApplicantPicker() {
	applicantPickerSearch.value = '';
	applicantPickerPage.value = 1;
	applicantPickerVisible.value = true;
	void fetchApplicantPicker();
}

async function fetchApplicantPicker() {
	applicantPickerLoading.value = true;
	try {
		const res: any = await userApi.GetList({
			page: applicantPickerPage.value,
			limit: APPLICANT_PICKER_PAGE_SIZE,
			search: applicantPickerSearch.value?.trim() || undefined,
		} as any);
		applicantPickerRows.value = res.data || [];
		applicantPickerTotal.value = res.total ?? 0;
	} catch {
		applicantPickerRows.value = [];
		applicantPickerTotal.value = 0;
	} finally {
		applicantPickerLoading.value = false;
	}
}

function onApplicantPickerSearch() {
	applicantPickerPage.value = 1;
	void fetchApplicantPicker();
}

function confirmApplicantFromPicker(row: any) {
	const id = Number(row.id);
	if (!Number.isFinite(id) || id <= 0) {
		ElMessage.warning('无效用户');
		return;
	}
	form.applicant = id;
	applicantLabelFallback.value = formatUserPickerLabel(row);
	applicantPickerVisible.value = false;
	void formRef.value?.validateField('applicant');
}

function onApplicantTableRowClick(row: any) {
	confirmApplicantFromPicker(row);
}

const detailVisible = ref(false);
const detail = ref<any>(null);

function clearLineOptionCache() {
	Object.keys(supplyOptionsByIndex).forEach((k) => {
		delete supplyOptionsByIndex[Number(k)];
	});
}

async function loadLineSupplyOptions(index: number, query: string, ensureSupplyId?: number | null) {
	const line = form.lines[index];
	if (!line || line.category == null || line.category === '') {
		supplyOptionsByIndex[index] = [];
		return;
	}
	line.supplyLoading = true;
	try {
		const params: CatalogOptionParams = {
			limit: 80,
			category: line.category ?? undefined,
			search: query?.trim() || undefined,
		};
		if (ensureSupplyId) params.ids = String(ensureSupplyId);
		const res: any = await api.GetCatalogOptions(params);
		supplyOptionsByIndex[index] = Array.isArray(res?.data) ? res.data : [];
	} catch {
		supplyOptionsByIndex[index] = [];
	} finally {
		line.supplyLoading = false;
	}
}

const debouncers = new Map<number, ReturnType<typeof debounce>>();

function getLineRemoteDebouncer(index: number) {
	let fn = debouncers.get(index);
	if (!fn) {
		fn = debounce((q: string) => {
			void loadLineSupplyOptions(index, q, null);
		}, 320);
		debouncers.set(index, fn);
	}
	return fn;
}

function remoteSupplySearch(index: number, query: string) {
	getLineRemoteDebouncer(index)(query);
}

function remoteMethodForLine(index: number) {
	return (query: unknown) => remoteSupplySearch(index, String(query ?? ''));
}

function onSupplyDropdownVisible(index: number, visible: boolean) {
	if (!visible) return;
	const line = form.lines[index];
	if (line?.category == null) return;
	void loadLineSupplyOptions(index, '', line.supply);
}

function onCategoryChange(index: number) {
	const line = form.lines[index];
	if (!line) return;
	line.supply = null;
	supplyOptionsByIndex[index] = [];
	if (line.category != null) {
		void loadLineSupplyOptions(index, '', null);
	}
}

async function fetchList() {
	loading.value = true;
	try {
		const [createStart, createEnd] = filters.createRange || [];
		const params: Record<string, unknown> = {
			page: page.value,
			limit: limit.value,
		};
		if (filters.search?.trim()) params.search = filters.search.trim();
		if (filters.status !== '' && filters.status !== null) params.status = filters.status;
		if (createStart) params.create_datetime_start = createStart;
		if (createEnd) params.create_datetime_end = createEnd;
		const res: any = await api.GetList(params);
		rows.value = res.data || [];
		total.value = res.total ?? 0;
	} finally {
		loading.value = false;
	}
}

const debouncedListSearch = debounce(() => {
	page.value = 1;
	void fetchList();
}, 400);

watch(
	() => filters.search,
	() => {
		debouncedListSearch();
	}
);

function onSearch() {
	debouncedListSearch.cancel();
	page.value = 1;
	void fetchList();
}

function onExport() {
	const [createStart, createEnd] = filters.createRange || [];
	const params: Record<string, unknown> = {};
	if (filters.search?.trim()) params.search = filters.search.trim();
	if (filters.status !== '' && filters.status !== null) params.status = filters.status;
	if (createStart) params.create_datetime_start = createStart;
	if (createEnd) params.create_datetime_end = createEnd;
	void api.exportRequisitions(params);
}

function openCreate() {
	editingId.value = null;
	editCreatorName.value = null;
	formTitle.value = '新建领用单';
	applicantLabelFallback.value = currentUserName.value;
	form.applicant = currentUserId();
	form.dept = null;
	form.purpose = '';
	form.description = '';
	clearLineOptionCache();
	debouncers.clear();
	form.lines = [{ category: null, supply: null, qty: 1, remark: '', supplyLoading: false }];
	formVisible.value = true;
}

function onFormDialogClosed() {
	editingId.value = null;
	editCreatorName.value = null;
	form.lines = [];
	clearLineOptionCache();
	debouncers.clear();
}

function resetForm() {
	onFormDialogClosed();
}

async function openEdit(row: any) {
	const res: any = await api.GetDetail(row.id);
	const d = res.data;
	editingId.value = d.id;
	editCreatorName.value = d.creator_name != null && d.creator_name !== '' ? String(d.creator_name) : null;
	formTitle.value = '编辑领用单';
	const ap = d.applicant != null && d.applicant !== '' ? Number(d.applicant) : null;
	form.applicant = Number.isFinite(ap as number) && (ap as number) > 0 ? (ap as number) : currentUserId();
	applicantLabelFallback.value = d.applicant_name || '';
	form.dept = d.dept ?? null;
	form.purpose = d.purpose || '';
	form.description = d.description || '';
	form.lines = (d.lines || []).map((x: any) => ({
		category:
			x.category_snapshot != null && x.category_snapshot !== ''
				? String(x.category_snapshot)
				: null,
		supply: normalizeSupplyId(x.supply),
		qty: x.qty,
		remark: x.remark || '',
		supplyLoading: false,
	}));
	if (!form.lines.length) {
		form.lines = [{ category: null, supply: null, qty: 1, remark: '', supplyLoading: false }];
	}
	formVisible.value = true;
	clearLineOptionCache();
	debouncers.clear();
	for (let i = 0; i < form.lines.length; i++) {
		const ln = form.lines[i];
		if (ln.category != null) {
			await loadLineSupplyOptions(i, '', ln.supply);
		}
	}
}

async function openDetail(row: any) {
	const res: any = await api.GetDetail(row.id);
	detail.value = res.data;
	detailVisible.value = true;
}

function addLine() {
	form.lines.push({ category: null, supply: null, qty: 1, remark: '', supplyLoading: false });
}

function removeLine(i: number) {
	form.lines.splice(i, 1);
	clearLineOptionCache();
	debouncers.clear();
}

function onSupplyChange(index: number) {
	const line = form.lines[index];
	if (!line?.supply) return;
	const cur = Number(line.supply);
	const dup = form.lines.filter((l, i) => i !== index && Number(l.supply) === cur);
	if (dup.length) {
		ElMessage.warning('同一申请不能重复选择同一种耗材');
		line.supply = null;
	}
}

async function saveForm() {
	await formRef.value?.validate();
	const payload: any = {
		applicant: form.applicant,
		dept: form.dept,
		purpose: form.purpose || undefined,
		description: form.description || undefined,
		lines: form.lines.map((l) => ({
			supply: l.supply,
			qty: l.qty,
			remark: l.remark || undefined,
		})),
	};
	saving.value = true;
	try {
		if (editingId.value) {
			await api.Update(editingId.value, payload);
			ElMessage.success('保存成功');
		} else {
			await api.Create(payload);
			ElMessage.success('已保存草稿');
		}
		formVisible.value = false;
		await fetchList();
	} finally {
		saving.value = false;
	}
}

async function onSubmit(row: any) {
	await ElMessageBox.confirm('提交后将进入审批流程（若已配置流程），是否继续？', '提交审批', {
		type: 'warning',
	});
	await api.Submit(row.id);
	ElMessage.success('提交成功');
	await fetchList();
}

async function onCancel(row: any) {
	await ElMessageBox.confirm('撤销后将终止当前审批流程，是否继续？', '撤销申请', { type: 'warning' });
	await api.Cancel(row.id);
	ElMessage.success('已撤销');
	await fetchList();
}

async function detailSubmit() {
	if (!detail.value?.id) return;
	await ElMessageBox.confirm('提交后将进入审批流程，是否继续？', '提交审批', { type: 'warning' });
	await api.Submit(detail.value.id);
	ElMessage.success('提交成功');
	detailVisible.value = false;
	await fetchList();
}

async function detailCancel() {
	if (!detail.value?.id) return;
	await ElMessageBox.confirm('撤销后将终止当前审批流程，是否继续？', '撤销申请', { type: 'warning' });
	await api.Cancel(detail.value.id);
	ElMessage.success('已撤销');
	detailVisible.value = false;
	await fetchList();
}

async function onDelete(row: any) {
	await ElMessageBox.confirm('确定删除该草稿？', '确认', { type: 'warning' });
	await api.Remove(row.id);
	ElMessage.success('已删除');
	await fetchList();
}

onMounted(async () => {
	await deptStore.requestDeptInfo();
	await fetchList();
});
</script>

<style scoped>
.text-muted {
	color: var(--el-text-color-secondary);
	font-size: 13px;
}
.mb8 {
	margin-bottom: 8px;
}
.mt12 {
	margin-top: 12px;
}
.mt15 {
	margin-top: 15px;
}
.ml10 {
	margin-left: 10px;
}
.mb10 {
	margin-bottom: 10px;
}
.form-hint {
	margin-top: 8px;
	font-size: 12px;
	color: var(--el-text-color-secondary);
	line-height: 1.5;
}
.applicant-picker-row {
	display: flex;
	gap: 8px;
	align-items: center;
}
.applicant-picker-toolbar {
	display: flex;
	gap: 8px;
	align-items: center;
	margin-bottom: 12px;
}
.applicant-picker-table {
	width: 100%;
}
.applicant-picker-pagination {
	margin-top: 12px;
	display: flex;
	justify-content: flex-end;
}
:deep(.applicant-picker-row--active) > td {
	background: var(--el-color-primary-light-9) !important;
}
</style>
