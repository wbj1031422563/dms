<template>
	<div class="portal-admin">
		<div class="portal-admin__header">
			<div>
				<h3>门户管理中心</h3>
				<p class="portal-admin__hint">改的是全员默认首页模板。员工自己的拖拽存在个人层，互不影响。预览走引擎页，默认登录首页暂仍是旧版。</p>
			</div>
			<div class="portal-admin__header-actions">
				<el-button :icon="Refresh" @click="reload">刷新</el-button>
				<el-button :disabled="!homePage?.id" @click="openRevisions">历史版本</el-button>
				<el-button type="primary" :icon="View" @click="goPreview">预览首页</el-button>
			</div>
		</div>

		<el-tabs v-model="tab" @tab-change="handleTabChange">
			<el-tab-pane label="首页排版" name="layout">
				<div class="portal-admin__toolbar">
					<span class="portal-admin__page-name">{{ homePage?.name || 'home' }}</span>
					<el-tag size="small">{{ layoutModeLabel }}</el-tag>
					<el-button size="small" type="success" plain :icon="Plus" @click="openAdd">添加卡片</el-button>
					<el-button size="small" type="primary" :loading="saving" @click="saveLayout">保存排版</el-button>
				</div>
				<div v-loading="loading" class="portal-admin__columns">
					<div
						v-for="col in editCols"
						:key="col.flag"
						class="portal-admin__column"
						:style="{ width: col.size || 'auto', flex: col.size ? 'none' : '1' }"
					>
						<div class="portal-admin__column-title">{{ slotLabel(col.flag) }}</div>
						<VueDraggable
							v-model="col.items"
							:animation="160"
							group="portal-admin-widgets"
							ghost-class="portal-ghost"
							chosen-class="portal-chosen"
							class="portal-admin__drag-body"
						>
							<div v-for="w in col.items" :key="w.id" class="portal-admin__drag-item">
								<el-icon class="portal-admin__drag-handle"><Rank /></el-icon>
								<div class="portal-admin__drag-info">
									<div class="portal-admin__drag-name">{{ w.title }}</div>
									<div class="portal-admin__drag-meta">{{ typeName(w.widget_type) }}</div>
								</div>
								<el-tag v-if="w.status === 2" size="small" type="info">占位</el-tag>
								<el-tag v-else-if="w.status === 0" size="small" type="warning">下架</el-tag>
								<el-button link type="primary" @click.stop="openEdit(w)">配置</el-button>
							</div>
						</VueDraggable>
						<div v-if="!col.items.length" class="portal-admin__empty">拖到这里</div>
					</div>
				</div>
			</el-tab-pane>

			<el-tab-pane label="卡片实例" name="instances">
				<el-table :data="instances" border v-loading="loading" style="width: 100%">
					<el-table-column prop="title" label="标题" min-width="140" />
					<el-table-column label="类型" min-width="140">
						<template #default="{ row }">{{ row.widget_type_name || typeName(row.widget_type) }}</template>
					</el-table-column>
					<el-table-column label="栏位" width="90">
						<template #default="{ row }">{{ slotLabel(row.slot) }}</template>
					</el-table-column>
					<el-table-column prop="sort" label="排序" width="70" />
					<el-table-column label="可见范围" width="100">
						<template #default="{ row }">{{ scopeLabel(row.scope_type) }}</template>
					</el-table-column>
					<el-table-column label="状态" width="90">
						<template #default="{ row }">{{ statusLabel(row.status) }}</template>
					</el-table-column>
					<el-table-column label="操作" width="180" fixed="right">
						<template #default="{ row }">
							<el-button size="small" @click="openEdit(row)">配置</el-button>
							<el-button size="small" type="danger" @click="removeInstance(row)">删除</el-button>
						</template>
					</el-table-column>
				</el-table>
			</el-tab-pane>

			<el-tab-pane label="组件库" name="types">
				<p class="portal-admin__hint">上架后才能往首页加实例。允许用户添加 = 出现在个人「添加组件」市场。新系统入口先在这里登记类型，再落到卡片。</p>
				<el-table :data="types" border v-loading="loading" style="width: 100%">
					<el-table-column prop="name" label="名称" min-width="140" />
					<el-table-column prop="code" label="标识" min-width="140" />
					<el-table-column label="分类" width="100">
						<template #default="{ row }">{{ categoryLabel(row.category) }}</template>
					</el-table-column>
					<el-table-column prop="description" label="说明" min-width="180" show-overflow-tooltip />
					<el-table-column label="上架" width="90">
						<template #default="{ row }">
							<el-switch :model-value="row.status === 1" @change="(v) => toggleType(row, 'status', v)" />
						</template>
					</el-table-column>
					<el-table-column label="用户可加" width="100">
						<template #default="{ row }">
							<el-switch :model-value="!!row.allow_user_add" @change="(v) => toggleType(row, 'allow_user_add', v)" />
						</template>
					</el-table-column>
					<el-table-column label="内置" width="70">
						<template #default="{ row }">
							<el-tag v-if="row.is_builtin" size="small">是</el-tag>
							<span v-else class="portal-admin__muted">否</span>
						</template>
					</el-table-column>
				</el-table>
			</el-tab-pane>

			<el-tab-pane label="操作审计" name="audit">
				<p class="portal-admin__hint">记录管理员对门户排版、卡片实例和组件类型的变更；布局审计只保存位置摘要，不保存组件密钥或完整配置。</p>
				<el-table :data="auditLogs" border v-loading="auditLoading" style="width: 100%">
					<el-table-column prop="create_datetime" label="时间" min-width="190" />
					<el-table-column prop="creator_name" label="操作人" width="120" />
					<el-table-column label="操作" width="120">
						<template #default="{ row }">{{ auditActionLabel(row.action) }}</template>
					</el-table-column>
					<el-table-column prop="target_type" label="目标类型" width="140" />
					<el-table-column prop="target_id" label="目标标识" width="120" />
					<el-table-column prop="summary" label="摘要" min-width="240" show-overflow-tooltip />
				</el-table>
				<el-empty v-if="!auditLoading && !auditLogs.length" description="暂无操作审计" />
			</el-tab-pane>
		</el-tabs>

		<el-dialog v-model="formVisible" :title="form.id ? '配置卡片' : '添加卡片'" width="520px">
			<el-form label-width="96px">
				<el-form-item v-if="!form.id" label="组件类型">
					<el-select v-model="form.widget_type" filterable placeholder="选择已上架类型" @change="onTypePicked">
						<el-option v-for="t in shelvedTypes" :key="t.id" :label="`${t.name} (${t.code})`" :value="t.id" />
					</el-select>
				</el-form-item>
				<el-form-item label="标题">
					<el-input v-model="form.title" placeholder="卡片标题栏显示名" />
				</el-form-item>
				<el-form-item label="栏位">
					<el-select v-model="form.slot">
						<el-option v-for="s in slots" :key="s.flag" :label="slotLabel(s.flag)" :value="s.flag" />
					</el-select>
				</el-form-item>
				<el-form-item label="可见范围">
					<el-select v-model="form.scope_type">
						<el-option :value="3" label="全员" />
						<el-option :value="2" label="按部门" />
						<el-option :value="1" label="按角色" />
					</el-select>
				</el-form-item>
				<el-form-item label="状态">
					<el-select v-model="form.status">
						<el-option :value="1" label="启用" />
						<el-option :value="2" label="占位（扩展预留）" />
						<el-option :value="0" label="下架" />
					</el-select>
				</el-form-item>
				<el-divider v-if="schemaEntries.length" content-position="left">组件配置</el-divider>
				<el-form-item v-for="field in schemaEntries" :key="field.name" :label="fieldLabel(field)">
					<el-select
						v-if="field.schema.type === 'enum'"
						v-model="form.config[field.name]"
						class="portal-admin__schema-control"
					>
						<el-option v-for="item in field.schema.items || []" :key="item" :label="String(item)" :value="item" />
					</el-select>
					<el-input-number
						v-else-if="field.schema.type === 'int'"
						v-model="form.config[field.name]"
						:min="fieldMin(field)"
						:max="fieldMax(field)"
						class="portal-admin__schema-control"
					/>
					<el-switch v-else-if="field.schema.type === 'bool'" v-model="form.config[field.name]" />
					<el-select
						v-else-if="field.schema.type === 'array' && Array.isArray(field.schema.items)"
						v-model="form.config[field.name]"
						multiple
						collapse-tags
						class="portal-admin__schema-control"
					>
						<el-option v-for="item in field.schema.items" :key="item" :label="String(item)" :value="item" />
					</el-select>
					<el-input
						v-else-if="field.schema.type === 'array'"
						v-model="arrayDraft[field.name]"
						class="portal-admin__schema-control"
						placeholder="请输入 JSON 数组，例如 [1, 2]"
					/>
					<el-input v-else v-model="form.config[field.name]" class="portal-admin__schema-control" />
					<div v-if="field.schema.note" class="portal-admin__schema-note">{{ field.schema.note }}</div>
				</el-form-item>
			</el-form>
			<template #footer>
				<el-button @click="formVisible = false">取消</el-button>
				<el-button type="primary" :loading="saving" @click="saveForm">保存</el-button>
			</template>
		</el-dialog>

		<el-dialog v-model="revisionVisible" title="首页布局历史版本" width="760px">
			<el-alert
				title="回滚只恢复页面布局和卡片位置，不会覆盖组件配置、可见范围和上下架状态。"
				type="info"
				:closable="false"
				show-icon
				class="portal-admin__revision-tip"
			/>
			<el-table :data="revisions" v-loading="revisionLoading" border>
				<el-table-column prop="created_at" label="保存时间" min-width="190" />
				<el-table-column prop="creator_name" label="操作人" width="110" />
				<el-table-column prop="note" label="说明" min-width="180" show-overflow-tooltip />
				<el-table-column label="操作" width="100" fixed="right">
					<template #default="{ row }">
						<el-button link type="danger" @click="rollback(row)">回滚</el-button>
					</template>
				</el-table-column>
			</el-table>
			<el-empty v-if="!revisionLoading && !revisions.length" description="暂无布局快照" />
		</el-dialog>
	</div>
