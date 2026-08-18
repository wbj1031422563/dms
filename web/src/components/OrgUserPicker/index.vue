<template>
	<div class="org-user-picker">
		<div class="picker-row">
			<el-input
				:model-value="summaryText"
				readonly
				placeholder="请点击右侧按钮选择目标用户"
				class="picker-summary"
			/>
			<el-button type="primary" plain @click="openDialog">选择用户</el-button>
			<el-popover v-if="modelValue.length" placement="bottom" :width="360" trigger="click">
				<template #reference>
					<el-button type="success" round class="selected-count-btn">
						<el-icon class="selected-count-icon"><UserFilled /></el-icon>
						已选 <span class="selected-count-num">{{ modelValue.length }}</span> 人
					</el-button>
				</template>
				<el-table :data="displaySelected" size="small" max-height="280" border>
					<el-table-column prop="name" label="姓名" width="90" show-overflow-tooltip />
					<el-table-column prop="username" label="账号" min-width="100" show-overflow-tooltip />
					<el-table-column prop="dept_name" label="部门" min-width="100" show-overflow-tooltip />
					<el-table-column label="操作" width="56" align="center" fixed="right">
						<template #default="{ row }">
							<el-button text type="danger" :icon="Close" circle @click="removeUser(row.id)" />
						</template>
					</el-table-column>
				</el-table>
			</el-popover>
			<el-button v-if="modelValue.length" text type="danger" @click="clearAll">清空</el-button>
		</div>
		<p class="picker-hint">在弹窗中按组织架构选择部门，自动选中部门及其子部门下的所有用户；也可单独搜索勾选用户。</p>

		<el-dialog
			v-model="dialogVisible"
			title="选择目标用户"
			width="min(1180px, 96vw)"
			append-to-body
			destroy-on-close
			:close-on-click-modal="false"
			@closed="onDialogClosed"
		>
			<div class="org-picker-body">
				<div class="org-picker-left">
					<el-input
						v-model="deptKeyword"
						clearable
						placeholder="搜索部门"
						class="dept-search"
						:prefix-icon="Search"
					/>
					<el-tree
						ref="treeRef"
						:data="deptTree"
						:props="treeProps"
						node-key="id"
						highlight-current
						default-expand-all
						:filter-node-method="filterDeptNode"
						@node-click="onDeptClick"
						class="dept-tree"
					>
						<template #default="{ node, data }">
							<div class="dept-tree-node" :class="{ 'dept-tree-node--checked': isDeptChecked(data) }">
								<el-checkbox
									:model-value="isDeptChecked(data)"
									:indeterminate="isDeptIndeterminate(data)"
									class="node-checkbox"
									@change="(val: any) => toggleDeptUsers(data, val)"
								/>
								<span class="node-label" :title="node.label" @click.stop="onDeptClick(data)">
									{{ node.label }}
									<el-icon v-if="isDeptChecked(data)" class="node-checked-mark">
										<Select />
									</el-icon>
								</span>
								<el-button
									type="primary"
									size="small"
									class="node-select-btn"
									@click.stop="selectDeptUsers(data)"
								>
									全选
								</el-button>
							</div>
						</template>
					</el-tree>
				</div>
				<div class="org-picker-mid">
					<el-input
						v-model="userKeyword"
						clearable
						placeholder="全局搜索姓名、账号"
						class="user-search"
						:prefix-icon="Search"
						@input="onUserSearchInput"
					/>
					<div class="mid-mode-hint">
						<template v-if="userKeyword.trim()">
							<span class="mode-tag mode-tag--global">全局搜索结果</span>
						</template>
						<template v-else-if="currentDeptId">
							<span class="mode-tag mode-tag--dept">当前部门人员</span>
							<el-button link size="small" @click="resetDeptView">清除部门</el-button>
						</template>
						<template v-else>
							<span class="mode-tag mode-tag--empty">输入关键词全局搜人，或点击左侧部门浏览</span>
						</template>
					</div>
					<el-table
						ref="tableRef"
						v-loading="userLoading"
						:data="currentDeptUsers"
						border
						stripe
						size="small"
						row-key="id"
						max-height="380"
						@selection-change="onUserSelectionChange"
					>
						<el-table-column type="selection" :reserve-selection="true" width="48" align="center" />
						<el-table-column prop="name" label="姓名" width="110" show-overflow-tooltip />
						<el-table-column prop="username" label="账号" min-width="120" show-overflow-tooltip />
						<el-table-column prop="dept_name" label="部门" min-width="120" show-overflow-tooltip />
					</el-table>
					<div class="user-pagination" v-if="currentDeptUserTotal > userPageSize">
						<el-pagination
							v-model:current-page="userPage"
							:page-size="userPageSize"
							:total="currentDeptUserTotal"
							small
							background
							layout="total, prev, pager, next"
							@current-change="loadUsers"
						/>
					</div>
				</div>
				<div class="org-picker-right">
					<div class="selected-header">
						<span>已选 {{ draftSelected.length }} 人</span>
						<el-button link type="danger" size="small" @click="clearDraft">清空</el-button>
					</div>
					<el-table :data="draftSelected" size="small" max-height="380" border>
						<el-table-column prop="name" label="姓名" width="90" show-overflow-tooltip />
						<el-table-column prop="username" label="账号" min-width="100" show-overflow-tooltip />
						<el-table-column label="操作" width="56" align="center" fixed="right">
							<template #default="{ row }">
								<el-button text type="danger" :icon="Close" circle @click="removeDraftUser(row.id)" />
							</template>
						</el-table-column>
					</el-table>
				</div>
			</div>

			<template #footer>
				<span class="dialog-footer-hint">已选 {{ draftSelected.length }} 人</span>
				<el-button @click="dialogVisible = false">取消</el-button>
				<el-button type="primary" :disabled="!draftSelected.length" @click="confirmSelection">确定</el-button>
			</template>
		</el-dialog>
	</div>
