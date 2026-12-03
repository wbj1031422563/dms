<template>
	<PageShell title="页面引导管理" description="先保存草稿与步骤，再在目标页面预览，确认后发布。已发布引导需先下线才能编辑。">
		<template #actions
			><el-button :loading="loading || capabilitiesLoading" @click="load">刷新</el-button
			><el-button v-if="caps.create" type="primary" data-guide="page-guide-create" @click="openEdit()">新建引导</el-button></template
		>
		<PageSection label="引导列表" data-guide="page-guide-list">
			<PageToolbar label="引导筛选">
				<el-input v-model="keyword" clearable placeholder="搜索名称、标识或路由" class="pg-search" @keyup.enter="search" />
				<el-select v-model="status" clearable placeholder="全部发布状态" class="pg-status" @change="search"
					><el-option label="已发布" value="yes" /><el-option label="草稿" value="no"
				/></el-select>
				<el-button type="primary" @click="search">查询</el-button><el-button @click="resetSearch">重置</el-button>
				<template #actions
					><span v-if="capabilitiesLoading" class="pg-tip" role="status">正在读取操作权限…</span
					><span v-else-if="capabilitiesFailed" class="pg-tip" role="alert">操作权限读取失败，请刷新后重试</span
					><span v-else class="pg-tip">{{ failed ? '总数暂不可用' : `共 ${total} 条` }}</span></template
				>
			</PageToolbar>
			<p v-if="filtersPending" class="pg-tip" role="status">筛选条件已修改，点击查询后生效</p>
			<PageTable
				:rows="tours"
				:loading="loading"
				:error="failed"
				label="引导列表"
				error-title="引导列表加载失败"
				border
				class="pg-table"
				@retry="load"
			>
				<template #empty><PageState title="暂无匹配的引导" action-label="清空筛选" @action="resetSearch" /></template>
				<el-table-column prop="name" label="名称" min-width="150" show-overflow-tooltip />
				<el-table-column prop="code" label="标识" min-width="140" show-overflow-tooltip />
				<el-table-column prop="route" label="生效路由" min-width="150" show-overflow-tooltip />
				<el-table-column label="步骤" width="75"
					><template #default="{ row }">{{ row.steps_count }}</template></el-table-column
				>
				<el-table-column label="配置状态" min-width="150"
					><template #default="{ row }"
						><el-tag :type="row.configuration_errors?.length ? 'warning' : 'success'">{{
							row.configuration_errors?.length ? row.configuration_errors[0] : '待预览确认目标'
						}}</el-tag></template
					></el-table-column
				>
				<el-table-column label="发布" width="90"
					><template #default="{ row }"
						><el-switch
							:model-value="row.is_enabled"
							:disabled="loading || !caps.edit || savingId === row.id"
							@change="(value) => toggle(row, !!value)" /></template
				></el-table-column>
				<el-table-column label="操作" width="268" :fixed="compact ? false : 'right'">
					<template #default="{ row }"
						><PageTableActions :disabled="loading || capabilitiesLoading || savingId === row.id">
							<el-button size="small" :disabled="!caps.edit || row.is_enabled" @click="openEdit(row)">编辑</el-button>
							<el-button size="small" type="primary" :disabled="!caps.steps && !caps.preview" @click="openSteps(row)">步骤</el-button>
							<el-button size="small" :disabled="!caps.preview || !row.steps_count" @click="preview(row)">预览</el-button>
							<el-button size="small" type="warning" :disabled="!caps.reset" @click="reset(row)">重新推送</el-button>
							<el-button size="small" type="danger" :disabled="!caps.delete" @click="remove(row)">删除</el-button>
						</PageTableActions></template
					>
				</el-table-column>
			</PageTable>
			<PagePagination
				:page="page"
				:page-size="pageSize"
				:total="total"
				:disabled="loading || failed"
				:unavailable="failed"
				label="引导分页"
				@change="guideList.changePage"
			/>
		</PageSection>
		<PageDialog v-model="editVisible" :title="editing ? '编辑引导草稿' : '新建引导草稿'" width="560px" destroy-on-close>
			<SchemaForm ref="formRef" v-model="form" :schema="tourSchema" />
			<template #footer
				><el-button @click="editVisible = false">取消</el-button
				><el-button type="primary" :loading="saving" @click="saveTour">保存草稿</el-button></template
			>
		</PageDialog>
		<PageDialog v-model="stepsVisible" :title="`步骤编辑：${current?.name || ''}`" width="900px" destroy-on-close :before-close="closeSteps">
			<el-alert v-if="readOnly" title="当前为只读查看。编辑已发布引导前请先下线。" type="warning" :closable="false" />
			<p class="pg-tip">点选结果会先合并到当前编辑区，仍需点击“保存步骤”才会写入服务器；选择器在此仅检查语法，请保存后在目标页面预览，检查实际可见性与唯一性。</p>
			<PageState v-if="!stepForm.length" title="还没有引导步骤" />
			<article v-for="(step, i) in stepForm" :key="i" class="pg-step-item">
				<header class="pg-step-header">
					<strong>第 {{ i + 1 }} 步</strong>
					<div class="pg-actions">
						<el-button size="small" :disabled="stepsLocked || i === 0" :aria-label="`上移第${i + 1}步`" @click="move(i, -1)">上移</el-button>
						<el-button size="small" :disabled="stepsLocked || i === stepForm.length - 1" :aria-label="`下移第${i + 1}步`" @click="move(i, 1)"
							>下移</el-button
						>
						<el-button size="small" type="danger" :disabled="stepsLocked" @click="stepForm.splice(i, 1)">删除步骤</el-button>
					</div>
				</header>
				<el-form label-position="top" :disabled="stepsLocked"
					><div class="pg-step-grid">
						<el-form-item label="目标选择器"
							><el-input v-model="step.target" maxlength="256" placeholder="如 [data-guide=page-guide-create]"
						/></el-form-item>
						<el-form-item label="步骤路由"
							><el-input v-model="step.route" maxlength="256" placeholder="留空继承上一步页面，首步使用入口页"
						/></el-form-item>
						<el-form-item label="标题"><el-input v-model="step.title" maxlength="64" placeholder="步骤标题" /></el-form-item>
						<el-form-item label="说明"
							><el-input v-model="step.description" type="textarea" :rows="2" maxlength="2000" placeholder="告诉用户下一步如何操作"
						/></el-form-item>
						<el-form-item label="跨页方式">
							<el-checkbox v-model="step.follow_target">点击高亮目标后继续</el-checkbox>
							<span v-if="step.follow_target" class="pg-tip">请选择站内导航按钮或链接，并为紧接的下一步填写跳转后的路由。</span>
						</el-form-item></div
				></el-form>
				<div class="pg-actions">
					<el-tag v-if="step.anchor_text" type="info">文本锚点：{{ step.anchor_text }}</el-tag
					><el-tag v-if="step.anchor_src" type="info">图片锚点：{{ step.anchor_src }}</el-tag>
				</div>
			</article>
			<el-alert v-if="stepErrors.length" :title="stepErrors[0]" type="error" :closable="false" />
			<PageToolbar label="步骤操作"
				><el-button :disabled="stepsLocked || stepForm.length >= MAX_GUIDE_STEPS" @click="stepForm.push(newGuideStep())">添加步骤</el-button
				><span class="pg-tip">{{ stepForm.length }} / 40 步</span>
				<el-tag v-if="stepsDirty" type="warning" size="small">有未保存修改</el-tag>
				<el-tag v-else-if="stepForm.length" type="success" size="small">步骤已保存</el-tag>
				<el-input v-model="pickRoute" class="pg-search" placeholder="点选页面，如 /home" /><el-button
					type="primary"
					:disabled="stepsLocked"
					@click="openPicker"
					>进入点选模式</el-button
				>
			</PageToolbar>
			<template #footer
				><el-button :disabled="savingSteps" @click="closeSteps()">关闭</el-button
				><el-button :disabled="savingSteps || !current?.steps_count || !caps.preview" @click="current && preview(current)">预览已保存步骤</el-button
				><el-button
					type="primary"
					:disabled="readOnly || !!stepErrors.length || !stepsDirty"
					:loading="savingSteps"
					:title="stepErrors.length ? stepErrors[0] : stepsDirty ? '保存当前步骤修改' : '当前没有未保存修改'"
					@click="saveSteps"
					>{{ savingSteps ? '正在保存…' : stepsDirty ? '保存步骤' : '步骤已保存' }}</el-button
				></template
			>
		</PageDialog>
		<PageDialog v-model="pickerVisible" title="点选引导区域" fullscreen destroy-on-close @closed="clearPick">
			<iframe v-if="pickerUrl" ref="pickerFrame" :src="pickerUrl" class="pg-frame" title="引导区域点选页面" />
			<template #footer><el-button @click="pickerVisible = false">关闭点选</el-button></template>
		</PageDialog>
		<PageDialog v-model="previewVisible" title="已保存引导的真实页面预览" fullscreen destroy-on-close>
			<p class="pg-tip">预览不记录用户完成状态；切换页面后仍保持预览模式。</p>
			<el-alert v-if="previewDiagnostics.length" :title="previewDiagnostics.join('；')" type="info" :closable="false" />
			<iframe v-if="previewUrl" ref="previewFrame" :src="previewUrl" class="pg-frame" title="引导预览页面" />
			<template #footer><el-button @click="previewVisible = false">关闭预览</el-button></template>
		</PageDialog>
	</PageShell>
