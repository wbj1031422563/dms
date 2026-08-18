<template>
	<fs-page>
		<BulletinManageQueryPanel
			:status-tab="statusTab"
			:filters="filters"
			:selected-count="selectedIds.length"
			:category-options="categoryOptions"
			@update:status-tab="onStatusTabUpdate"
			@update:filters="onFiltersUpdate"
			@create="openCreate"
			@batch-delete="batchDel"
			@refresh="onToolbarRefresh"
			@search="onSearch"
			@reset="onResetSearch"
		/>

		<BulletinManageTable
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
			<el-form ref="formRef" :model="form" :rules="rules" label-width="110px" class="bulletin-form">
				<el-form-item label="标题" prop="title">
					<el-input v-model="form.title" maxlength="200" show-word-limit placeholder="标题" />
				</el-form-item>
				<el-form-item label="摘要">
					<el-input v-model="form.summary" type="textarea" :rows="2" maxlength="500" show-word-limit placeholder="一行摘要" />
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
							建议宽度 1280～1920 像素、横构图。首页栏为扁宽区域，封面会裁切铺满（上下或两侧可能略裁），重要信息请居中、远离边缘。
						</el-text>
						<div v-if="form.cover" class="cover-preview-wrap">
							<el-image :src="coverPreviewSrc" fit="cover" class="cover-thumb" :preview-src-list="[coverPreviewSrc]" />
							<el-button text type="danger" size="small" @click="clearCover">移除</el-button>
						</div>
						<el-text v-else type="info" size="small" class="cover-hint">用于首页跑马灯等；本地上传即可，无需填写图片网址</el-text>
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
				<el-form-item label="接收范围" prop="scope_type">
					<el-select v-model="form.scope_type" style="width: 100%" @change="onScopeChange">
						<el-option :value="0" label="指定用户" />
						<el-option :value="1" label="按部门" />
						<el-option :value="2" label="全员" />
						<el-option :value="3" label="指定用户+部门" />
					</el-select>
				</el-form-item>
				<el-form-item
					v-if="form.scope_type === 0 || form.scope_type === 3"
					label="目标用户"
					prop="target_user"
				>
					<OrgUserPicker v-model="form.target_user" />
				</el-form-item>
				<el-form-item
					v-if="form.scope_type === 1 || form.scope_type === 3"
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
				<el-form-item label="正文" prop="content" class="bulletin-content-form-item">
					<BulletinWangEditor5
						:get-html="form.content"
						:bulletin-id="editingId"
						height="420px"
						placeholder="正文、外链或封面图至少填一项即可发布"
						@update:getHtml="onEditorHtml"
						@createdBulletinId="onCreatedBulletinId"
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
	</fs-page>
</template>

<script lang="ts" setup name="bulletinManage">
import { computed, onActivated, onMounted, reactive, ref, watch, nextTick } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage, ElMessageBox, type FormInstance, type FormRules, type UploadRequestOptions } from 'element-plus';
import { getMediaURL } from '/@/utils/baseUrl';
import * as api from '/@/views/inform_bulletin/api';
import { getAllDeptList } from '/@/views/system/dept/api';
import { bulletinManageDetailPath } from '/@/views/inform_bulletin/routes';
import BulletinWangEditor5 from '/@/views/inform_bulletin/components/BulletinWangEditor5.vue';
import '/@/views/inform_notic/styles/wang-editor-drawer.scss';
import { displayBulletinManageStatus } from '/@/views/inform_bulletin/bulletinStatusDisplay';
import BulletinManageQueryPanel from './components/BulletinManageQueryPanel.vue';
import BulletinManageTable from './components/BulletinManageTable.vue';
import OrgUserPicker from '/@/components/OrgUserPicker/index.vue';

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

function onEditorHtml(val: string) {
	form.content = val;
	nextTick(() => {
		formRef.value?.validateField('content').catch(() => {});
	});
}

function onCreatedBulletinId(id: number) {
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
			fd.append('bulletin_id', String(editingId.value));
		}
		const res: any = await api.bulletinAdminUploadCover(fd);
		const createdBid = Number(res?.data?.bulletin_id || 0);
		if (!editingId.value && createdBid > 0) {
			editingId.value = createdBid;
			autoCreatedDraftId.value = createdBid;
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
const drawerTitle = computed(() => (editingId.value ? '编辑宣传' : '新建宣传'));
const saving = ref(false);
const formRef = ref<FormInstance>();
const deptOptions = ref<any[]>([]);
const deptTreeData = ref<any[]>([]);

interface DeptNode {
	id: number;
	name: string;
	parent?: number | null;
	children?: DeptNode[];
}

function buildDeptTree(flatList: any[]): DeptNode[] {
	const map = new Map<number, DeptNode>();
	const roots: DeptNode[] = [];
	flatList.forEach((item) => {
		map.set(item.id, { id: item.id, name: item.name, parent: item.parent, children: [] });
	});
	map.forEach((node) => {
		if (node.parent && map.has(node.parent)) {
			map.get(node.parent)!.children!.push(node);
		} else {
			roots.push(node);
		}
	});
	return roots;
}

function filterDeptTree(value: string, data: DeptNode) {
	if (!value) return true;
	return data.name.includes(value);
}

async function loadDeptTree() {
	try {
		const res: any = await getAllDeptList();
		const list = res?.data || [];
		deptTreeData.value = buildDeptTree(list);
	} catch {
		deptTreeData.value = [];
	}
}

function onScopeChange() {
	if (form.scope_type === 0) form.target_dept = [];
	else if (form.scope_type === 1) form.target_user = [];
	else if (form.scope_type === 2) {
		form.target_user = [];
		form.target_dept = [];
	}
}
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
	attachments: [] as any[],
	scope_type: 2 as number,
	target_user: [] as number[],
	target_dept: [] as number[],
});