</template>

<script lang="ts" setup>
import { computed, nextTick, reactive, ref, watch } from 'vue';
import type { ElTree, TableInstance } from 'element-plus';
import { Close, Search, Select, UserFilled } from '@element-plus/icons-vue';
import { getAllDeptList } from '/@/views/system/dept/api';
import { request } from '/@/utils/service';
import { GetList as getUserList, GetObj as getUserObj } from '/@/views/system/user/api';

export type OrgUserRow = {
	id: number;
	name?: string;
	username?: string;
	dept_id?: number;
	dept_name?: string;
};

interface TreeNode {
	id: number;
	name: string;
	parent?: number | null;
	children?: TreeNode[];
}

const props = defineProps<{
	modelValue: number[];
}>();

const emit = defineEmits<{
	(e: 'update:modelValue', value: number[]): void;
}>();

const userPageSize = 50;

const dialogVisible = ref(false);
const deptTree = ref<TreeNode[]>([]);
const deptKeyword = ref('');
const userKeyword = ref('');
const userLoading = ref(false);
const currentDeptId = ref<number | null>(null);
const currentDeptUsers = ref<OrgUserRow[]>([]);
const currentDeptUserTotal = ref(0);
const userPage = ref(1);
const treeRef = ref<InstanceType<typeof ElTree>>();
const tableRef = ref<TableInstance>();

const userCache = new Map<number, OrgUserRow>();
const displaySelected = ref<OrgUserRow[]>([]);
const draftSelected = ref<OrgUserRow[]>([]);
/** 部门ID → 该部门（含子部门）的所有用户ID，用于勾选态与取消勾选 */
const deptUserMap = new Map<number, number[]>();

let userSearchTimer: ReturnType<typeof setTimeout> | null = null;

/**
 * 部门勾选状态（三态，事件驱动维护，渲染时直接读）：
 *  - all：该部门及子部门所有用户均已选（或该部门被整体勾选）
 *  - partial：部分用户已选
 *  - none：无用户已选
 * 勾选/取消/移除用户后，显式刷新该部门及其所有祖先的状态，
 * 避免"渲染时递归聚合"的时序竞态。
 */
