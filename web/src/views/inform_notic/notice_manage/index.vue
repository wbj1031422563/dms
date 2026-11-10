<template>
	<PageShell title="通知管理" description="维护通知草稿、发布范围与阅读反馈。">
		<PageSection label="通知筛选与列表">
			<NoticeManageQueryPanel
				:status-tab="statusTab"
				:filters="filters"
				:selected-count="selectedIds.length"
				:loading="loading"
				:busy="bulkBusy"
				:filters-pending="filtersPending"
				@update:status-tab="onStatusTabUpdate"
				@update:filters="onFiltersUpdate"
				@create="openCreate"
				@batch-publish="batchPublish"
				@batch-delete="batchDel"
				@refresh="fetchList"
				@search="onSearch"
				@reset="onResetSearch"
			/>

			<el-alert v-if="bulkReport" :title="bulkReport" type="warning" show-icon @close="bulkReport = ''" />
			<NoticeManageTable
				:loading="loading"
				:error="listError"
				:busy="bulkBusy"
				:rows="rows"
				:page="page"
				:limit="limit"
				:total="total"
				:status-label="statusLabel"
				:has-filters="hasFilters"
				@selection-change="onSel"
				@row-click="onRowClick"
				@edit="openEdit"
				@publish="onPublish"
				@revoke="onRevoke"
				@re-push="onRePush"
				@archive="onArchive"
				@stats="openStats"
				@delete="onDelete"
				@change-page="noticeList.changePage"
				@reset="onResetSearch"
				@refresh="fetchList"
			/>
		</PageSection>

		<PageDrawer
			v-model="drawerVisible"
			class="inform-notic-notice-drawer"
			body-class="inform-notic-notice-drawer-body"
			:title="drawerTitle"
			size="50%"
			destroy-on-close
			@closed="resetForm"
		>
			<el-form ref="formRef" :model="form" :rules="rules" label-width="110px" class="notice-form">
				<el-form-item label="标题" prop="title">
					<el-input v-model="form.title" maxlength="200" show-word-limit placeholder="通知标题" />
				</el-form-item>
				<el-form-item label="通知类型" prop="notice_type">
					<el-radio-group v-model="form.notice_type">
						<el-radio label="normal">普通公告</el-radio>
						<el-radio label="urgent">紧急通知</el-radio>
					</el-radio-group>
				</el-form-item>
				<el-form-item label="接收范围" prop="scope_type">
					<el-select v-model="form.scope_type" style="width: 100%" @change="onScopeChange">
						<el-option :value="0" label="指定用户" />
						<el-option :value="1" label="按角色" />
						<el-option :value="2" label="按部门" />
						<el-option :value="3" label="全员" />
						<el-option :value="4" label="指定用户+部门" />
					</el-select>
				</el-form-item>
				<el-form-item v-if="form.scope_type === 0 || form.scope_type === 4" label="目标用户" prop="target_user">
					<OrgUserPicker v-model="form.target_user" />
				</el-form-item>
				<el-form-item v-if="form.scope_type === 1" label="目标角色" prop="target_role">
					<el-select
						v-model="form.target_role"
						multiple
						filterable
						remote
						remote-show-suffix
						:remote-method="searchRoleOptions"
						:loading="roleOptionsLoading"
						reserve-keyword
						placeholder="输入角色名搜索"
						style="width: 100%"
					>
						<el-option v-for="r in roleOptions" :key="r.id" :label="r.name" :value="r.id" />
					</el-select>
				</el-form-item>
				<el-form-item v-if="form.scope_type === 2 || form.scope_type === 4" label="目标部门" prop="target_dept">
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
				<el-form-item label="分类" prop="category">
					<el-select v-model="form.category" clearable placeholder="可选" style="width: 100%">
						<el-option v-for="c in categoryOptions" :key="c.id" :label="c.name" :value="c.id" />
					</el-select>
				</el-form-item>
				<el-form-item label="置顶">
					<el-switch v-model="form.is_top" />
				</el-form-item>
				<el-form-item label="内容" prop="content" class="notice-content-form-item">
					<NoticeWangEditor5
						:get-html="form.content"
						:notice-id="editingId"
						height="420px"
						placeholder="请输入通知正文，可排版、插入图片（图片上传后自动回显）"
						@update:getHtml="onEditorHtml"
						@createdNoticeId="onCreatedNoticeId"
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
		</PageDrawer>

		<PageDialog v-model="statsVisible" title="阅读统计" width="420px" destroy-on-close>
			<el-descriptions v-if="stats" :column="1" border>
				<el-descriptions-item label="接收总人数">{{ stats.total }}</el-descriptions-item>
				<el-descriptions-item label="已读">{{ stats.read }}</el-descriptions-item>
				<el-descriptions-item label="未读">{{ stats.unread }}</el-descriptions-item>
			</el-descriptions>
		</PageDialog>

		<PageDialog v-model="rePushVisible" title="补推通知" width="680px" destroy-on-close @closed="resetRePushForm">
			<el-form :model="rePushForm" label-width="110px">
				<el-form-item label="接收范围">
					<el-select v-model="rePushForm.scope_type" style="width: 100%" @change="onRePushScopeChange">
						<el-option :value="0" label="指定用户" />
						<el-option :value="1" label="按角色" />
						<el-option :value="2" label="按部门" />
						<el-option :value="3" label="全员" />
						<el-option :value="4" label="指定用户+部门" />
					</el-select>
				</el-form-item>
				<el-form-item v-if="rePushForm.scope_type === 0 || rePushForm.scope_type === 4" label="目标用户">
					<OrgUserPicker v-model="rePushForm.target_user" />
				</el-form-item>
				<el-form-item v-if="rePushForm.scope_type === 1" label="目标角色">
					<el-select
						v-model="rePushForm.target_role"
						multiple
						filterable
						remote
						remote-show-suffix
						:remote-method="searchRoleOptions"
						:loading="roleOptionsLoading"
						reserve-keyword
						placeholder="输入角色名搜索"
						style="width: 100%"
					>
						<el-option v-for="r in roleOptions" :key="r.id" :label="r.name" :value="r.id" />
					</el-select>
				</el-form-item>
				<el-form-item v-if="rePushForm.scope_type === 2 || rePushForm.scope_type === 4" label="目标部门">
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
		</PageDialog>
	</PageShell>