</template>

<script setup lang="ts" name="pageGuideAdmin">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import {
	listGuides,
	guideCapabilities,
	saveGuide,
	saveGuideSteps,
	resetGuide,
	deleteGuide,
	type GuideStep,
	type GuideTour,
	type GuideCapabilities,
} from '/@/api/pageGuides';
import PageShell from '/@/components/page/PageShell.vue';
import PageSection from '/@/components/page/PageSection.vue';
import PageToolbar from '/@/components/page/PageToolbar.vue';
import PageState from '/@/components/page/PageState.vue';
import PageDialog from '/@/components/page/PageDialog.vue';
import PageTable from '/@/components/page/PageTable.vue';
import PagePagination from '/@/components/page/PagePagination.vue';
import PageTableActions from '/@/components/page/PageTableActions.vue';
import { usePagedList } from '/@/components/page/usePagedList';
import SchemaForm from '/@/components/lowcode/SchemaForm.vue';
import { useCompactPage } from '/@/components/page/useCompactPage';
import { guideRouteError, guideStepErrors, guideSessionId, MAX_GUIDE_STEPS, newGuideStep } from '/@/utils/pageGuide';

const compact = useCompactPage();
const keyword = ref(''),
	status = ref('');
const caps = ref<GuideCapabilities>({ create: false, edit: false, steps: false, reset: false, delete: false, preview: false });
const capabilitiesLoading = ref(true),
	capabilitiesFailed = ref(false);