const deptCheckState = reactive<Record<number, 'all' | 'partial' | 'none'>>({});
const deptNodeMap = new Map<number, TreeNode>();

function computeDeptState(node: TreeNode): 'all' | 'partial' | 'none' {
	// 1) 该部门曾被整体勾选/全选过：按缓存用户集判断
	const cached = deptUserMap.get(node.id);
	if (cached && cached.length) {
		const selCount = cached.filter((id) => draftSelected.value.some((r) => r.id === id)).length;
		if (selCount === cached.length) return 'all';
		if (selCount > 0) return 'partial';
		return 'none';
	}
	// 2) 无缓存：聚合直接子节点的已存状态
	if (node.children && node.children.length) {
		let sawAll = false;
		let sawPartial = false;
		for (const child of node.children) {
			const s = deptCheckState[child.id] ?? 'none';
			if (s === 'all') sawAll = true;
			else if (s === 'partial') sawPartial = true;
			if (sawAll && sawPartial) return 'partial';
		}
		if (sawAll) return 'all';
		if (sawPartial) return 'partial';
		return 'none';
	}
	// 3) 叶子且无缓存：检查是否有属于该部门的用户被单独勾选（中间列表勾选）
	const hasSelected = draftSelected.value.some((u) => u.dept_id === node.id);
	return hasSelected ? 'partial' : 'none';
}

/** 刷新 node 及其所有祖先的勾选状态 */
function refreshDeptStates(node: TreeNode) {
	let cur: TreeNode | undefined = node;
	while (cur) {
		deptCheckState[cur.id] = computeDeptState(cur);
		cur = cur.parent ? deptNodeMap.get(cur.parent) : undefined;
	}
}

function isDeptChecked(node: TreeNode): boolean {
	return (deptCheckState[node.id] ?? 'none') === 'all';
}

function isDeptIndeterminate(node: TreeNode): boolean {
	return (deptCheckState[node.id] ?? 'none') === 'partial';
}

async function toggleDeptUsers(node: TreeNode, checked: boolean) {
	if (checked) {
		await selectDeptUsers(node);
		return;
	}
	// 取消勾选：移除该部门（含子部门）所有已选用户
	if (!deptUserMap.get(node.id)?.length) {
		// 缓存缺失时先取一次再移除
		await fetchDeptUserIds(node);
	}
	const removeIds = new Set(deptUserMap.get(node.id) || []);
	draftSelected.value = draftSelected.value.filter((u) => !removeIds.has(u.id));
	clearDescendantDeptMap(node);
	refreshDeptStates(node);
}

function clearDescendantDeptMap(node: TreeNode) {
	node.children?.forEach((child) => {
		deptUserMap.delete(child.id);
		clearDescendantDeptMap(child);
	});
}

const treeProps = {
	children: 'children',
	label: 'name',
};

const summaryText = computed(() => {
	const ids = props.modelValue || [];
	if (!ids.length) return '';
	const rows = displaySelected.value.filter((u) => ids.includes(u.id));
	if (rows.length && rows.length <= 3) {
		return rows.map((u) => u.name || u.username || `用户#${u.id}`).join('、');
	}
	return `已选 ${ids.length} 人`;
});

function normalizeUser(raw: any): OrgUserRow {
	return {
		id: Number(raw.id),
		name: raw.name,
		username: raw.username,
		dept_id: raw.dept_id,
		dept_name: raw.dept_name || raw.dept__name || '',
	};
}

function cacheUser(user: OrgUserRow) {
	userCache.set(user.id, user);
}

async function ensureUsersLoaded(ids: number[]) {
	const missing = (ids || []).filter((id) => !userCache.has(id));
	if (!missing.length) return;
	await Promise.all(
		missing.map(async (id) => {
			try {
				const res: any = await getUserObj(id as any);
				if (res?.data) cacheUser(normalizeUser(res.data));
			} catch {
				cacheUser({ id, name: `用户#${id}`, username: '' });
			}
		})
	);
}

