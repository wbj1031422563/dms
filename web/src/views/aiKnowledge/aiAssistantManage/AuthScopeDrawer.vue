<template>
	<el-drawer
		:model-value="modelValue"
		:title="`授权管理 — ${assistantName || 'AI 助手'}`"
		size="min(900px, 96vw)"
		destroy-on-close
		@update:model-value="emit('update:modelValue', $event)"
	>
		<div v-loading="loading" class="auth-wrap">
			<!-- ── 顶部状态栏 ── -->
			<div class="status-bar">
				<div class="status-bar-left">
					<el-switch
						:model-value="scope?.is_all ?? false"
						:loading="savingIsAll"
						:disabled="!scope"
						@change="onToggleIsAll"
					/>
					<span class="toggle-label">全员可见</span>
					<el-tag v-if="scope?.is_all" type="success" size="small" effect="light" class="status-tag">已开启</el-tag>
					<span v-else class="toggle-hint">关闭时需分别配置角色 / 部门 / 用户</span>
				</div>
				<div v-if="scope && !scope.is_all" class="scope-pills">
					<span class="scope-pill">
						<el-icon><UserFilled /></el-icon>
						角色 <strong>{{ scope.roles?.length ?? 0 }}</strong>
					</span>
					<span class="scope-pill">
						<el-icon><OfficeBuilding /></el-icon>
						部门 <strong>{{ scope.depts?.length ?? 0 }}</strong>
					</span>
					<span class="scope-pill">
						<el-icon><Avatar /></el-icon>
						用户 <strong>{{ scope.users?.length ?? 0 }}</strong>
					</span>
				</div>
			</div>

			<!-- ── 全员可见时的占位 ── -->
			<el-result
				v-if="scope?.is_all"
				icon="success"
				title="全员可见已开启"
				sub-title="所有用户均可直接访问此助手，无需单独授权角色 / 部门 / 用户"
				class="is-all-result"
			/>

			<!-- ── 分类授权 Tabs ── -->
			<el-tabs v-else-if="scope" v-model="activeTab" type="card" class="auth-tabs" @tab-change="onTabChange">
				<!-- 角色 -->
				<el-tab-pane name="role" label="角色">
				<TabContent
					type="role"
					:rows="scope.roles"
					:adding="addingType === 'role'"
					:grant-options="grantOptions"
					:grant-loading="grantLoading"
					:granting="granting"
					:grant-selection="grantSelection"
					:grant-page="grantPage"
					v-model:grant-search="grantSearch"
					@open-add="openAdd('role')"
					@cancel-add="cancelAdd"
					@search-input="onGrantSearchDebounce"
					@search-clear="loadGrantOptions(1)"
					@search-submit="loadGrantOptions(1)"
					@page-change="loadGrantOptions"
					@selection-change="grantSelection = $event"
					@tab-selection-change="tabSelection = $event"
					@revoke-single="doRevoke('role', [$event.id], $event.name)"
					@batch-revoke="batchRevoke('role')"
					@do-grant="doGrant('role')"
				/>
				</el-tab-pane>

				<!-- 部门 -->
				<el-tab-pane name="dept" label="部门">
				<TabContent
					type="dept"
					:rows="scope.depts"
					:adding="addingType === 'dept'"
					:grant-options="grantOptions"
					:grant-loading="grantLoading"
					:granting="granting"
					:grant-selection="grantSelection"
					:grant-page="grantPage"
					v-model:grant-search="grantSearch"
					@open-add="openAdd('dept')"
					@cancel-add="cancelAdd"
					@search-input="onGrantSearchDebounce"
					@search-clear="loadGrantOptions(1)"
					@search-submit="loadGrantOptions(1)"
					@page-change="loadGrantOptions"
					@selection-change="grantSelection = $event"
					@tab-selection-change="tabSelection = $event"
					@revoke-single="doRevoke('dept', [$event.id], $event.name)"
					@batch-revoke="batchRevoke('dept')"
					@do-grant="doGrant('dept')"
				/>
				</el-tab-pane>

				<!-- 用户 -->
				<el-tab-pane name="user" label="用户">
				<TabContent
					type="user"
					:rows="scope.users"
					:adding="addingType === 'user'"
					:grant-options="grantOptions"
					:grant-loading="grantLoading"
					:granting="granting"
					:grant-selection="grantSelection"
					:grant-page="grantPage"
					v-model:grant-search="grantSearch"
					@open-add="openAdd('user')"
					@cancel-add="cancelAdd"
					@search-input="onGrantSearchDebounce"
					@search-clear="loadGrantOptions(1)"
					@search-submit="loadGrantOptions(1)"
					@page-change="loadGrantOptions"
					@selection-change="grantSelection = $event"
					@tab-selection-change="tabSelection = $event"
					@revoke-single="doRevoke('user', [$event.id], $event.name)"
					@batch-revoke="batchRevoke('user')"
					@do-grant="doGrant('user')"
				/>
				</el-tab-pane>
			</el-tabs>
		</div>
	</el-drawer>
