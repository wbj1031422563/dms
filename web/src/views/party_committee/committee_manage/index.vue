<template>
	<fs-page>
		<PartyCommitteeManageQueryPanel
			:status-tab="statusTab"
			:filters="filters"
			:selected-count="selectedIds.length"
			:category-options="categoryOptions"
			@update:status-tab="onStatusTabUpdate"
			@update:filters="onFiltersUpdate"
		@create="openCreate"
		@batch-publish="batchPublish"
		@batch-delete="batchDel"
		@refresh="onToolbarRefresh"
			@search="onSearch"
			@reset="onResetSearch"
		/>

		<PartyCommitteeManageTable
			:loading="loading"
			:rows="rows"
			:page="page"
			:limit="limit"
			:total="total"
			:row-status-label="rowStatusLabel"
			@selection-change="onSel"
			@row-click="onRowClick"
		@edit="openEdit"
		@publish="onPublish"
		@re-push="onRePush"
		@offline="onOffline"
			@archive="onArchive"
			@delete="onDelete"
			@update:page="onPageUpdate"
			@update:limit="onLimitUpdate"
		/>

		<el-drawer
			v-model="drawerVisible"
			class="inform-notic-notice-drawer"
			body-class="inform-notic-notice-drawer-body"
			:title="drawerTitle"
			size="50%"
			destroy-on-close
			@closed="resetForm"
		>
			<el-form ref="formRef" :model="form" :rules="rules" label-width="110px" class="party-committee-form">
				<el-form-item label="标题" prop="title">
					<el-input v-model="form.title" maxlength="200" show-word-limit placeholder="标题" />
				</el-form-item>
				<el-form-item label="摘要">
					<el-input v-model="form.summary" type="textarea" :rows="2" maxlength="500" show-word-limit placeholder="一行摘要" />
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
				<el-form-item label="分类">
					<el-select v-model="form.category" clearable placeholder="可选" style="width: 100%">
						<el-option v-for="c in categoryOptions" :key="c.id" :label="c.name" :value="c.id" />
					</el-select>
				</el-form-item>
				<el-form-item label="封面图">
					<div class="cover-uploader-block">
						<el-upload :show-file-list="false" accept="image/*" :http-request="onCoverHttpRequest" :disabled="coverUploading">
							<el-button type="primary" plain :loading="coverUploading">上传图片</el-button>
						</el-upload>
						<el-text type="danger" size="small" class="cover-size-tip">
							建议宽度 1280～1920 像素、横构图。首页党委区为扁宽区域，封面会裁切铺满，重要信息请居中。
						</el-text>
						<div v-if="form.cover" class="cover-preview-wrap">
							<el-image :src="coverPreviewSrc" fit="cover" class="cover-thumb" :preview-src-list="[coverPreviewSrc]" />
							<el-button text type="danger" size="small" @click="clearCover">移除</el-button>
						</div>
						<el-text v-else type="info" size="small" class="cover-hint">用于首页党委宣传区；本地上传即可</el-text>
					</div>
				</el-form-item>
				<el-form-item label="外链">
					<el-input v-model="form.link_url" maxlength="1024" placeholder="可选，https:// 开头" />
				</el-form-item>
				<el-form-item label="权重">
					<el-input-number v-model="form.weight" :min="0" :max="999999" />
				</el-form-item>
				<el-form-item label="首页展示">
					<el-switch v-model="form.show_on_home" />
				</el-form-item>
				<el-form-item label="过期时间">
					<el-date-picker
						v-model="form.expire_at"
						type="datetime"
						value-format="YYYY-MM-DD HH:mm:ss"
						placeholder="留空表示不过期"
						style="width: 100%"
						clearable
					/>
				</el-form-item>
				<el-form-item label="正文" prop="content" class="party-committee-content-form-item">
					<PartyCommitteeWangEditor5
						:get-html="form.content"
						:item-id="editingId"
						height="420px"
						placeholder="正文、外链或封面图至少填一项即可发布"
						@update:getHtml="onEditorHtml"
						@createdItemId="onCreatedItemId"
					/>
				</el-form-item>
				<el-form-item label="附件">
					<el-upload :show-file-list="false" :http-request="onUploadAtt">
						<el-button type="primary" plain :loading="attUploading">上传附件</el-button>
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

		<el-dialog
			v-model="rePushVisible"
			title="补推党委宣传"
			width="680px"
			destroy-on-close
			@closed="resetRePushForm"
		>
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
				<el-form-item
					v-if="rePushForm.scope_type === 0 || rePushForm.scope_type === 4"
					label="目标用户"
				>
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