function syncDisplaySelected() {
	const ids = props.modelValue || [];
	displaySelected.value = ids.map((id) => userCache.get(id) || { id, name: `用户#${id}`, username: '' });
}

watch(
	() => props.modelValue,
	async (ids) => {
		await ensureUsersLoaded(ids || []);
		syncDisplaySelected();
	},
	{ immediate: true, deep: true }
);

watch(deptKeyword, (val) => {
	treeRef.value?.filter(val);
});

function filterDeptNode(value: string, data: TreeNode) {
	if (!value) return true;
	return data.name.includes(value);
}

function buildDeptTree(flatList: any[]): TreeNode[] {
	const map = new Map<number, TreeNode>();
	const roots: TreeNode[] = [];
	flatList.forEach((item) => {
		map.set(item.id, {
			id: item.id,
			name: item.name,
			parent: item.parent,
			children: [],
		});
	});
	map.forEach((node) => {
		if (node.parent && map.has(node.parent)) {
			map.get(node.parent)!.children!.push(node);
		} else {
			roots.push(node);
		}
	});
	// 注册全局节点索引，供祖先刷新使用
	map.forEach((node) => deptNodeMap.set(node.id, node));
	return roots;
}

async function loadDeptTree() {
	try {
		const res: any = await getAllDeptList();
		const list = res?.data || [];
		deptTree.value = buildDeptTree(list);
	} catch {
		deptTree.value = [];
	}
}

function collectDeptIds(node: TreeNode): number[] {
	const ids = [node.id];
	if (node.children?.length) {
		node.children.forEach((child) => {
			ids.push(...collectDeptIds(child));
		});
	}
	return ids;
}

async function loadUsers(page = 1) {
	const kw = userKeyword.value?.trim() || '';
	userLoading.value = true;
	try {
		if (kw) {
			// 关键词非空：始终全局搜索（不受当前部门限制），便于"搜人+加部门"组合
			const res: any = await getUserList({
				page,
				limit: userPageSize,
				search: kw,
			} as any);
			currentDeptUsers.value = (res.data || []).map((u: any) => {
				const row = normalizeUser(u);
				cacheUser(row);
				return row;
			});
			currentDeptUserTotal.value = res.total ?? currentDeptUsers.value.length;
		} else if (currentDeptId.value) {
			// 无关键词且有选中部门：浏览该部门人员
			const res: any = await request({
				url: '/api/system/dept/users_by_dept/',
				method: 'get',
				params: {
					dept_ids: currentDeptId.value,
					include_children: 0,
					page,
					limit: userPageSize,
				},
			});
			currentDeptUsers.value = (res.data || []).map((u: any) => {
				const row = normalizeUser(u);
				cacheUser(row);
				return row;
			});
			currentDeptUserTotal.value = res.total ?? currentDeptUsers.value.length;
		} else {
			currentDeptUsers.value = [];
			currentDeptUserTotal.value = 0;
		}
		userPage.value = page;
		await syncTableSelection();
	} finally {
		userLoading.value = false;
	}
}

async function fetchDeptUserIds(node: TreeNode): Promise<number[]> {
	const deptIds = collectDeptIds(node);
	const res: any = await request({
		url: '/api/system/dept/users_by_dept/',
		method: 'get',
		params: {
			dept_ids: deptIds.join(','),
			include_children: 1,
			limit: 10000,
		},
	});
	const users = (res.data || []).map((u: any) => {
		const row = normalizeUser(u);
		cacheUser(row);
		return row;
	});
	const ids = users.map((u) => u.id);
	deptUserMap.set(node.id, ids);
	return ids;
}