</template>

<!-- ────────────────────────────────────────────────────────── -->
<!-- 内嵌子组件：单个 Tab 面板（角色 / 部门 / 用户通用）       -->
<!-- ────────────────────────────────────────────────────────── -->
<script lang="ts">
import { defineComponent, h, ref, computed } from 'vue';
import { ElCollapseTransition } from 'element-plus';

export default defineComponent({ name: 'AuthScopeDrawer' });
</script>

<script lang="ts" setup>
import { ref, watch } from 'vue';
import { ElMessageBox, ElInput, ElTable, ElTableColumn, ElPagination, ElButton, ElEmpty, ElCollapseTransition } from 'element-plus';
import { UserFilled, OfficeBuilding, Avatar } from '@element-plus/icons-vue';
import { errorNotification, successNotification } from '/@/utils/message';
import * as api from './api';

export interface AuthScopePayload {
	assistant_id: number;
	assistant_name: string;
	is_all: boolean;
	roles: any[];
	depts: any[];
	users: any[];
}

type GrantType = 'user' | 'role' | 'dept';

// ── TabContent 内嵌组件定义 ───────────────────────────────────────────
const TabContent = defineComponent({
	name: 'TabContent',
	props: {
		type: { type: String as () => GrantType, required: true },
		rows: { type: Array as () => any[], default: () => [] },
		adding: Boolean,
		grantOptions: { type: Array as () => any[], default: () => [] },
		grantLoading: Boolean,
		granting: Boolean,
		grantSelection: { type: Array as () => any[], default: () => [] },
		grantPage: { type: Object as () => { page: number; limit: number; total: number }, required: true },
		grantSearch: { type: String, default: '' },
	},
	emits: [
		'open-add', 'cancel-add',
		'update:grantSearch',
		'search-input', 'search-clear', 'search-submit',
		'page-change',
		'selection-change', 'tab-selection-change',
		'revoke-single', 'batch-revoke', 'do-grant',
	],
	setup(props, { emit }) {
		const tabSel = ref<any[]>([]);

		const columnsByType = computed(() => {
			if (props.type === 'role') {
				return [
					{ prop: 'name', label: '角色名称', minWidth: 140 },
					{ prop: 'key', label: '权限标识', minWidth: 140, showOverflowTooltip: true },
				];
			}
			if (props.type === 'dept') {
				return [
					{ prop: 'name', label: '部门名称', minWidth: 200 },
				];
			}
			return [
				{ prop: 'name', label: '姓名', width: 110 },
				{ prop: 'username', label: '账号', minWidth: 120, showOverflowTooltip: true },
				{ prop: 'dept_name', label: '部门', minWidth: 140, showOverflowTooltip: true },
			];
		});

		const grantColumnsByType = computed(() => {
			if (props.type === 'role') {
				return [
					{ prop: 'name', label: '角色名称', minWidth: 130 },
					{ prop: 'key', label: '权限标识', minWidth: 140, showOverflowTooltip: true },
				];
			}
			if (props.type === 'dept') {
				return [
					{ prop: 'name', label: '部门名称', minWidth: 160 },
					{ prop: 'parent_name', label: '上级部门', minWidth: 120, showOverflowTooltip: true },
				];
			}
			return [
				{ prop: 'name', label: '姓名', width: 100 },
				{ prop: 'username', label: '账号', minWidth: 120, showOverflowTooltip: true },
				{ prop: 'dept_name', label: '部门', minWidth: 130, showOverflowTooltip: true },
				{ prop: 'mobile', label: '手机', minWidth: 120, showOverflowTooltip: true },
			];
		});

		const labelMap: Record<GrantType, string> = { role: '角色', dept: '部门', user: '用户' };

		function onTabSel(sel: any[]) {
			tabSel.value = sel;
			emit('tab-selection-change', sel);
		}

		return () => {
			const addPanel = props.adding
				? h('div', { class: 'add-panel' }, [
					h('div', { class: 'add-panel-header' }, [
						h('span', { class: 'add-panel-title' }, `选择要添加的${labelMap[props.type]}`),
						h(ElButton, { size: 'small', link: true, onClick: () => emit('cancel-add') }, () => '收起'),
					]),
					h(ElInput, {
						modelValue: props.grantSearch,
						placeholder: '搜索关键词',
						clearable: true,
						class: 'add-search',
						'onUpdate:modelValue': (val: string) => {
							emit('update:grantSearch', val);
							emit('search-input');
						},
						onClear: () => {
							emit('update:grantSearch', '');
							emit('search-clear');
						},
					}, {
						append: () => h(ElButton, { icon: 'Search', onClick: () => emit('search-submit') }),
					}),
					h(ElTable, {
						data: props.grantOptions,
						loading: props.grantLoading,
						border: true,
						size: 'small',
						rowKey: 'id',
						maxHeight: 220,
						onSelectionChange: (sel: any[]) => emit('selection-change', sel),
					}, () => [
						h(ElTableColumn, { type: 'selection', reserveSelection: true, width: 48, align: 'center' }),
						...grantColumnsByType.value.map(c =>
							h(ElTableColumn, { prop: c.prop, label: c.label, minWidth: (c as any).minWidth, width: (c as any).width, showOverflowTooltip: (c as any).showOverflowTooltip })
						),
					]),
					h(ElPagination, {
						small: true,
						background: true,
						currentPage: props.grantPage.page,
						pageSize: props.grantPage.limit,
						total: props.grantPage.total,
						layout: 'prev, pager, next',
						class: 'add-pager',
						onCurrentChange: (p: number) => emit('page-change', p),
					}),
					h('div', { class: 'add-footer' }, [
						h(ElButton, { size: 'small', onClick: () => emit('cancel-add') }, () => '取消'),
						h(ElButton, {
							type: 'primary',
							size: 'small',
							loading: props.granting,
							disabled: !props.grantSelection.length,
							onClick: () => emit('do-grant'),
						}, () => `确认添加（已选 ${props.grantSelection.length}）`),
					]),
				])
				: null;

			const toolbar = h('div', { class: 'tab-toolbar' }, [
				!props.adding
					? h(ElButton, { type: 'primary', size: 'small', plain: true, onClick: () => emit('open-add') }, () => `+ 添加${labelMap[props.type]}`)
					: null,
				tabSel.value.length
					? h(ElButton, { type: 'danger', size: 'small', plain: true, onClick: () => emit('batch-revoke') }, () => `批量撤销（${tabSel.value.length}）`)
					: null,
			]);

			const list = props.rows?.length
				? h(ElTable, {
					data: props.rows,
					border: true,
					size: 'small',
					stripe: true,
					onSelectionChange: onTabSel,
				}, () => [
					h(ElTableColumn, { type: 'selection', width: 48, align: 'center' }),
					...columnsByType.value.map(c =>
						h(ElTableColumn, { prop: c.prop, label: c.label, minWidth: (c as any).minWidth, width: (c as any).width, showOverflowTooltip: (c as any).showOverflowTooltip })
					),
					h(ElTableColumn, { label: '操作', width: 80, fixed: 'right' }, {
						default: ({ row }: any) =>
							h(ElButton, {
								type: 'danger', link: true, size: 'small',
								onClick: () => emit('revoke-single', { id: row.id, name: row.name || String(row.id) }),
							}, () => '撤销'),
					}),
				])
				: h(ElEmpty, { description: `暂无${labelMap[props.type]}授权`, imageSize: 48, class: 'tab-empty' });

			return h('div', { class: 'tab-pane-wrap' }, [
				h(ElCollapseTransition, {}, () => addPanel),
				toolbar,
				list,
			]);
		};
	},
});