</template>

<script lang="ts" setup name="noticeManage">
import { computed, onActivated, onDeactivated, onMounted, reactive, ref, watch, nextTick } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage, ElMessageBox, type FormInstance, type FormRules, type UploadRequestOptions } from 'element-plus';
import * as api from '/@/views/inform_notic/api';
import { NOTICE_MANAGE_DETAIL_NAME } from '/@/views/inform_notic/routes';
import { GetDept } from '/@/views/system/user/api';
import { request } from '/@/utils/service';
import NoticeWangEditor5 from '/@/views/inform_notic/components/NoticeWangEditor5.vue';
import '/@/views/inform_notic/styles/wang-editor-drawer.scss';
import NoticeManageQueryPanel from './components/NoticeManageQueryPanel.vue';
import NoticeManageTable from './components/NoticeManageTable.vue';
import OrgUserPicker from '/@/components/OrgUserPicker/index.vue';
import PageShell from '/@/components/page/PageShell.vue';
import PageSection from '/@/components/page/PageSection.vue';
import { usePagedList } from '/@/components/page/usePagedList';
import PageDialog from '/@/components/page/PageDialog.vue';
import PageDrawer from '/@/components/page/PageDrawer.vue';

/** 无实质正文（含仅空段落）视为空；含图片则不为空 */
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

function onEditorHtml(val: string) {
	form.content = val;
	nextTick(() => {
		formRef.value?.validateField('content').catch(() => {});
	});
}

function onCreatedNoticeId(id: number) {
	if (!editingId.value && id > 0) {
		editingId.value = id;
		autoCreatedDraftId.value = id;
	}
}

const router = useRouter();
const route = useRoute();

const statusTab = ref<'draft' | 'published' | 'revoked' | 'archived'>('draft');
const bulkBusy = ref(false),
	bulkReport = ref('');
const selectedIds = ref<number[]>([]);
const filters = reactive({
	title: '',
	publishRange: [] as string[],
	createRange: [] as string[],
});
function queryFilters() {
	const [publishStart, publishEnd] = filters.publishRange;
	const [createStart, createEnd] = filters.createRange;
	return {
		status: statusTab.value,
		title: filters.title.trim() || undefined,
		publish_at_start: publishStart || undefined,
		publish_at_end: publishEnd || undefined,
		create_datetime_start: createStart || undefined,
		create_datetime_end: createEnd || undefined,
	};
}
const noticeList = usePagedList<any, ReturnType<typeof queryFilters>>({
	initialFilters: queryFilters(),
	pageSize: 10,
	onRequest: () => {
		selectedIds.value = [];
	},
	fetch: async (query) => {
		const result = await api.noticeGetList(query);
		return { rows: result.data, total: result.total };
	},
});
const { rows, page, pageSize: limit, total, loading, failed: listError } = noticeList;
const hasFilters = computed(() => {
	const f = noticeList.applied.value;
	return !!(f.title || f.publish_at_start || f.create_datetime_start);
});
const filtersPending = computed(() => JSON.stringify(queryFilters()) !== JSON.stringify(noticeList.applied.value));