/** 与 form.cover（存储键）对应的可访问 URL，来自详情 cover_url 或上传接口 url */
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
	return displayBulletinManageStatus(row, statusLabel);
}

async function loadCategoryOptions() {
	const res: any = await api.bulletinCategoryGetList({ page: 1, limit: 200 });
	categoryOptions.value = res.data || [];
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
		const res: any = await api.bulletinAdminGetList(q);
		rows.value = res.data || [];
		total.value = res.total ?? 0;
	} finally {
		loading.value = false;
	}
}

/** 列表与查询区分类下拉一并刷新（分类原仅在打开编辑抽屉时加载，导致下拉为空） */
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
	form.attachments = [];
	form.scope_type = 2;
	form.target_user = [];
	form.target_dept = [];
	formRef.value?.clearValidate();
	if (draftToClean) {
		try {
			await api.bulletinAdminDelete(draftToClean);
		} catch {
			/* ignore */
		}
		fetchList();
	}
}

function openDetail(row: any) {
	router
		.push({
			path: bulletinManageDetailPath(row.id),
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
	await loadCategoryOptions();
	drawerVisible.value = true;
}

async function openEdit(row: any) {
	await loadCategoryOptions();
	const res: any = await api.bulletinAdminGetDetail(row.id);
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
	form.attachments = (d.attachments || []).map((a: any) => ({
		id: a.id,
		file_name: a.file_name,
		file_url: a.file_url,
		file_size: a.file_size,
		mime_type: a.mime_type,
		sort: a.sort,
	}));
	form.scope_type = d.scope_type ?? 2;
	form.target_user = (d.target_user || []).map((id: any) => Number(id));
	form.target_dept = (d.target_dept || []).map((id: any) => Number(id));
	drawerVisible.value = true;
}

function buildPayload() {
	return {
		title: form.title,
		summary: form.summary,
		content: form.content,
		cover: (form.cover || '').trim(),
		link_url: (form.link_url || '').trim(),
		category: form.category,
		weight: form.weight,
		show_on_home: form.show_on_home,
		scope_type: form.scope_type,
		target_user: form.target_user,
		target_dept: form.target_dept,
		expire_at: form.expire_at || null,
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
		if (editingId.value) fd.append('bulletin_id', String(editingId.value));
		const res: any = await api.bulletinAdminUploadAttachment(fd);
		const d = res?.data;
		if (!editingId.value && d?.bulletin_id) {
			editingId.value = d.bulletin_id;
			autoCreatedDraftId.value = d.bulletin_id;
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
			await api.bulletinAdminUpdate({ ...payload, id: editingId.value });
			ElMessage.success('保存成功');
		} else {
			await api.bulletinAdminCreate(payload);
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
	await ElMessageBox.confirm('确定发布该条宣传？', '确认', { type: 'warning' });
	await api.bulletinAdminPublish(row.id);
	ElMessage.success('发布成功');
	await fetchList();
}

async function onOffline(row: any) {
	await ElMessageBox.confirm('下架后首页与列表将不再展示。确定？', '确认', { type: 'warning' });
	await api.bulletinAdminOffline(row.id);
	ElMessage.success('已下架');
	await fetchList();
}

async function onArchive(row: any) {
	await ElMessageBox.confirm('确定归档？', '确认', { type: 'warning' });
	await api.bulletinAdminArchive(row.id);
	ElMessage.success('已归档');
	await fetchList();
}

async function onDelete(row: any) {
	await ElMessageBox.confirm('确定删除？', '确认', { type: 'warning' });
	await api.bulletinAdminDelete(row.id);
	ElMessage.success('删除成功');
	await fetchList();
}

async function batchDel() {
	await ElMessageBox.confirm(`确定删除选中的 ${selectedIds.value.length} 条？`, '确认', { type: 'warning' });
	await api.bulletinAdminBatchDelete(selectedIds.value);
	ElMessage.success('删除成功');
	selectedIds.value = [];
	await fetchList();
}

onMounted(() => {
	void Promise.all([loadCategoryOptions(), fetchList(), loadDeptTree()]);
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
.bulletin-form {
	padding-right: 16px;
}
.bulletin-content-form-item :deep(.bulletin-wang5-editor) {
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