// ── 主组件逻辑 ─────────────────────────────────────────────────────────

const props = defineProps<{
	modelValue: boolean;
	assistantId: number | null;
	assistantName?: string;
}>();

const emit = defineEmits<{
	(e: 'update:modelValue', v: boolean): void;
	(e: 'refreshed'): void;
}>();

const loading = ref(false);
const scope = ref<AuthScopePayload | null>(null);
const savingIsAll = ref(false);
const activeTab = ref<GrantType>('role');

// 添加面板状态
const addingType = ref<GrantType | null>(null);
const grantSearch = ref('');
const grantOptions = ref<any[]>([]);
const grantLoading = ref(false);
const granting = ref(false);
const grantSelection = ref<any[]>([]);
const grantPage = ref({ page: 1, limit: 10, total: 0 });

// 已授权表格的批量选中
const tabSelection = ref<any[]>([]);

const typeApiMap: Record<GrantType, 'users' | 'roles' | 'depts'> = {
	user: 'users',
	role: 'roles',
	dept: 'depts',
};

async function loadScope() {
	if (!props.assistantId) return;
	loading.value = true;
	try {
		const res: any = await api.GetAuthScope(props.assistantId);
		scope.value = res?.data ?? null;
	} catch {
		scope.value = null;
	} finally {
		loading.value = false;
	}
}