</template>

<script setup lang="ts" name="portalAdmin">
/**
 * 门户管理中心（阶段 2）：管理员改全员默认模板。
 * 排版保存走 batch_layout；个人自定义仍走 /portal-home 的 user-layout。
 */
import { computed, onMounted, reactive, ref } from 'vue';
import { useRouter } from 'vue-router';
import { ElMessage, ElMessageBox } from 'element-plus';
import { Plus, Rank, Refresh, View } from '@element-plus/icons-vue';
import { VueDraggable } from 'vue-draggable-plus';
import {
	batchLayout,
	createWidgetInstance,
	deleteWidgetInstance,
	getPortalHome,
	listPortalPages,
	listPortalAuditLogs,
	listLayoutRevisions,
	listWidgetInstances,
	listWidgetTypes,
	rollbackLayout,
	unwrapList,
	updateWidgetInstance,
	updateWidgetType,
} from '/@/api/portal';

const SLOT_LABELS: Record<string, string> = { left: '左栏', center: '中栏', right: '右栏' };
const SCOPE_LABELS: Record<number, string> = { 1: '按角色', 2: '按部门', 3: '全员' };
const STATUS_LABELS: Record<number, string> = { 0: '下架', 1: '启用', 2: '占位' };
const CATEGORY_LABELS: Record<string, string> = {
	info: '信息展示',
	nav: '导航入口',
	data: '数据看板',
	media: '媒体轮播',
	embed: '外部嵌入',
	tool: '工具下载',
};
const AUDIT_ACTION_LABELS: Record<string, string> = {
	layout_save: '保存排版',
	layout_rollback: '回滚排版',
	instance_create: '新增卡片',
	instance_update: '修改卡片',
	instance_delete: '删除卡片',
	widget_type_update: '修改组件类型',
};