async function selectDeptUsers(node: TreeNode) {
	userLoading.value = true;
	try {
		const users = (await fetchDeptUserIds(node))
			.map((id) => userCache.get(id)!)
			.filter(Boolean);
		users.forEach((u: OrgUserRow) => {
			if (!draftSelected.value.some((r) => r.id === u.id)) {
				draftSelected.value.push(u);
			}
		});
		// 父部门全选时，子孙节点同步缓存，使勾选态一致
		syncDescendantDeptMap(node, deptUserMap.get(node.id) || []);
		// 事件驱动刷新：该节点及所有祖先状态
		refreshDeptStates(node);
	} finally {
		userLoading.value = false;
	}
}

function syncDescendantDeptMap(node: TreeNode, userIds: number[]) {
	node.children?.forEach((child) => {
		deptUserMap.set(child.id, userIds);
		syncDescendantDeptMap(child, userIds);
	});
}

function onDeptClick(data: TreeNode) {
	currentDeptId.value = data.id;
	userKeyword.value = '';
	loadUsers(1);
}

function resetDeptView() {
	currentDeptId.value = null;
	currentDeptUsers.value = [];
	currentDeptUserTotal.value = 0;
}

function onUserSearchInput() {
	if (userSearchTimer) clearTimeout(userSearchTimer);
	userSearchTimer = setTimeout(() => loadUsers(1), 350);
}

function onUserSelectionChange(changed: OrgUserRow[]) {
	const currentPageIds = new Set(currentDeptUsers.value.map((r) => r.id));
	const changedIds = new Set(changed.map((r) => r.id));

	for (const row of changed) {
		if (!draftSelected.value.some((r) => r.id === row.id)) {
			draftSelected.value.push({ ...row });
		}
	}

	draftSelected.value = draftSelected.value.filter((row) => {
		if (!currentPageIds.has(row.id)) return true;
		return changedIds.has(row.id);
	});

	// 刷新受影响部门的状态（有 dept_id 时）
	const affected = new Set<number>();
	for (const row of changed) {
		if (row.dept_id && deptNodeMap.has(row.dept_id)) affected.add(row.dept_id);
	}
	affected.forEach((deptId) => refreshDeptStates(deptNodeMap.get(deptId)!));
}

async function syncTableSelection() {
	await nextTick();
	const table = tableRef.value;
	if (!table) return;
	table.clearSelection();
	for (const row of currentDeptUsers.value) {
		if (draftSelected.value.some((r) => r.id === row.id)) {
			table.toggleRowSelection(row, true);
		}
	}
}

function removeUser(id: number) {
	const next = (props.modelValue || []).filter((uid) => uid !== id);
	emit('update:modelValue', next);
}

function clearAll() {
	emit('update:modelValue', []);
}

function removeDraftUser(id: number) {
	const removed = draftSelected.value.find((u) => u.id === id);
	draftSelected.value = draftSelected.value.filter((u) => u.id !== id);
	// 若该用户有所属部门，刷新其部门及祖先状态
	if (removed?.dept_id && deptNodeMap.has(removed.dept_id)) {
		refreshDeptStates(deptNodeMap.get(removed.dept_id)!);
	}
}

function clearDraft() {
	draftSelected.value = [];
}

async function openDialog() {
	await ensureUsersLoaded(props.modelValue || []);
	draftSelected.value = displaySelected.value
		.filter((u) => (props.modelValue || []).includes(u.id))
		.map((u) => ({ ...u }));
	deptKeyword.value = '';
	userKeyword.value = '';
	currentDeptId.value = null;
	currentDeptUsers.value = [];
	await loadDeptTree();
	// 初始化状态：清空旧状态，按已有已选用户重建叶子部门状态
	Object.keys(deptCheckState).forEach((k) => delete deptCheckState[Number(k)]);
	draftSelected.value.forEach((u) => {
		if (u.dept_id && deptNodeMap.has(u.dept_id)) {
			refreshDeptStates(deptNodeMap.get(u.dept_id)!);
		}
	});
	dialogVisible.value = true;
}