type StatusTab = 'draft' | 'published' | 'revoked' | 'archived';
type QueryFilters = typeof filters;

const drawerVisible = ref(false);
const editingId = ref<number | null>(null);
/** 由编辑器上传图片自动创建的草稿 ID（用户取消时需清理） */
const autoCreatedDraftId = ref<number | null>(null);
const drawerTitle = computed(() => (editingId.value ? '编辑通知' : '新建通知'));
const saving = ref(false);
const uploading = ref(false);
const formRef = ref<FormInstance>();

const form = reactive({
	title: '',
	content: '',
	notice_type: 'normal',
	scope_type: 0,
	target_user: [] as number[],
	target_role: [] as number[],
	target_dept: [] as number[],
	category: null as number | null,
	is_top: false,
	attachments: [] as any[],
});

const rules: FormRules = {
	title: [{ required: true, message: '请输入标题', trigger: 'blur' }],
	content: [
		{
			validator: (_rule, value, callback) => {
				if (isRichContentEmpty(value)) {
					callback(new Error('请输入通知内容'));
				} else {
					callback();
				}
			},
			trigger: 'change',
		},
	],
};

const roleOptions = ref<any[]>([]);
const deptFlat = ref<{ label: string; value: number }[]>([]);
const deptTreeData = ref<any[]>([]);
const categoryOptions = ref<any[]>([]);
const roleOptionsLoading = ref(false);

const statsVisible = ref(false);
const stats = ref<{ total: number; read: number; unread: number } | null>(null);

const rePushVisible = ref(false);
const rePushLoading = ref(false);
const rePushId = ref<number | null>(null);
const rePushForm = reactive({
	scope_type: 0,
	target_user: [] as number[],
	target_role: [] as number[],
	target_dept: [] as number[],
});