const saving = ref(false),
	savingId = ref<number>(),
	savingSteps = ref(false);
function queryFilters() {
	return { search: keyword.value.trim(), is_enabled: status.value ? status.value === 'yes' : undefined };
}
const guideList = usePagedList<GuideTour, ReturnType<typeof queryFilters>>({
	initialFilters: queryFilters(),
	fetch: async (query) => {
		const result = await listGuides(query);
		return { rows: result.data, total: result.total as number };
	},
});
const { rows: tours, total, page, pageSize, loading, failed } = guideList;
const filtersPending = computed(() => JSON.stringify(queryFilters()) !== JSON.stringify(guideList.applied.value));
let permissionsRequest = 0;
async function refreshCapabilities() {
	const id = ++permissionsRequest;
	capabilitiesLoading.value = true;
	capabilitiesFailed.value = false;
	try {
		const result = await guideCapabilities();
		if (id === permissionsRequest) caps.value = result.data;
	} catch {
		if (id === permissionsRequest) {
			caps.value = { create: false, edit: false, steps: false, reset: false, delete: false, preview: false };
			capabilitiesFailed.value = true;
		}
	} finally {
		if (id === permissionsRequest) capabilitiesLoading.value = false;
	}
}
function load() {
	void refreshCapabilities();
	return guideList.reload();
}
function search() {
	void guideList.search(queryFilters());
}
function resetSearch() {
	keyword.value = '';
	status.value = '';
	search();
}
const editVisible = ref(false),
	editing = ref<GuideTour>();
