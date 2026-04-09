<template>
	<el-drawer
		:model-value="modelValue"
		:title="`授权管理 — ${assistantName || 'AI 助手'}`"
		size="min(920px, 96vw)"
		destroy-on-close
		@update:model-value="emit('update:modelValue', $event)"
	>
		<div v-loading="loading" class="auth-scope-wrap">
			<el-descriptions v-if="scope" :column="2" border size="small" class="mb-4">
				<el-descriptions-item label="授权方式">
					{{ targetTypeLabel(scope.target_type) }}
				</el-descriptions-item>
				<el-descriptions-item label="已展开用户数">
					{{ scope.user_total }}
				</el-descriptions-item>
			</el-descriptions>

			<template v-if="scope && Number(scope.target_type) === 1 && scope.roles?.length">
				<div class="section-title">已选角色</div>
				<el-table :data="scope.roles" border stripe size="small" class="mb-4">
					<el-table-column prop="name" label="角色名称" min-width="120" />
					<el-table-column prop="key" label="权限标识" min-width="140" show-overflow-tooltip />
					<el-table-column label="操作" width="100" fixed="right">
						<template #default="{ row }">
							<el-button type="danger" link size="small" @click="onRevokeRole(row)">撤销</el-button>
						</template>
					</el-table-column>
				</el-table>
			</template>

			<template v-if="scope && Number(scope.target_type) === 2 && scope.depts?.length">
				<div class="section-title">已选部门</div>
				<el-table :data="scope.depts" border stripe size="small" class="mb-4">
					<el-table-column prop="name" label="部门名称" min-width="160" />
					<el-table-column label="操作" width="100" fixed="right">
						<template #default="{ row }">
							<el-button type="danger" link size="small" @click="onRevokeDept(row)">撤销</el-button>
						</template>
					</el-table-column>
				</el-table>
			</template>

			<div class="section-title">已授权用户（中间表 / 用于实际可见性）</div>
			<p v-if="scope && Number(scope.target_type) !== 0" class="hint">
				按角色或部门授权时，下列为已展开的用户；单独撤销用户后，若再次保存助手表单会按角色/部门重新展开。
			</p>
			<el-table v-if="scope" :data="scope.users" border stripe size="small">
				<el-table-column prop="name" label="姓名" width="120" />
				<el-table-column prop="username" label="账号" min-width="120" show-overflow-tooltip />
				<el-table-column prop="dept_name" label="部门" min-width="140" show-overflow-tooltip />
				<el-table-column label="操作" width="100" fixed="right">
					<template #default="{ row }">
						<el-button type="danger" link size="small" @click="onRevokeUser(row)">撤销</el-button>
					</template>
				</el-table-column>
			</el-table>
			<div v-if="scope && scope.user_total > 0" class="pager">
				<el-pagination
					:current-page="userPage"
					:page-size="userLimit"
					:total="scope.user_total"
					layout="total, prev, pager, next"
					small
					@current-change="onUserPageChange"
				/>
			</div>
		</div>
	</el-drawer>
</template>

<script lang="ts" setup>
import { ref, watch } from 'vue';
import { ElMessageBox } from 'element-plus';
import { errorNotification, successNotification } from '/@/utils/message';
import * as api from './api';

export interface AuthScopePayload {
	assistant_id: number;
	assistant_name: string;
	target_type: number;
	roles: any[];
	depts: any[];
	users: any[];
	user_total: number;
	user_page: number;
	user_limit: number;
}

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
const userPage = ref(1);
const userLimit = ref(20);

function targetTypeLabel(t: number) {
	const m: Record<number, string> = {
		0: '按用户',
		1: '按角色',
		2: '按部门',
		3: '全员（历史）',
	};
	return m[Number(t)] ?? String(t);
}

async function loadScope() {
	if (!props.assistantId) return;
	loading.value = true;
	try {
		const res: any = await api.GetAuthScope(props.assistantId, {
			page: userPage.value,
			limit: userLimit.value,
		});
		scope.value = res?.data ?? null;
		if (scope.value?.user_limit) {
			userLimit.value = scope.value.user_limit;
		}
		if (scope.value?.user_page) {
			userPage.value = scope.value.user_page;
		}
	} catch {
		scope.value = null;
	} finally {
		loading.value = false;
	}
}

function onUserPageChange(p: number) {
	userPage.value = p;
	void loadScope();
}

async function doRevoke(revoke_type: 'user' | 'role' | 'dept', ids: number[], label: string) {
	if (!props.assistantId) return;
	try {
		await ElMessageBox.confirm(`确定要撤销：${label}？`, '撤销授权', { type: 'warning' });
	} catch {
		return;
	}
	try {
		await api.RevokeAuth(props.assistantId, { revoke_type, ids });
		successNotification('已撤销');
		emit('refreshed');
		await loadScope();
	} catch (e: any) {
		errorNotification(e?.msg || e?.message || '撤销失败');
	}
}

function onRevokeUser(row: { id: number; name?: string }) {
	void doRevoke('user', [row.id], `用户「${row.name || row.id}」`);
}

function onRevokeRole(row: { id: number; name?: string }) {
	void doRevoke('role', [row.id], `角色「${row.name || row.id}」`);
}

function onRevokeDept(row: { id: number; name?: string }) {
	void doRevoke('dept', [row.id], `部门「${row.name || row.id}」`);
}

watch(
	() => [props.modelValue, props.assistantId] as const,
	([open, id]) => {
		if (open && id) {
			userPage.value = 1;
			void loadScope();
		} else if (!open) {
			scope.value = null;
		}
	}
);
</script>

<style scoped>
.auth-scope-wrap {
	padding: 0 4px 16px;
	min-height: 120px;
}
.section-title {
	font-weight: 600;
	margin: 0 0 8px;
	font-size: 14px;
}
.mb-4 {
	margin-bottom: 16px;
}
.hint {
	color: var(--el-text-color-secondary);
	font-size: 12px;
	margin: 0 0 8px;
	line-height: 1.5;
}
.pager {
	margin-top: 12px;
	display: flex;
	justify-content: flex-end;
}
</style>
