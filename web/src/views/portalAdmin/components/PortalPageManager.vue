<template>
	<el-button :disabled="disabled" @click="open">门户维护</el-button>
	<PageDialog v-model="visible" title="门户维护" width="840px">
		<PageToolbar label="门户页面操作">
			<el-button type="primary" @click="openCreate()">新建专题</el-button>
			<el-button @click="load" :loading="loading">刷新页面列表</el-button>
		</PageToolbar>
		<PageState v-if="failed" kind="error" title="专题列表加载失败" action-label="重试" @action="load" />
		<PageTable v-else :rows="rows" label="门户页面" border :loading="loading" :scroll-hint="false">
			<el-table-column prop="name" label="页面" :min-width="compact ? 105 : 150" :show-overflow-tooltip="!compact">
				<template #default="{ row }">
					<span>{{ row.name }}</span>
					<div v-if="compact" class="topic-row-meta">
						<span>{{ row.code }}</span>
						<el-tag size="small" :type="statusType(row)">{{ statusLabel(row) }}</el-tag>
					</div>
				</template>
			</el-table-column>
			<el-table-column v-if="!compact" prop="code" label="标识" min-width="120" show-overflow-tooltip />
			<el-table-column v-if="!compact" label="发布状态" width="102">
				<template #default="{ row }">
					<el-tag :type="statusType(row)">{{ statusLabel(row) }}</el-tag>
				</template>
			</el-table-column>
			<el-table-column label="操作" :min-width="compact ? 124 : 250">
				<template #default="{ row }">
					<PageTableActions>
						<el-button link type="primary" @click="choose(row.code)">编辑草稿</el-button>
						<el-button v-if="row.has_release" link @click="openCreate(row)">复制</el-button>
						<el-button v-if="row.id" link @click="openSettings(row)">范围与状态</el-button>
						<el-button v-if="row.id && row.has_release && row.status === 1" link @click="visit(row.code)">查看正式页</el-button>
					</PageTableActions>
				</template>
			</el-table-column>
		</PageTable>
	</PageDialog>

	<PageDialog
		v-model="formVisible"
		:title="settings ? '专题范围与状态' : form.copy_from ? '复制正式页面' : '新建专题'"
		width="520px"
		:close-on-click-modal="!submitting"
		:close-on-press-escape="!submitting"
		:show-close="!submitting"
	>
		<el-form label-position="top" @submit.prevent="submit">
			<template v-if="settings">
				<el-form-item label="页面状态">
					<el-radio-group v-model="form.status">
						<el-radio :value="1">启用</el-radio>
						<el-radio :value="0">停用</el-radio>
					</el-radio-group>
				</el-form-item>
				<el-form-item label="可见范围">
					<el-select v-model="form.scope_type" aria-label="可见范围" @change="loadAudience">
						<el-option :value="3" label="所有登录用户" />
						<el-option :value="1" label="指定角色" />
						<el-option :value="2" label="指定部门及下级" />
					</el-select>
				</el-form-item>
				<el-form-item v-if="form.scope_type !== 3" label="可见对象">
					<el-select
						v-model="audience"
						aria-label="可见对象"
						multiple
						filterable
						collapse-tags
						:loading="audienceLoading"
						:placement="compact ? 'top-start' : 'bottom-start'"
					>
						<el-option v-for="option in options" :key="option.id" :value="option.id" :label="option.name" />
					</el-select>
				</el-form-item>
				<el-alert v-if="audienceFailed" title="可见对象加载失败，请重试" type="warning" :closable="false" />
				<el-button v-if="audienceFailed" link type="primary" @click="loadAudience">重试加载对象</el-button>
			</template>
			<template v-else>
				<el-alert v-if="form.copy_from" title="复制正式页面的排版、卡片和可见范围，生成独立草稿。" type="info" :closable="false" />
				<el-form-item label="页面名称">
					<el-input v-model="form.name" aria-label="页面名称" maxlength="64" placeholder="如 研发专题" />
				</el-form-item>
				<el-form-item label="页面标识">
					<el-input v-model="form.code" aria-label="页面标识" maxlength="48" placeholder="如 research-topic" />
				</el-form-item>
			</template>
			<el-alert v-if="error" :title="error" type="error" :closable="false" />
		</el-form>
		<template #footer>
			<el-button :disabled="submitting" @click="formVisible = false">取消</el-button>
			<el-button type="primary" :loading="submitting" :disabled="audienceLoading || audienceFailed" @click="submit">
				{{ settings ? '保存设置' : '创建草稿' }}
			</el-button>
		</template>
	</PageDialog>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue';
import { useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import { createPortalTopic, listPortalTopics, unwrapList, updatePortalTopic, type PortalTopic } from '/@/api/portal';
import { request } from '/@/utils/service';
import PageDialog from '/@/components/page/PageDialog.vue';
import PageState from '/@/components/page/PageState.vue';
import PageTable from '/@/components/page/PageTable.vue';
import PageTableActions from '/@/components/page/PageTableActions.vue';
import PageToolbar from '/@/components/page/PageToolbar.vue';
import { useCompactPage } from '/@/components/page/useCompactPage';

defineProps<{ disabled?: boolean }>();
const emit = defineEmits<{ (e: 'select', code: string): void; (e: 'changed', code: string): void }>();
const router = useRouter();
const compact = useCompactPage();
const visible = ref(false);
const loading = ref(false);
const failed = ref(false);
const topics = ref<PortalTopic[]>([]);
const rows = computed(() => [{ id: 0, name: '研发门户首页', code: 'home', status: 1, has_release: true }, ...topics.value]);
const formVisible = ref(false);
const submitting = ref(false);
const settings = ref<PortalTopic>();
const error = ref('');
const form = reactive({ name: '', code: '', copy_from: '', status: 1, scope_type: 3 });
const audience = ref<number[]>([]);
const options = ref<{ id: number; name: string }[]>([]);
const audienceLoading = ref(false);
const audienceFailed = ref(false);
let audienceSequence = 0;

function statusLabel(row: Pick<PortalTopic, 'status' | 'has_release'>) {
	return row.status === 0 ? '已停用' : row.has_release ? '已发布' : '待发布';
}

function statusType(row: Pick<PortalTopic, 'status' | 'has_release'>) {
	return row.status === 0 ? 'info' : row.has_release ? 'success' : 'warning';
}

async function load() {
	if (loading.value) return;
	loading.value = true;
	failed.value = false;
	try {
		const result = await listPortalTopics();
		topics.value = Array.isArray(result.data) ? result.data : [];
	} catch {
		failed.value = true;
	} finally {
		loading.value = false;
	}
}

function open() {
	visible.value = true;
	void load();
}

function choose(code: string) {
	visible.value = false;
	emit('select', code);
}

function visit(code: string) {
	visible.value = false;
	void router.push({ name: 'portalTopic', params: { code } });
}

function openCreate(source?: Pick<PortalTopic, 'code'>) {
	settings.value = undefined;
	Object.assign(form, { name: '', code: '', copy_from: source?.code || '', status: 1, scope_type: 3 });
	error.value = '';
	audienceLoading.value = false;
	audienceFailed.value = false;
	audienceSequence++;
	formVisible.value = true;
}

function openSettings(row: PortalTopic) {
	settings.value = row;
	Object.assign(form, { status: row.status, scope_type: row.scope_type });
	error.value = '';
	formVisible.value = true;
	void loadAudience();
}

async function loadAudience() {
	const scope = form.scope_type;
	const sequence = ++audienceSequence;
	options.value = [];
	audience.value = scope === settings.value?.scope_type ? [...(scope === 1 ? settings.value.target_role : settings.value.target_dept)] : [];
	audienceFailed.value = false;
	audienceLoading.value = scope !== 3;
	if (scope === 3) return;
	try {
		const response = await request({ url: scope === 1 ? '/api/system/role/all_role/' : '/api/system/dept/all_dept/', method: 'get' });
		if (sequence !== audienceSequence) return;
		options.value = unwrapList(response).map((item) => ({ id: Number(item.id), name: String(item.name || item.label || item.id) }));
	} catch {
		if (sequence === audienceSequence) audienceFailed.value = true;
	} finally {
		if (sequence === audienceSequence) audienceLoading.value = false;
	}
}

async function submit() {
	if (submitting.value || audienceLoading.value || audienceFailed.value) return;
	error.value = '';
	const target = settings.value;
	const name = form.name.trim();
	const code = form.code.trim();
	if (!target && (!name || !/^[a-z][a-z0-9-]{1,47}$/.test(code) || code === 'home')) {
		error.value = '请填写名称及 2–48 位页面标识，标识以小写字母开头，可含数字和短横线。';
		return;
	}
	if (target && form.scope_type !== 3 && !audience.value.length) {
		error.value = '请至少选择一个可见对象。';
		return;
	}
	submitting.value = true;
	try {
		if (target) {
			await updatePortalTopic(target.id, {
				status: form.status,
				scope_type: form.scope_type,
				target_role: form.scope_type === 1 ? audience.value : [],
				target_dept: form.scope_type === 2 ? audience.value : [],
			});
			ElMessage.success('专题设置已保存');
			emit('changed', target.code);
			await load();
		} else {
			await createPortalTopic({ name, code, copy_from: form.copy_from || undefined });
			ElMessage.success('专题草稿已创建');
			choose(code);
		}
		formVisible.value = false;
	} catch {
		error.value = target ? '设置保存失败，请检查权限或稍后重试。' : '专题创建失败，请检查页面标识是否已使用及操作权限。';
	} finally {
		submitting.value = false;
	}
}
</script>

<style scoped lang="scss">
.topic-row-meta {
	display: flex;
	flex-wrap: wrap;
	align-items: center;
	gap: var(--dms-space-1);
	color: var(--dms-text-secondary);
	font-size: var(--dms-font-sm);
	overflow-wrap: anywhere;
}
</style>