const router = useRouter();
const tab = ref('layout');
const loading = ref(false);
const saving = ref(false);
const homePage = ref<any>(null);
const types = ref<any[]>([]);
const instances = ref<any[]>([]);
const editCols = ref<{ flag: string; size?: string; items: any[] }[]>([]);
const formVisible = ref(false);
const form = reactive<any>(emptyForm());
const revisionVisible = ref(false);
const revisionLoading = ref(false);
const revisions = ref<any[]>([]);
const auditLoading = ref(false);
const auditLogs = ref<any[]>([]);

const slots = computed(() => homePage.value?.layout_config?.slots || []);
const layoutModeLabel = computed(() => (homePage.value?.layout_mode === 'grid' ? '栅格模式' : '槽位模式'));
const shelvedTypes = computed(() => types.value.filter((t) => t.status === 1));
const schemaFields = computed(() => {
	const t = types.value.find((x) => x.id === form.widget_type);
	return t?.config_schema || {};
});
const schemaEntries = computed(() =>
	Object.entries(schemaFields.value).map(([name, schema]) => ({
		name,
		schema: (schema || {}) as Record<string, any>,
	}))
);
const arrayDraft = reactive<Record<string, string>>({});
const FIELD_LABELS: Record<string, string> = {
	dataSource: '数据源',
	count: '条数',
	compact: '紧凑模式',
	showGroups: '显示分组',
	showVersion: '显示版本',
	interval: '轮播间隔',
	coverRatio: '封面比例',
	moreHref: '更多链接',
	emptyText: '空态文案',
	topic: '引导主题',
	trigger: '触发方式',
	sources: '数据来源',
	target: '目标系统',
	ticketMode: '票据模式',
	fields: '展示字段',
	appIds: '应用 ID 列表',
};