const form = ref<Record<string, any>>({}),
	formRef = ref<InstanceType<typeof SchemaForm>>();
const tourSchema = {
	name: { type: 'string', label: '名称', required: true, placeholder: '如：首页新手引导' },
	code: { type: 'string', label: '唯一标识', required: true, placeholder: '如 home_guide' },
	route: { type: 'string', label: '生效路由', default: '*', required: true, note: '站内 path 前缀；* 表示全局。/home 不匹配 /home-other。' },
	sort: { type: 'int', label: '排序', default: 1, min: 1, max: 9999 },
};
function openEdit(row?: GuideTour) {
	editing.value = row;
	form.value = row ? { name: row.name, code: row.code, route: row.route, sort: row.sort } : {};
	editVisible.value = true;
}
async function saveTour() {
	if (!formRef.value?.sync()) return;
	if (String(form.value.name).length > 64 || String(form.value.code).length > 64) {
		ElMessage.warning('名称和标识最多 64 字');
		return;
	}
	const invalid = guideRouteError(String(form.value.route), false, true);
	if (invalid) {
		ElMessage.warning(invalid);
		return;
	}
	saving.value = true;
	try {
		await saveGuide(editing.value?.id, { ...form.value, ...(editing.value ? { base_revision: editing.value.revision } : { is_enabled: false }) });
		editVisible.value = false;
		ElMessage.success('草稿已保存');
		await load();
	} catch {
		ElMessage.warning('保存失败；如配置已更新，请刷新列表后重新编辑');
	} finally {
		saving.value = false;
	}
}
async function toggle(row: GuideTour, enabled: boolean) {
	if (enabled && row.configuration_errors?.length) {
		ElMessage.warning(row.configuration_errors[0]);
		return;
	}
	if (enabled) {
		try {
			await ElMessageBox.confirm(`发布「${row.name}」前，请确认已在目标页面预览并检查 ${row.steps_count} 个步骤。`, '发布引导');
		} catch {
			return;
		}
	}
	savingId.value = row.id;
	try {
		await saveGuide(row.id, { is_enabled: enabled, base_revision: row.revision });
		await load();
		ElMessage.success(enabled ? '引导已发布' : '已下线，可编辑草稿');
	} catch {
		ElMessage.warning('操作未成功，请刷新配置后重试');
	} finally {
		savingId.value = undefined;
	}
}
const stepsVisible = ref(false),
	current = ref<GuideTour>(),
	stepForm = ref<GuideStep[]>([]),
	savedSteps = ref('');