function onDialogClosed() {
	draftSelected.value = [];
	currentDeptUsers.value = [];
	currentDeptId.value = null;
	userKeyword.value = '';
	deptKeyword.value = '';
	Object.keys(deptCheckState).forEach((k) => delete deptCheckState[Number(k)]);
}

function confirmSelection() {
	const ids = draftSelected.value.map((r) => r.id);
	emit('update:modelValue', ids);
	displaySelected.value = draftSelected.value.map((r) => ({ ...r }));
	dialogVisible.value = false;
}
</script>

<style scoped lang="scss">
.org-user-picker {
	width: 100%;
}
.picker-row {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.picker-summary {
	flex: 1;
	min-width: 200px;
}
.selected-count-btn {
	font-weight: 600;
	padding: 8px 18px;
	box-shadow: 0 2px 10px rgba(var(--el-color-success-rgb), 0.4);
	border: none;
}
.selected-count-btn:hover,
.selected-count-btn:focus {
	box-shadow: 0 4px 14px rgba(var(--el-color-success-rgb), 0.5);
}
.selected-count-icon {
	margin-right: 4px;
	font-size: 15px;
}
.selected-count-num {
	display: inline-block;
	min-width: 1.2em;
	margin: 0 2px;
	font-size: 16px;
	font-weight: 700;
}
.picker-hint {
	margin: 6px 0 0;
	font-size: 12px;
	color: var(--el-text-color-secondary);
	line-height: 1.5;
}
.org-picker-body {
	display: flex;
	gap: 12px;
	height: 460px;
}
.org-picker-left,
.org-picker-mid,
.org-picker-right {
	display: flex;
	flex-direction: column;
	border: 1px solid var(--el-border-color);
	border-radius: 4px;
	padding: 10px;
}
.org-picker-left {
	width: 400px;
	flex-shrink: 0;
}
.org-picker-mid {
	flex: 1;
	min-width: 280px;
}
.org-picker-right {
	width: 260px;
}
.dept-search,
.user-search {
	margin-bottom: 8px;
}
.dept-tree {
	flex: 1;
	overflow-y: auto;
}
.dept-tree-node {
	display: flex;
	align-items: center;
	justify-content: space-between;
	width: 100%;
	padding: 2px 4px;
	border-radius: 4px;
	&--checked {
		background: rgba(64, 158, 255, 0.08);
	}
}
.node-checkbox {
	margin-right: 6px;
}
.node-label {
	flex: 1;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
	cursor: pointer;
	display: inline-flex;
	align-items: center;
	gap: 4px;
	.node-checked-mark {
		flex-shrink: 0;
		color: var(--el-color-primary);
		font-weight: 700;
	}
}
.node-select-btn {
	margin-left: 8px;
	padding: 4px 10px;
	font-size: 12px;
	background: var(--el-color-primary);
	border: none;
	color: #fff;
	border-radius: 4px;
	line-height: 1;
	transition: background 0.2s;
	&:hover,
	&:focus {
		background: var(--el-color-primary-light-3);
		color: #fff;
	}
}
.mid-mode-hint {
	display: flex;
	align-items: center;
	gap: 8px;
	margin-bottom: 6px;
	min-height: 20px;
}
.mode-tag {
	font-size: 12px;
	padding: 1px 8px;
	border-radius: 3px;
	&--global {
		background: rgba(64, 158, 255, 0.12);
		color: var(--el-color-primary);
	}
	&--dept {
		background: rgba(103, 194, 58, 0.12);
		color: #67c23a;
	}
	&--empty {
		background: #f1f5f9;
		color: #94a3b8;
	}
}
.user-pagination {
	display: flex;
	justify-content: flex-end;
	margin-top: 8px;
}
.selected-header {
	display: flex;
	justify-content: space-between;
	align-items: center;
	margin-bottom: 8px;
	font-size: 13px;
	font-weight: 600;
}
.dialog-footer-hint {
	float: left;
	line-height: 32px;
	font-size: 13px;
	color: var(--el-text-color-regular);
}
</style>