async function onToggleIsAll(val: boolean) {
	if (!props.assistantId) return;
	savingIsAll.value = true;
	try {
		await api.GrantAuth(props.assistantId, { grant_type: 'is_all', is_all: val });
		successNotification(val ? '已开启全员可见' : '已关闭全员可见');
		emit('refreshed');
		await loadScope();
	} catch (e: any) {
		errorNotification(e?.msg || e?.message || '设置失败');
	} finally {
		savingIsAll.value = false;
	}
}

// 撤销（单条 or 批量）
async function doRevoke(revoke_type: GrantType, ids: number[], label: string) {
	if (!props.assistantId) return;
	const labelText = ids.length > 1 ? `${ids.length} 项` : `「${label}」`;
	try {
		await ElMessageBox.confirm(`确定要撤销 ${labelText} 的授权？`, '撤销确认', { type: 'warning' });
	} catch {
		return;
	}
	try {
		await api.RevokeAuth(props.assistantId, { revoke_type, ids });
		successNotification(`已撤销 ${ids.length} 项`);
		tabSelection.value = [];
		emit('refreshed');
		await loadScope();
	} catch (e: any) {
		errorNotification(e?.msg || e?.message || '撤销失败');
	}
}

async function batchRevoke(type: GrantType) {
	if (!tabSelection.value.length) return;
	const ids = tabSelection.value.map((r: any) => r.id);
	await doRevoke(type, ids, '');
}

// 添加面板
function openAdd(type: GrantType) {
	addingType.value = type;
	grantSearch.value = '';
	grantOptions.value = [];
	grantSelection.value = [];
	grantPage.value = { page: 1, limit: 10, total: 0 };
	void loadGrantOptions(1);
}

function cancelAdd() {
	addingType.value = null;
	grantSearch.value = '';
	grantOptions.value = [];
	grantSelection.value = [];
}