function emptyForm() {
	return { id: null, widget_type: null, title: '', slot: 'center', scope_type: 3, status: 1, config: {} as Record<string, any> };
}

function slotLabel(flag: string) {
	return SLOT_LABELS[flag] || flag || '未分栏';
}
function scopeLabel(v: number) {
	return SCOPE_LABELS[v] || String(v);
}
function statusLabel(v: number) {
	return STATUS_LABELS[v] || String(v);
}
function categoryLabel(v: string) {
	return CATEGORY_LABELS[v] || v;
}
function typeName(id: number) {
	return types.value.find((t) => t.id === id)?.name || String(id || '');
}
function auditActionLabel(action: string) {
	return AUDIT_ACTION_LABELS[action] || action;
}
function fieldLabel(field: { name: string; schema: Record<string, any> }) {
	return field.schema.label || FIELD_LABELS[field.name] || field.name;
}
function fieldMin(field: { name: string; schema: Record<string, any> }) {
	return Number.isInteger(field.schema.min) ? field.schema.min : field.name === 'interval' ? 500 : 1;
}
function fieldMax(field: { name: string; schema: Record<string, any> }) {
	return Number.isInteger(field.schema.max) ? field.schema.max : field.name === 'interval' ? 60000 : 50;
}
function cloneValue(value: any) {
	return value === undefined ? undefined : JSON.parse(JSON.stringify(value));
}
function prepareSchemaConfig() {
	Object.keys(arrayDraft).forEach((name) => delete arrayDraft[name]);
	for (const field of schemaEntries.value) {
		const name = field.name;
		if (form.config[name] === undefined && Object.prototype.hasOwnProperty.call(field.schema, 'default')) {
			form.config[name] = cloneValue(field.schema.default);
		}
		if (field.schema.type === 'array' && !Array.isArray(field.schema.items)) {
			arrayDraft[name] = JSON.stringify(Array.isArray(form.config[name]) ? form.config[name] : []);
		}
	}
}
function syncSchemaConfig() {
	for (const field of schemaEntries.value) {
		if (field.schema.type !== 'array' || Array.isArray(field.schema.items)) continue;
		try {
			const parsed = JSON.parse(arrayDraft[field.name] || '[]');
			if (!Array.isArray(parsed)) throw new Error('not-array');
			form.config[field.name] = parsed;
		} catch {
			ElMessage.warning(`${fieldLabel(field)}必须是合法的 JSON 数组`);
			return false;
		}
	}
	return true;
}