function statusLabel(s: string) {
	const m: Record<string, string> = {
		draft: '草稿',
		published: '已发布',
		revoked: '已撤回',
		archived: '已归档',
	};
	return m[s] || s;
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

async function searchRoleOptions(keyword = '') {
	roleOptionsLoading.value = true;
	try {
		const res: any = await request({
			url: '/api/system/role/all_role/',
			method: 'get',
		});
		const all = res.data || [];
		const kw = keyword?.trim().toLowerCase();
		roleOptions.value = kw ? all.filter((r: any) => r.name?.toLowerCase().includes(kw) || r.key?.toLowerCase().includes(kw)) : all;
	} finally {
		roleOptionsLoading.value = false;
	}
}

function filterDeptTree(value: string, data: any) {
	if (!value) return true;
	return String(data.name || '').includes(value);
}

async function loadMetaOptions() {
	const [depts, cats] = await Promise.all([GetDept({}), api.categoryGetList({ page: 1, limit: 200 } as any)]);
	deptFlat.value = flattenDeptTree(depts.data || []);
	deptTreeData.value = depts.data || [];
	categoryOptions.value = cats.data || [];
	await searchRoleOptions('');
}

function fetchList() {
	return noticeList.reload();
}

function onSearch() {
	void noticeList.search(queryFilters());
}

function onResetSearch() {
	filters.title = '';
	filters.publishRange = [];
	filters.createRange = [];
	onSearch();
}

function onSel(sel: any[]) {
	selectedIds.value = loading.value ? [] : sel.map((r) => r.id);
}

function onStatusTabUpdate(value: StatusTab) {
	statusTab.value = value;
}

function onFiltersUpdate(value: QueryFilters) {
	filters.title = value.title || '';
	filters.publishRange = value.publishRange || [];
	filters.createRange = value.createRange || [];
}

async function resetForm() {
	const draftToClean = autoCreatedDraftId.value;
	editingId.value = null;
	autoCreatedDraftId.value = null;
	form.title = '';
	form.content = '';
	form.notice_type = 'normal';
	form.scope_type = 0;
	form.target_user = [];
	form.target_role = [];
	form.target_dept = [];
	form.category = null;
	form.is_top = false;
	form.attachments = [];
	formRef.value?.clearValidate();
	if (draftToClean) {
		try {
			await api.noticeDelete(draftToClean);
		} catch {
			/* 清理失败不影响用户操作 */
		}
		fetchList();
	}
}

function onScopeChange() {
	const scope = form.scope_type;
	if (scope !== 0 && scope !== 4) form.target_user = [];
	if (scope !== 1) form.target_role = [];
	if (scope !== 2 && scope !== 4) form.target_dept = [];
}

function openDetail(row: any) {
	router
		.push({
			name: NOTICE_MANAGE_DETAIL_NAME,
			params: { noticeId: String(row.id) },
			query: { from: encodeURIComponent(route.fullPath) },
		})
		.catch(() => {});
}

/** 点击行打开详情（与收件箱一致）；勾选列不触发；操作列已 @click.stop */
function onRowClick(row: any, column: any, event?: MouseEvent) {
	if (column?.type === 'selection') return;
	const t = event?.target as HTMLElement | undefined;
	if (t?.closest('.el-checkbox')) return;
	openDetail(row);
}

async function openCreate() {
	resetForm();
	await loadMetaOptions();
	drawerVisible.value = true;
}

async function openEdit(row: any) {
	await loadMetaOptions();
	const res: any = await api.noticeGetDetail(row.id);
	const d = res.data;
	editingId.value = d.id;
	form.title = d.title;
	form.content = d.content || '';
	form.notice_type = d.notice_type || 'normal';
	form.scope_type = d.scope_type ?? 0;
	form.target_user = d.target_user || [];
	form.target_role = d.target_role || [];
	form.target_dept = d.target_dept || [];
	form.category = d.category ?? null;
	form.is_top = !!d.is_top;
	form.attachments = (d.attachments || []).map((a: any) => ({
		id: a.id,
		file_name: a.file_name,
		file_url: a.file_url,
		file_size: a.file_size,
		mime_type: a.mime_type,
		sort: a.sort,
	}));
	drawerVisible.value = true;
}

function buildPayload() {
	const scope = form.scope_type;
	const payload: any = {
		title: form.title,
		content: form.content,
		notice_type: form.notice_type,
		scope_type: scope,
		is_top: form.is_top,
		category: form.category,
		target_user: scope === 0 || scope === 4 ? form.target_user : [],
		target_role: scope === 1 ? form.target_role : [],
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
	return payload;
}

async function onUploadAtt(opt: UploadRequestOptions) {
	uploading.value = true;
	try {
		const fd = new FormData();
		fd.append('file', opt.file);
		if (editingId.value) fd.append('notice_id', String(editingId.value));
		const res: any = await api.noticeUploadAttachment(fd);
		const d = res?.data;
		if (!editingId.value && d?.notice_id) {
			editingId.value = d.notice_id;
			autoCreatedDraftId.value = d.notice_id;
		}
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

async function submitForm() {
	await formRef.value?.validate();
	saving.value = true;
	try {
		const payload = buildPayload();
		if (editingId.value) {
			await api.noticeUpdate({ ...payload, id: editingId.value });
			ElMessage.success('保存成功');
		} else {
			await api.noticeCreate(payload);
			ElMessage.success('已创建草稿');
		}
		autoCreatedDraftId.value = null;
		drawerVisible.value = false;
		await fetchList();
	} finally {
		saving.value = false;
	}
}

async function onPublish(row: any) {
	const msg = '确定发布该通知？';
	await ElMessageBox.confirm(msg, '确认发布', { type: 'warning' });
	await api.noticePublish(row.id);
	ElMessage.success('发布成功');
	await fetchList();
}

async function batchPublish() {
	if (bulkBusy.value || loading.value) return;
	const eligibleIds = selectedIds.value.filter((id) => {
		const row = rows.value.find((r) => r.id === id);
		return row && (row.status === 'draft' || row.status === 'revoked');
	});
	if (!eligibleIds.length) {
		ElMessage.warning('仅草稿或已撤回状态的通知可批量发布');
		return;
	}
	const skipped = selectedIds.value.length - eligibleIds.length;
	bulkBusy.value = true;
	try {
		await ElMessageBox.confirm(
			`确定批量发布当前页选中的 ${eligibleIds.length} 条通知？${skipped ? `（已跳过 ${skipped} 条非草稿/非撤回）` : ''}`,
			'确认批量发布',
			{ type: 'warning' }
		);
		const res = await api.noticeBatchPublish(eligibleIds);
		const published: number[] = res.data?.published || [];
		const failed: Array<{ id: number; reason?: string }> = res.data?.failed || [];
		const acknowledged = new Set([...published, ...failed.map((item) => item.id)]);
		const missing = eligibleIds.filter((id) => !acknowledged.has(id));
		bulkReport.value =
			failed.length || missing.length
				? `上次批量发布：成功 ${published.length} 条；失败 ${failed.length} 条；未确认 ${missing.length} 条。` +
				  failed.map((item) => `ID ${item.id}：${String(item.reason || '发布失败').slice(0, 160)}`).join('；') +
				  (missing.length ? ` 未确认 ID：${missing.join('、')}，请刷新核查状态后重试。` : '')
				: '';
		if (bulkReport.value) ElMessage.warning('部分通知未发布，请查看列表上方结果');
		else ElMessage.success('批量发布成功');
		await fetchList();
	} catch {
		/* 取消保留选择，接口错误由请求层提示。 */
	} finally {
		bulkBusy.value = false;
	}
}

async function onRevoke(row: any) {
	await ElMessageBox.confirm('撤回后接收方将不再看到该通知（紧急通知会推送撤回消息）。确定？', '确认', {
		type: 'warning',
	});
	await api.noticeRevoke(row.id);
	ElMessage.success('已撤回');
	await fetchList();
}

async function onArchive(row: any) {
	await ElMessageBox.confirm('确定归档？', '确认', { type: 'warning' });
	await api.noticeArchive(row.id);
	ElMessage.success('已归档');
	await fetchList();
}

function onRePushScopeChange() {
	const scope = rePushForm.scope_type;
	if (scope !== 0 && scope !== 4) rePushForm.target_user = [];
	if (scope !== 1) rePushForm.target_role = [];
	if (scope !== 2 && scope !== 4) rePushForm.target_dept = [];
}

function resetRePushForm() {
	rePushId.value = null;
	rePushForm.scope_type = 0;
	rePushForm.target_user = [];
	rePushForm.target_role = [];
	rePushForm.target_dept = [];
}

async function onRePush(row: any) {
	await loadMetaOptions();
	const res: any = await api.noticeGetDetail(row.id);
	const d = res.data;
	rePushId.value = d.id;
	rePushForm.scope_type = d.scope_type ?? 0;
	rePushForm.target_user = d.target_user || [];
	rePushForm.target_role = d.target_role || [];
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
	if (scope === 1 && !rePushForm.target_role.length) {
		ElMessage.warning('按角色模式下至少选择一个目标角色');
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
		await api.noticeRePush(rePushId.value, {
			scope_type: scope,
			target_user: scope === 0 || scope === 4 ? rePushForm.target_user : [],
			target_role: scope === 1 ? rePushForm.target_role : [],
			target_dept: scope === 2 || scope === 4 ? rePushForm.target_dept : [],
		});
		ElMessage.success('补推成功');
		rePushVisible.value = false;
		await fetchList();
	} finally {
		rePushLoading.value = false;
	}
}

async function onDelete(row: any) {
	await ElMessageBox.confirm('确定删除？', '确认', { type: 'warning' });
	await api.noticeDelete(row.id);
	ElMessage.success('删除成功');
	await fetchList();
}

async function batchDel() {
	if (bulkBusy.value || loading.value || !selectedIds.value.length) return;
	// 固定用户确认的 ID，避免等待确认时列表刷新导致删除目标变化。
	const ids = [...selectedIds.value];
	bulkBusy.value = true;
	try {
		await ElMessageBox.confirm(`确定删除当前页选中的 ${ids.length} 条？`, '确认', { type: 'warning' });
		await api.noticeBatchDelete(ids);
		ElMessage.success('删除成功');
		await fetchList();
	} catch {
		/* 取消保留选择，接口错误由请求层提示。 */
	} finally {
		bulkBusy.value = false;
	}
}

async function openStats(row: any) {
	const res: any = await api.noticeReadStats(row.id);
	stats.value = res.data;
	statsVisible.value = true;
}

onMounted(() => {
	fetchList();
});

// 菜单开启 keep-alive 时，从其他页返回不会再次 onMounted，需激活时刷新列表
let returning = false;
onDeactivated(() => {
	returning = true;
});
onActivated(() => {
	if (returning) {
		returning = false;
		void fetchList();
	}
});

// tab-click 会在 v-model 更新之前触发，导致仍按「上一个标签」的 status 请求（已发布空、已撤回却显示已发布）
watch(statusTab, () => {
	onSearch();
});
</script>

<style scoped lang="scss">
.att-edit-list {
	list-style: none;
	padding: 0;
	margin: 8px 0 0;
	li {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 8px;
		padding: 4px 0;
		font-size: 13px;
	}
}
.notice-form {
	padding-right: 16px;
}
.notice-content-form-item :deep(.notice-wang5-editor) {
	width: 100%;
}
</style>