async function loadGrantOptions(page = 1) {
	if (!addingType.value) return;
	grantLoading.value = true;
	try {
		const res: any = await api.GetAuthOptions(typeApiMap[addingType.value], {
			search: grantSearch.value || undefined,
			page,
			limit: grantPage.value.limit,
		});
		grantOptions.value = res?.data ?? [];
		grantPage.value.page = res?.page ?? page;
		grantPage.value.total = res?.total ?? 0;
	} catch {
		grantOptions.value = [];
	} finally {
		grantLoading.value = false;
	}
}

let searchTimer: ReturnType<typeof setTimeout> | null = null;
function onGrantSearchDebounce() {
	if (searchTimer) clearTimeout(searchTimer);
	searchTimer = setTimeout(() => loadGrantOptions(1), 350);
}

async function doGrant(type: GrantType) {
	if (!props.assistantId || !grantSelection.value.length) return;
	granting.value = true;
	try {
		const ids = grantSelection.value.map((r: any) => r.id);
		await api.GrantAuth(props.assistantId, { grant_type: type, ids });
		successNotification(`已成功授权 ${ids.length} 项`);
		cancelAdd();
		emit('refreshed');
		await loadScope();
	} catch (e: any) {
		errorNotification(e?.msg || e?.message || '授权失败');
	} finally {
		granting.value = false;
	}
}

// 切换 tab 时重置状态
function onTabChange() {
	cancelAdd();
	tabSelection.value = [];
}

watch(
	() => [props.modelValue, props.assistantId] as const,
	([open, id]) => {
		if (open && id) {
			activeTab.value = 'role';
			cancelAdd();
			void loadScope();
		} else if (!open) {
			scope.value = null;
		}
	}
);
</script>

<style scoped>
.auth-wrap {
	padding: 0 2px 24px;
	min-height: 200px;
}

/* ── 顶部状态栏 ── */
.status-bar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	flex-wrap: wrap;
	gap: 12px;
	padding: 12px 16px;
	background: var(--el-fill-color-light);
	border-radius: 8px;
	margin-bottom: 16px;
}
.status-bar-left {
	display: flex;
	align-items: center;
	gap: 10px;
}
.toggle-label {
	font-weight: 600;
	font-size: 14px;
}
.toggle-hint {
	font-size: 12px;
	color: var(--el-text-color-secondary);
}
.status-tag {
	margin-left: 2px;
}
.scope-pills {
	display: flex;
	gap: 12px;
}
.scope-pill {
	display: flex;
	align-items: center;
	gap: 4px;
	font-size: 13px;
	color: var(--el-text-color-regular);
}
.scope-pill .el-icon {
	font-size: 14px;
	color: var(--el-color-primary);
}
.scope-pill strong {
	color: var(--el-color-primary);
}

/* ── 全员可见 Result ── */
.is-all-result {
	padding: 40px 0;
}

/* ── Tabs ── */
.auth-tabs {
	margin-top: 4px;
}
/* ── Tab Pane 内容 ── */
:deep(.tab-pane-wrap) {
	padding: 12px 0 0;
}
:deep(.tab-toolbar) {
	display: flex;
	gap: 8px;
	margin-bottom: 10px;
}
:deep(.tab-empty) {
	margin: 24px 0;
}

/* ── 内嵌添加面板 ── */
:deep(.add-panel) {
	background: var(--el-fill-color-lighter);
	border: 1px solid var(--el-border-color-lighter);
	border-radius: 6px;
	padding: 12px 14px 10px;
	margin-bottom: 12px;
}
:deep(.add-panel-header) {
	display: flex;
	align-items: center;
	justify-content: space-between;
	margin-bottom: 10px;
}
:deep(.add-panel-title) {
	font-size: 13px;
	font-weight: 600;
	color: var(--el-text-color-primary);
}
:deep(.add-search) {
	margin-bottom: 10px;
}
:deep(.add-pager) {
	margin-top: 8px;
	justify-content: flex-end;
}
:deep(.add-footer) {
	display: flex;
	justify-content: flex-end;
	gap: 8px;
	margin-top: 10px;
	padding-top: 10px;
	border-top: 1px solid var(--el-border-color-lighter);
}
</style>