<script lang="ts" setup name="partyCommitteeManage">
import { computed, onActivated, onMounted, reactive, ref, watch, nextTick } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage, ElMessageBox, type FormInstance, type FormRules, type UploadRequestOptions } from 'element-plus';
import { getMediaURL } from '/@/utils/baseUrl';
import { request } from '/@/utils/service';
import * as api from '/@/views/party_committee/api';
import { partyCommitteeManageDetailPath } from '/@/views/party_committee/routes';
import PartyCommitteeWangEditor5 from '/@/views/party_committee/components/PartyCommitteeWangEditor5.vue';
import OrgUserPicker from '/@/components/OrgUserPicker/index.vue';
import { GetDept } from '/@/views/system/user/api';
import '/@/views/inform_notic/styles/wang-editor-drawer.scss';
import { displayPartyCommitteeManageStatus } from '/@/views/party_committee/partyCommitteeStatusDisplay';
import PartyCommitteeManageQueryPanel from './components/PartyCommitteeManageQueryPanel.vue';
import PartyCommitteeManageTable from './components/PartyCommitteeManageTable.vue';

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

function hasReadableBody(): boolean {
	if ((form.link_url || '').trim()) return true;
	if ((form.cover || '').trim()) return true;
	return !isRichContentEmpty(form.content);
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

async function searchRoleOptions(keyword = '') {
	roleOptionsLoading.value = true;
	try {
		const res: any = await request({
			url: '/api/system/role/all_role/',
			method: 'get',
		});
		const all = res.data || [];
		const kw = keyword?.trim().toLowerCase();
		roleOptions.value = kw
			? all.filter(
					(r: any) =>
						r.name?.toLowerCase().includes(kw) || r.key?.toLowerCase().includes(kw)
				)
			: all;
	} finally {
		roleOptionsLoading.value = false;
	}
}

function onEditorHtml(val: string) {
	form.content = val;
	nextTick(() => {
		formRef.value?.validateField('content').catch(() => {});
	});
}

function onCreatedItemId(id: number) {
	if (!editingId.value && id > 0) {
		editingId.value = id;
		autoCreatedDraftId.value = id;
	}
}

async function onCoverHttpRequest(options: UploadRequestOptions) {
	const rawFile = options.file as File;
	if (!rawFile) {
		options.onError?.(new Error('no file') as any);
		return;
	}
	coverUploading.value = true;
	try {
		const fd = new FormData();
		fd.append('file', rawFile);
		if (editingId.value) {
			fd.append('item_id', String(editingId.value));
		}
		const res: any = await api.partyCommitteeAdminUploadCover(fd);
		const createdId = Number(res?.data?.item_id || 0);
		if (!editingId.value && createdId > 0) {
			editingId.value = createdId;
			autoCreatedDraftId.value = createdId;
		}
		const fileUrl = String(res?.data?.file_url ?? '').trim();
		const displayUrl = String(res?.data?.url ?? '').trim();
		if (!fileUrl) {
			ElMessage.error('上传失败：未返回存储路径');
			options.onError?.(new Error('no file_url') as any);
			return;
		}
		form.cover = fileUrl;
		coverDisplaySrc.value = displayUrl || fileUrl;
		ElMessage.success('封面已上传，保存后生效');
		options.onSuccess?.(res);
		await nextTick();
		formRef.value?.validateField('content').catch(() => {});
	} catch {
		ElMessage.error('封面上传失败');
		options.onError?.(new Error('upload fail') as any);
	} finally {
		coverUploading.value = false;
	}
}

const router = useRouter();
const route = useRoute();

const statusTab = ref<'draft' | 'published' | 'offline' | 'archived'>('draft');
const loading = ref(false);
const rows = ref<any[]>([]);
const page = ref(1);
const limit = ref(10);
const total = ref(0);
const selectedIds = ref<number[]>([]);
const filters = reactive({
	title: '',
	categoryId: '' as number | '' | null,
	lifecycle: 'all' as 'all' | 'active' | 'expired',
	publishRange: [] as string[],
	createRange: [] as string[],
});

const drawerVisible = ref(false);
const editingId = ref<number | null>(null);
const autoCreatedDraftId = ref<number | null>(null);
const drawerTitle = computed(() => (editingId.value ? '编辑党委宣传' : '新建党委宣传'));
const saving = ref(false);
const formRef = ref<FormInstance>();
const coverUploading = ref(false);
const attUploading = ref(false);

const form = reactive({
	title: '',
	summary: '',
	content: '',
	cover: '',
	link_url: '',
	category: null as number | null,
	weight: 0,
	show_on_home: true,
	expire_at: null as string | null,
	scope_type: 3,
	target_user: [] as number[],
	target_dept: [] as number[],
	target_role: [] as number[],
	attachments: [] as any[],
});

const roleOptions = ref<any[]>([]);
const deptFlat = ref<{ label: string; value: number }[]>([]);
const deptTreeData = ref<any[]>([]);
const roleOptionsLoading = ref(false);

const coverDisplaySrc = ref('');
const coverPreviewSrc = computed(() => {
	const d = (coverDisplaySrc.value || '').trim();
	if (d) return getMediaURL(d);
	const c = (form.cover || '').trim();
	if (!c) return '';
	return getMediaURL(c);
});

function clearCover() {
	form.cover = '';
	coverDisplaySrc.value = '';
}

const rules: FormRules = {
	title: [{ required: true, message: '请输入标题', trigger: 'blur' }],
	content: [
		{
			validator: (_rule, _value, callback) => {
				if (!hasReadableBody()) {
					callback(new Error('请填写正文、外链或上传封面图至少一项'));
				} else {
					callback();
				}
			},
			trigger: 'change',
		},
	],
};

const categoryOptions = ref<{ id: number; name: string }[]>([]);

const rePushVisible = ref(false);
const rePushLoading = ref(false);
const rePushId = ref<number | null>(null);
const rePushForm = reactive({
	scope_type: 3,
	target_user: [] as number[],
	target_dept: [] as number[],
	target_role: [] as number[],
});

function statusLabel(s: string) {
	const m: Record<string, string> = {
		draft: '草稿',
		published: '已发布',
		offline: '已下架',
		archived: '已归档',
	};
	return m[s] || s;
}

function rowStatusLabel(row: any) {
	return displayPartyCommitteeManageStatus(row, statusLabel);
}

async function loadCategoryOptions() {
	const res: any = await api.partyCommitteeCategoryGetList({ page: 1, limit: 200 });
	categoryOptions.value = res.data || [];
}

async function loadMetaOptions() {
	const [depts, cats] = await Promise.all([GetDept({}), api.partyCommitteeCategoryGetList({ page: 1, limit: 200 })]);
	deptFlat.value = flattenDeptTree(depts.data || []);
	deptTreeData.value = depts.data || [];
	categoryOptions.value = cats.data || [];
	await searchRoleOptions('');
}

async function fetchList() {
	loading.value = true;
	try {
		const [publishStart, publishEnd] = filters.publishRange || [];
		const [createStart, createEnd] = filters.createRange || [];
		const q: Record<string, any> = {
			page: page.value,
			limit: limit.value,
			status: statusTab.value,
			title: filters.title?.trim() || undefined,
			publish_at_start: publishStart || undefined,
			publish_at_end: publishEnd || undefined,
			create_datetime_start: createStart || undefined,
			create_datetime_end: createEnd || undefined,
		};
		if (statusTab.value === 'published' && filters.lifecycle !== 'all') {
			q.lifecycle = filters.lifecycle;
		}
		if (filters.categoryId !== '' && filters.categoryId != null) {
			q.category = filters.categoryId;
		}
		const res: any = await api.partyCommitteeAdminGetList(q);
		rows.value = res.data || [];
		total.value = res.total ?? 0;
	} finally {
		loading.value = false;
	}
}

async function onToolbarRefresh() {
	await Promise.all([loadCategoryOptions(), fetchList()]);
}

function onSearch() {
	page.value = 1;
	fetchList();
}

function onResetSearch() {
	filters.title = '';
	filters.categoryId = '';
	filters.lifecycle = 'all';
	filters.publishRange = [];
	filters.createRange = [];
	page.value = 1;
	fetchList();
}

function onSel(sel: any[]) {
	selectedIds.value = sel.map((r) => r.id);
}

function onStatusTabUpdate(value: typeof statusTab.value) {
	statusTab.value = value;
	if (value !== 'published') {
		filters.lifecycle = 'all';
	}
}

function onFiltersUpdate(value: {
	title: string;
	categoryId: number | '' | null;
	lifecycle: 'all' | 'active' | 'expired';
	publishRange: string[];
	createRange: string[];
}) {
	filters.title = value.title || '';
	filters.categoryId = value.categoryId === undefined ? '' : value.categoryId;
	filters.lifecycle = value.lifecycle || 'all';
	filters.publishRange = value.publishRange || [];
	filters.createRange = value.createRange || [];
}

function onPageUpdate(value: number) {
	page.value = value;
	fetchList();
}

function onLimitUpdate(value: number) {
	limit.value = value;
	fetchList();
}

async function resetForm(): Promise<void> {
	const draftToClean = autoCreatedDraftId.value;
	editingId.value = null;
	autoCreatedDraftId.value = null;
	form.title = '';
	form.summary = '';
	form.content = '';
	form.cover = '';
	coverDisplaySrc.value = '';
	form.link_url = '';
	form.category = null;
	form.weight = 0;
	form.show_on_home = true;
	form.expire_at = null;
	form.scope_type = 3;
	form.target_user = [];
	form.target_dept = [];
	form.target_role = [];
	form.attachments = [];
	formRef.value?.clearValidate();
	if (draftToClean) {
		try {
			await api.partyCommitteeAdminDelete(draftToClean);
		} catch {
			/* ignore */
		}
		fetchList();
	}
}

function openDetail(row: any) {
	router
		.push({
			path: partyCommitteeManageDetailPath(row.id),
			query: { from: encodeURIComponent(route.fullPath) },
		})
		.catch(() => {});
}

function onRowClick(row: any, column: any, event?: MouseEvent) {
	if (column?.type === 'selection') return;
	const t = event?.target as HTMLElement | undefined;
	if (t?.closest('.el-checkbox')) return;
	openDetail(row);
}

async function openCreate() {
	await resetForm();
	await loadMetaOptions();
	drawerVisible.value = true;
}

async function openEdit(row: any) {
	await loadMetaOptions();
	const res: any = await api.partyCommitteeAdminGetDetail(row.id);
	const d = res.data;
	editingId.value = d.id;
	form.title = d.title || '';
	form.summary = d.summary || '';
	form.content = d.content || '';
	form.cover = (d.cover || '').trim();
	coverDisplaySrc.value = String(d.cover_url || '').trim();
	form.link_url = d.link_url || '';
	form.category = d.category ?? null;
	form.weight = d.weight ?? 0;
	form.show_on_home = d.show_on_home !== false;
	form.expire_at = d.expire_at || null;
	form.scope_type = d.scope_type ?? 3;
	form.target_user = d.target_user || [];
	form.target_dept = d.target_dept || [];
	form.target_role = d.target_role || [];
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

function onScopeChange() {
	const scope = form.scope_type;
	if (scope !== 0 && scope !== 4) form.target_user = [];
	if (scope !== 1) form.target_role = [];
	if (scope !== 2 && scope !== 4) form.target_dept = [];
}

function buildPayload() {
	const scope = form.scope_type;
	return {
		title: form.title,
		summary: form.summary,
		content: form.content,
		cover: (form.cover || '').trim(),
		link_url: (form.link_url || '').trim(),
		category: form.category,
		weight: form.weight,
		show_on_home: form.show_on_home,
		expire_at: form.expire_at || null,
		scope_type: scope,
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
}

async function onUploadAtt(opt: UploadRequestOptions) {
	attUploading.value = true;
	try {
		const fd = new FormData();
		fd.append('file', opt.file);
		if (editingId.value) fd.append('item_id', String(editingId.value));
		const res: any = await api.partyCommitteeAdminUploadAttachment(fd);
		const d = res?.data;
		if (!editingId.value && d?.item_id) {
			editingId.value = d.item_id;
			autoCreatedDraftId.value = d.item_id;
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
		attUploading.value = false;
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
			await api.partyCommitteeAdminUpdate({ ...payload, id: editingId.value });
			ElMessage.success('保存成功');
		} else {
			await api.partyCommitteeAdminCreate(payload);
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
	await ElMessageBox.confirm('确定发布该条党委宣传？', '确认', { type: 'warning' });
	await api.partyCommitteeAdminPublish(row.id);
	ElMessage.success('发布成功');
	await fetchList();
}

async function batchPublish() {
	const eligibleIds = selectedIds.value.filter((id) => {
		const row = rows.value.find((r) => r.id === id);
		return row && (row.status === 'draft' || row.status === 'offline');
	});
	if (!eligibleIds.length) {
		ElMessage.warning('仅草稿或已下架状态的党委宣传可批量发布');
		return;
	}
	const skipped = selectedIds.value.length - eligibleIds.length;
	await ElMessageBox.confirm(
		`确定批量发布选中的 ${eligibleIds.length} 条党委宣传？${skipped ? `（已跳过 ${skipped} 条非草稿/非下架）` : ''}`,
		'确认批量发布',
		{ type: 'warning' }
	);
	const res: any = await api.partyCommitteeAdminBatchPublish(eligibleIds);
	const failed = res.data?.failed || [];
	if (failed.length) {
		ElMessage.warning(`成功发布 ${res.data?.published?.length || 0} 条，失败 ${failed.length} 条`);
	} else {
		ElMessage.success('批量发布成功');
	}
	selectedIds.value = [];
	await fetchList();
}

async function onOffline(row: any) {
	await ElMessageBox.confirm('下架后首页与列表将不再展示。确定？', '确认', { type: 'warning' });
	await api.partyCommitteeAdminOffline(row.id);
	ElMessage.success('已下架');
	await fetchList();
}

async function onArchive(row: any) {
	await ElMessageBox.confirm('确定归档？', '确认', { type: 'warning' });
	await api.partyCommitteeAdminArchive(row.id);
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
	rePushForm.scope_type = 3;
	rePushForm.target_user = [];
	rePushForm.target_dept = [];
	rePushForm.target_role = [];
}

async function onRePush(row: any) {
	await loadMetaOptions();
	const res: any = await api.partyCommitteeAdminGetDetail(row.id);
	const d = res.data;
	rePushId.value = d.id;
	rePushForm.scope_type = d.scope_type ?? 3;
	rePushForm.target_user = d.target_user || [];
	rePushForm.target_dept = d.target_dept || [];
	rePushForm.target_role = d.target_role || [];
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
		await api.partyCommitteeAdminRePush(rePushId.value, {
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
	await api.partyCommitteeAdminDelete(row.id);
	ElMessage.success('删除成功');
	await fetchList();
}

async function batchDel() {
	await ElMessageBox.confirm(`确定删除选中的 ${selectedIds.value.length} 条？`, '确认', { type: 'warning' });
	await api.partyCommitteeAdminBatchDelete(selectedIds.value);
	ElMessage.success('删除成功');
	selectedIds.value = [];
	await fetchList();
}

onMounted(() => {
	void Promise.all([loadCategoryOptions(), fetchList()]);
});

onActivated(() => {
	void Promise.all([loadCategoryOptions(), fetchList()]);
});

watch(statusTab, () => {
	page.value = 1;
	fetchList();
});
</script>

<style scoped lang="scss">
.party-committee-form {
	padding-right: 16px;
}
.party-committee-content-form-item :deep(.party-committee-wang5-editor) {
	width: 100%;
	position: relative;
	z-index: 1;
	transform: translateZ(0);
}
.cover-uploader-block {
	display: flex;
	flex-direction: column;
	align-items: flex-start;
	gap: 10px;
	width: 100%;
}
.cover-size-tip {
	display: block;
	line-height: 1.45;
	width: 100%;
}
.cover-hint {
	display: block;
	line-height: 1.45;
}
.cover-preview-wrap {
	display: flex;
	align-items: center;
	gap: 12px;
}
.cover-thumb {
	width: 120px;
	height: 72px;
	border-radius: 8px;
	border: 1px solid var(--el-border-color-lighter);
}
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
</style>