function typePayload(row: any, patch: Record<string, unknown>) {
	return {
		code: row.code,
		name: row.name,
		category: row.category,
		description: row.description,
		config_schema: row.config_schema,
		default_chrome: row.default_chrome,
		default_slot: row.default_slot,
		default_w: row.default_w,
		default_h: row.default_h,
		is_builtin: row.is_builtin,
		allow_user_add: row.allow_user_add,
		status: row.status,
		sort: row.sort,
		...patch,
	};
}

function instancePayload(row: any, patch: Record<string, unknown>) {
	return {
		page: row.page,
		widget_type: row.widget_type,
		title: row.title,
		chrome: row.chrome || {},
		config: row.config || {},
		data_adapter: row.data_adapter || '',
		scope_type: row.scope_type,
		slot: row.slot,
		sort: row.sort,
		x: row.x,
		y: row.y,
		w: row.w,
		h: row.h,
		status: row.status,
		...patch,
	};
}

function rebuildCols() {
	const live = instances.value.filter((w) => w.status !== 0);
	editCols.value = slots.value.map((s: any) => ({
		flag: s.flag,
		size: s.size,
		items: live.filter((w) => (w.slot || '') === s.flag).sort((a, b) => (a.sort ?? 99) - (b.sort ?? 99)),
	}));
}

async function reload() {
	loading.value = true;
	try {
		const [pageRes, typeRes, homeRes] = await Promise.all([listPortalPages(), listWidgetTypes(), getPortalHome()]);
		const pages = unwrapList(pageRes);
		const pageVersion = homeRes?.data?.page?.version || '';
		const page = pages.find((p) => p.code === 'home') || pages[0] || null;
		homePage.value = page ? { ...page, version: pageVersion } : null;
		types.value = unwrapList(typeRes);
		if (homePage.value?.id) {
			const instRes = await listWidgetInstances();
			instances.value = unwrapList(instRes).filter((w) => w.page === homePage.value.id);
		} else {
			instances.value = [];
		}
		rebuildCols();
	} catch (e: any) {
		ElMessage.error(e?.msg || '加载门户配置失败');
	} finally {
		loading.value = false;
	}
}

async function saveLayout() {
	saving.value = true;
	try {
		const items: Array<Record<string, unknown>> = [];
		editCols.value.forEach((col) => {
			col.items.forEach((w, idx) => {
				items.push({ id: w.id, slot: col.flag, sort: idx + 1 });
			});
		});
		await batchLayout(items, {
			pageId: homePage.value?.id,
			pageVersion: homePage.value?.version,
			note: '管理员保存排版',
		});
		ElMessage.success('全员默认排版已保存');
		await reload();
	} catch (e: any) {
		ElMessage.error(e?.msg || '保存失败');
	} finally {
		saving.value = false;
	}
}

function openAdd() {
	Object.assign(form, emptyForm(), { slot: slots.value[0]?.flag || 'center' });
	formVisible.value = true;
}

function openEdit(row: any) {
	Object.assign(form, emptyForm(), {
		id: row.id,
		widget_type: row.widget_type,
		title: row.title,
		slot: row.slot,
		scope_type: row.scope_type,
		status: row.status,
		config: { ...(row.config || {}) },
		_row: row,
	});
	prepareSchemaConfig();
	formVisible.value = true;
}

