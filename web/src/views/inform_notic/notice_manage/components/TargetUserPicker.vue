<template>
	<div class="target-user-picker">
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
					<el-table-column label="操作" width="56" align="center" fixed="right">
						<template #default="{ row }">
							<el-button text type="danger" :icon="Close" circle @click="removeUser(row.id)" />
						</template>
					</el-table-column>
				</el-table>
			</el-popover>
			<el-button v-if="modelValue.length" text type="danger" @click="clearAll">清空</el-button>
		</div>
		<p class="picker-hint">在弹窗中按关键词搜索，分页勾选；翻页后已选用户会保留。</p>

		<el-dialog
			v-model="dialogVisible"
			title="选择目标用户"
			width="min(820px, 96vw)"
			append-to-body
			destroy-on-close
			:close-on-click-modal="false"
			@closed="onDialogClosed"
		>
			<div class="dialog-toolbar">
				<el-input
					v-model="searchKeyword"
					clearable
					placeholder="姓名、账号、部门等关键词"
					class="dialog-search"
					@clear="onSearch"
					@keyup.enter="onSearch"
					@input="onSearchInput"
				>
					<template #append>
						<el-button :icon="Search" @click="onSearch" />
					</template>
				</el-input>
			</div>

			<el-table
				ref="tableRef"
				v-loading="loading"
				:data="tableRows"
				border
				stripe
				size="small"
				row-key="id"
				max-height="360"
				@selection-change="onSelectionChange"
			>
				<el-table-column type="selection" :reserve-selection="true" width="48" align="center" />
				<el-table-column prop="name" label="姓名" width="110" show-overflow-tooltip />
				<el-table-column prop="username" label="账号" min-width="120" show-overflow-tooltip />
				<el-table-column prop="dept_name" label="部门" min-width="140" show-overflow-tooltip />
			</el-table>

			<div class="dialog-pagination">
				<el-pagination
					v-model:current-page="page"
					:page-size="PAGE_SIZE"
					:total="total"
					small
					background
					layout="total, prev, pager, next"
					@current-change="loadPage"
				/>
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
import { computed, nextTick, ref, watch } from 'vue';
import type { TableInstance } from 'element-plus';
import { Close, Search, UserFilled } from '@element-plus/icons-vue';
import { GetList as getUserList, GetObj as getUserObj } from '/@/views/system/user/api';

export type TargetUserRow = {
	id: number;
	name?: string;
	username?: string;
	dept_name?: string;
};

const props = defineProps<{
	modelValue: number[];
}>();

const emit = defineEmits<{
	(e: 'update:modelValue', value: number[]): void;
}>();

const PAGE_SIZE = 10;

const dialogVisible = ref(false);
const searchKeyword = ref('');
const loading = ref(false);
const tableRows = ref<TargetUserRow[]>([]);
const page = ref(1);
const total = ref(0);
const tableRef = ref<TableInstance>();

const userCache = new Map<number, TargetUserRow>();
const displaySelected = ref<TargetUserRow[]>([]);
const draftSelected = ref<TargetUserRow[]>([]);

let searchTimer: ReturnType<typeof setTimeout> | null = null;

const summaryText = computed(() => {
	const ids = props.modelValue || [];
	if (!ids.length) return '';
	const rows = displaySelected.value.filter((u) => ids.includes(u.id));
	if (rows.length && rows.length <= 3) {
		return rows.map((u) => u.name || u.username || `用户#${u.id}`).join('、');
	}
	return `已选 ${ids.length} 人`;
});

function normalizeUser(raw: any): TargetUserRow {
	return {
		id: Number(raw.id),
		name: raw.name,
		username: raw.username,
		dept_name: raw.dept_name || raw.dept__name || '',
	};
}

function cacheUser(user: TargetUserRow) {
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

function removeUser(id: number) {
	const next = (props.modelValue || []).filter((uid) => uid !== id);
	emit('update:modelValue', next);
}

function clearAll() {
	emit('update:modelValue', []);
}

function openDialog() {
	draftSelected.value = displaySelected.value
		.filter((u) => (props.modelValue || []).includes(u.id))
		.map((u) => ({ ...u }));
	searchKeyword.value = '';
	page.value = 1;
	dialogVisible.value = true;
	void loadPage(1);
}

function onDialogClosed() {
	draftSelected.value = [];
	tableRows.value = [];
	searchKeyword.value = '';
}

function onSearchInput() {
	if (searchTimer) clearTimeout(searchTimer);
	searchTimer = setTimeout(() => void loadPage(1), 350);
}

function onSearch() {
	page.value = 1;
	void loadPage(1);
}

async function loadPage(p = page.value) {
	loading.value = true;
	try {
		const res: any = await getUserList({
			page: p,
			limit: PAGE_SIZE,
			search: searchKeyword.value?.trim() || undefined,
		} as any);
		tableRows.value = (res.data || []).map((u: any) => {
			const row = normalizeUser(u);
			cacheUser(row);
			return row;
		});
		total.value = res.total ?? 0;
		page.value = p;
		await syncTableSelection();
	} finally {
		loading.value = false;
	}
}

function onSelectionChange(changed: TargetUserRow[]) {
	const currentPageIds = new Set(tableRows.value.map((r) => r.id));
	const changedIds = new Set(changed.map((r) => r.id));

	for (const row of changed) {
		if (!draftSelected.value.some((r) => r.id === row.id)) {
			draftSelected.value.push({ ...row });
			cacheUser(row);
		}
	}

	draftSelected.value = draftSelected.value.filter((row) => {
		if (!currentPageIds.has(row.id)) return true;
		return changedIds.has(row.id);
	});
}

async function syncTableSelection() {
	await nextTick();
	const table = tableRef.value;
	if (!table) return;
	table.clearSelection();
	for (const row of tableRows.value) {
		if (draftSelected.value.some((r) => r.id === row.id)) {
			table.toggleRowSelection(row, true);
		}
	}
}

function confirmSelection() {
	const ids = draftSelected.value.map((r) => r.id);
	emit('update:modelValue', ids);
	displaySelected.value = draftSelected.value.map((r) => ({ ...r }));
	dialogVisible.value = false;
}
</script>

<style scoped lang="scss">
.target-user-picker {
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
.dialog-toolbar {
	margin-bottom: 10px;
}
.dialog-search {
	width: 100%;
}
.dialog-pagination {
	display: flex;
	justify-content: flex-end;
	margin-top: 10px;
}
.dialog-footer-hint {
	float: left;
	line-height: 32px;
	font-size: 13px;
	color: var(--el-text-color-regular);
}
</style>