const readOnly = computed(() => !!current.value?.is_enabled || !caps.value.steps);
const stepsLocked = computed(() => readOnly.value || savingSteps.value);
const stepErrors = computed(() => guideStepErrors(stepForm.value));
const stepsDirty = computed(() => JSON.stringify(stepForm.value) !== savedSteps.value);
function openSteps(row: GuideTour) {
	current.value = row;
	stepForm.value = (row.steps || []).map((step) => ({ ...step, follow_target: step.follow_target ?? false }));
	savedSteps.value = JSON.stringify(stepForm.value);
	pickRoute.value = row.route !== '*' ? row.route : '/home';
	stepsVisible.value = true;
}
function move(index: number, delta: number) {
	const [step] = stepForm.value.splice(index, 1);
	stepForm.value.splice(index + delta, 0, step);
}
async function closeSteps(done?: () => void) {
	if (savingSteps.value) return;
	if (stepsDirty.value) {
		try {
			await ElMessageBox.confirm('尚有未保存的步骤，关闭后将丢弃这些修改。', '关闭步骤编辑');
		} catch {
			return;
		}
	}
	if (done) done();
	else stepsVisible.value = false;
}
async function saveSteps() {
	if (!current.value || stepsLocked.value || stepErrors.value.length || !stepsDirty.value) return;
	savingSteps.value = true;
	try {
		const result = await saveGuideSteps(current.value, stepForm.value);
		current.value = result.data;
		stepForm.value = result.data.steps.map((step) => ({ ...step, follow_target: step.follow_target ?? false }));
		savedSteps.value = JSON.stringify(stepForm.value);
		ElMessage.success('步骤已保存，可预览确认目标');
	} catch (error: any) {
		const message = error?.response?.data?.msg || error?.msg || '当前编辑内容已保留，请检查网络或刷新后重试';
		ElMessage.warning(`保存失败：${message}`);
		return;
	} finally {
		savingSteps.value = false;
	}
	if (!(await guideList.reload()) && failed.value) ElMessage.warning('步骤已保存，但列表刷新失败，请稍后刷新');
}
async function reset(row: GuideTour) {
	try {
		await ElMessageBox.confirm(`清空「${row.name}」的播放记录，用户将再次收到引导。`, '重新推送');
		await resetGuide(row.id);
		ElMessage.success('已重新推送');
	} catch {
		/* 取消或接口失败由请求层提示 */
	}
}
async function remove(row: GuideTour) {
	try {
		await ElMessageBox.confirm(`删除「${row.name}」？`, '删除引导');
		await deleteGuide(row.id);
		await load();
	} catch {
		/* 请求层统一提示 */
	}
}

const pickerVisible = ref(false),
	previewVisible = ref(false),
	pickerUrl = ref(''),
	previewUrl = ref(''),
	pickRoute = ref('/home');
const pickerFrame = ref<HTMLIFrameElement>(),
	previewFrame = ref<HTMLIFrameElement>();
const previewDiagnostics = ref<string[]>([]);
let pickSession = '',
	previewSession = '',
	poll: ReturnType<typeof setInterval> | undefined;