function onTypePicked(id: number) {
	const t = types.value.find((x) => x.id === id);
	if (!t) return;
	if (!form.title) form.title = t.name;
	if (t.default_slot) form.slot = t.default_slot;
	form.config = {};
	const schema = t.config_schema || {};
	if (schema.dataSource?.items?.length) form.config.dataSource = schema.dataSource.items[0];
	if (schema.count?.default != null) form.config.count = schema.count.default;
	prepareSchemaConfig();
}

async function saveForm() {
	if (!form.title) return ElMessage.warning('请填写标题');
	if (!form.id && !form.widget_type) return ElMessage.warning('请选择组件类型');
	if (!syncSchemaConfig()) return;
	saving.value = true;
	try {
		if (form.id) {
			await updateWidgetInstance(form.id, instancePayload(form._row, {
				title: form.title,
				slot: form.slot,
				scope_type: form.scope_type,
				status: form.status,
				config: form.config || {},
			}));
		} else {
			await createWidgetInstance({
				page: homePage.value.id,
				widget_type: form.widget_type,
				title: form.title,
				slot: form.slot,
				sort: 99,
				scope_type: form.scope_type,
				status: form.status,
				config: form.config || {},
				chrome: {},
				data_adapter: '',
			});
		}
		ElMessage.success('已保存');
		formVisible.value = false;
		await reload();
	} catch (e: any) {
		ElMessage.error(e?.msg || '保存失败');
	} finally {
		saving.value = false;
	}
}

async function removeInstance(row: any) {
	try {
		await ElMessageBox.confirm(`删除卡片「${row.title}」？全员首页不再显示（个人覆盖一并失效）。`, '删除卡片', {
			type: 'warning',
			confirmButtonText: '删除',
			cancelButtonText: '取消',
		});
	} catch {
		return;
	}
	await deleteWidgetInstance(row.id);
	ElMessage.success('已删除');
	await reload();
}

async function toggleType(row: any, field: 'status' | 'allow_user_add', v: boolean) {
	const patch = field === 'status' ? { status: v ? 1 : 0 } : { allow_user_add: v };
	await updateWidgetType(row.id, typePayload(row, patch));
	ElMessage.success('已更新');
	await reload();
}

function goPreview() {
	router.push('/portal-home');
}

async function openRevisions() {
	if (!homePage.value?.id) return;
	revisionVisible.value = true;
	revisionLoading.value = true;
	try {
		const res: any = await listLayoutRevisions(homePage.value.id);
		revisions.value = res?.data || [];
	} catch (e: any) {
		ElMessage.error(e?.msg || '加载布局历史失败');
	} finally {
		revisionLoading.value = false;
	}
}

async function loadAudit() {
	auditLoading.value = true;
	try {
		const res: any = await listPortalAuditLogs();
		auditLogs.value = unwrapList(res);
	} catch (e: any) {
		ElMessage.error(e?.msg || '加载操作审计失败');
	} finally {
		auditLoading.value = false;
	}
}

function handleTabChange(name: string | number) {
	if (String(name) === 'audit') loadAudit();
}

async function rollback(revision: any) {
	try {
		await ElMessageBox.confirm(
			`确定回滚到 ${revision.created_at || '选定版本'} 吗？当前布局会自动生成一个回滚前快照。`,
			'确认回滚',
			{ type: 'warning', confirmButtonText: '回滚', cancelButtonText: '取消' }
		);
	} catch {
		return;
	}
	if (!homePage.value?.id) return;
	revisionLoading.value = true;
	try {
		await rollbackLayout(homePage.value.id, revision.id, homePage.value.version);
		ElMessage.success('布局已回滚');
		revisionVisible.value = false;
		await reload();
	} catch (e: any) {
		if (e?.code === 409 || e?.response?.status === 409) {
			ElMessage.warning('模板已被其他人更新，已刷新历史版本，请重新选择');
			await reload();
			await openRevisions();
		} else {
			ElMessage.error(e?.msg || '回滚失败');
		}
	} finally {
		revisionLoading.value = false;
	}
}

onMounted(reload);
</script>

<style scoped>
.portal-admin {
	padding: var(--dms-space-4);
	background: var(--dms-page-bg);
	min-height: 100%;
	box-sizing: border-box;
}
.portal-admin__header {
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: var(--dms-space-4);
	margin-bottom: var(--dms-space-3);
}
.portal-admin__header h3 {
	margin: 0;
	font-size: var(--dms-font-xl);
	color: var(--dms-text-primary);
}
.portal-admin__header-actions {
	display: flex;
	gap: var(--dms-space-2);
	flex-shrink: 0;
}
.portal-admin__hint {
	margin: var(--dms-space-1) 0 0;
	font-size: var(--dms-font-sm);
	color: var(--dms-text-secondary);
	line-height: 1.5;
}
.portal-admin__toolbar {
	display: flex;
	align-items: center;
	gap: var(--dms-space-2);
	margin-bottom: var(--dms-space-3);
}
.portal-admin__page-name {
	font-weight: 600;
	color: var(--dms-text-primary);
}
.portal-admin__columns {
	display: flex;
	gap: var(--dms-card-gap);
	align-items: flex-start;
}
.portal-admin__column {
	background: var(--dms-page-bg-deep);
	border-radius: var(--dms-radius-md);
	padding: var(--dms-space-2);
	min-height: 240px;
	min-width: 0;
}
.portal-admin__column-title {
	font-size: var(--dms-font-sm);
	color: var(--dms-text-secondary);
	margin-bottom: var(--dms-space-2);
}
.portal-admin__drag-body {
	display: flex;
	flex-direction: column;
	gap: var(--dms-space-2);
	min-height: 160px;
}
.portal-admin__drag-item {
	display: flex;
	align-items: center;
	gap: var(--dms-space-2);
	background: var(--dms-card-bg);
	border: 1px dashed var(--dms-line);
	border-radius: var(--dms-radius-md);
	padding: var(--dms-space-3);
	cursor: move;
	box-shadow: var(--dms-shadow-card);
}
.portal-admin__drag-handle {
	color: var(--dms-text-secondary);
}
.portal-admin__drag-info {
	min-width: 0;
	flex: 1;
}
.portal-admin__drag-name {
	font-size: var(--dms-font-md);
	color: var(--dms-text-primary);
}
.portal-admin__drag-meta {
	font-size: var(--dms-font-xs);
	color: var(--dms-text-secondary);
}
.portal-admin__empty {
	text-align: center;
	color: var(--dms-text-placeholder);
	font-size: var(--dms-font-sm);
	padding: var(--dms-space-5) 0;
}
.portal-admin__muted {
	color: var(--dms-text-placeholder);
	font-size: var(--dms-font-sm);
}
.portal-admin__schema-control {
	width: 100%;
}
.portal-admin__schema-note {
	width: 100%;
	margin-top: 4px;
	font-size: var(--dms-font-xs);
	line-height: 1.4;
	color: var(--dms-text-secondary);
}
.portal-admin__revision-tip {
	margin-bottom: var(--dms-space-3);
}
:deep(.portal-ghost) {
	opacity: 0.5;
	background: var(--dms-drag-placeholder-bg);
	border: 1px dashed var(--dms-drag-placeholder-border);
}
:deep(.portal-chosen) {
	box-shadow: var(--dms-shadow-card-hover);
	border-color: var(--dms-color-primary);
}
@media (max-width: 1200px) {
	.portal-admin__columns {
		flex-wrap: wrap;
	}
	.portal-admin__column {
		width: 100% !important;
		flex: none !important;
	}
}
</style>