function makeUrl(path: string, query: Record<string, string>) {
	return location.origin + '/#' + path + '?' + new URLSearchParams(query).toString();
}
function openPicker() {
	const path = pickRoute.value.trim();
	const error = guideRouteError(path);
	if (error) {
		ElMessage.warning(error);
		return;
	}
	clearPick();
	pickSession = guideSessionId();
	sessionStorage.removeItem('pageGuidePick:' + pickSession);
	pickerUrl.value = makeUrl(path, { guidePick: '1', guideSession: pickSession });
	pickerVisible.value = true;
	poll = setInterval(() => {
		const value = sessionStorage.getItem('pageGuidePick:' + pickSession);
		if (value) {
			try {
				applyPick(JSON.parse(value));
			} catch {
				ElMessage.warning('点选结果无效，请重新点选');
			}
		}
	}, 500);
}
function clearPick() {
	clearInterval(poll);
	if (pickSession) sessionStorage.removeItem('pageGuidePick:' + pickSession);
}
function applyPick(data: { session?: string; steps?: GuideStep[] | null }) {
	if (!pickerVisible.value || data.session !== pickSession || readOnly.value) return;
	if (data.steps === null) {
		pickerVisible.value = false;
		clearPick();
		return;
	}
	if (
		!Array.isArray(data.steps) ||
		data.steps.length > 40 ||
		data.steps.some(
			(step) =>
				!step ||
				typeof step.target !== 'string' ||
				typeof step.route !== 'string' ||
				['title', 'description', 'anchor_text', 'anchor_src'].some(
					(key) =>
						(step as unknown as Record<string, unknown>)[key] !== undefined && typeof (step as unknown as Record<string, unknown>)[key] !== 'string'
				)
		)
	)
		return;
	const incoming = data.steps.map((step) => ({ ...newGuideStep(), ...step, follow_target: false }));
	if (guideStepErrors(incoming).length) {
		ElMessage.warning('点选结果包含无效步骤');
		return;
	}
	const keys = new Set(stepForm.value.map((step) => step.route + '|' + step.target));
	for (const step of incoming)
		if (!keys.has(step.route + '|' + step.target) && stepForm.value.length < 40) {
			stepForm.value.push(step);
			keys.add(step.route + '|' + step.target);
		}
	pickerVisible.value = false;
	clearPick();
	ElMessage.success('已合并点选区域；请继续点击“保存步骤”写入服务器');
}
function preview(row: GuideTour) {
	const firstRoute = row.steps[0]?.route || (row.route !== '*' ? row.route : '/home');
	if (guideRouteError(firstRoute)) {
		ElMessage.warning('目标路由不合法');
		return;
	}
	previewSession = guideSessionId();
	previewDiagnostics.value = [];
	previewUrl.value = makeUrl(firstRoute, { guidePreview: String(row.id), guideSession: previewSession });
	previewVisible.value = true;
}
function onMessage(event: MessageEvent) {
	if (event.origin !== location.origin) return;
	if (pickerVisible.value && event.source === pickerFrame.value?.contentWindow && event.data?.type === 'page-guide-picked') applyPick(event.data);
	if (
		previewVisible.value &&
		event.source === previewFrame.value?.contentWindow &&
		event.data?.type === 'page-guide-diagnostics' &&
		event.data.session === previewSession &&
		Array.isArray(event.data.findings)
	) {
		previewDiagnostics.value = event.data.findings
			.slice(0, 40)
			.filter((item: { index?: number; status?: string } | null) => item && typeof item.index === 'number' && typeof item.status === 'string')
			.map((item: { index: number; status: string }) => `第 ${item.index} 步：${item.status.slice(0, 100)}`);
	}
}
watch(pickerVisible, (value) => {
	if (!value) clearPick();
});
onMounted(() => {
	window.addEventListener('message', onMessage);
	void load();
});
onBeforeUnmount(() => {
	permissionsRequest++;
	clearPick();
	window.removeEventListener('message', onMessage);
});
</script>

<style scoped lang="scss">
.pg-search {
	width: var(--dms-page-control-wide);
	max-width: 100%;
}
.pg-status {
	width: var(--dms-page-control-width);
}
.pg-tip {
	color: var(--dms-text-secondary);
	font-size: var(--dms-font-sm);
	overflow-wrap: anywhere;
}
.pg-table {
	margin-top: var(--dms-space-4);
	width: 100%;
}
.pg-actions,
.pg-step-header {
	display: flex;
	align-items: center;
	gap: var(--dms-space-2);
	flex-wrap: wrap;
}
.pg-actions :deep(.el-button + .el-button) {
	margin-left: 0;
}
.pg-step-header {
	justify-content: space-between;
	margin-bottom: var(--dms-space-3);
}
.pg-step-item {
	padding: var(--dms-space-4);
	margin-bottom: var(--dms-space-3);
	background: var(--dms-page-bg);
	border-radius: var(--dms-radius-md);
}
.pg-step-grid {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: var(--dms-space-3);
}
.pg-step-grid :deep(.el-form-item) {
	min-width: 0;
	margin-bottom: var(--dms-space-2);
}
.pg-frame {
	width: 100%;
	height: calc(100dvh - 16rem);
	min-height: 40vh;
	border: 0;
	background: var(--dms-page-bg);
}
@media (max-width: 600px) {
	.pg-step-grid {
		grid-template-columns: 1fr;
	}
	.pg-search,
	.pg-status {
		width: 100%;
	}
}
</style>
