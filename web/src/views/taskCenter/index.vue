<template>
	<div class="task-center layout-padding dms-standalone-scroll">
		<div class="task-center__shell layout-padding-auto layout-padding-view">
			<header class="task-center__header">
				<div>
					<p class="task-center__eyebrow">研发办事工作台</p>
					<h1>任务中心</h1>
					<p class="task-center__intro">把审批、业务处理和个人发起事项集中到一个可追踪的工作入口。</p>
				</div>
				<div class="task-center__actions">
					<el-input v-model="source" clearable placeholder="按来源筛选" aria-label="按来源筛选" @keyup.enter="refresh" />
					<el-button :icon="Refresh" :loading="loading" @click="refresh">刷新</el-button>
				</div>
			</header>

			<section class="task-center__summary" aria-label="任务概览">
				<button v-for="card in summaryCards" :key="card.tab" class="task-center__summary-card" :class="{ 'is-active': tab === card.tab }" @click="changeTab(card.tab)">
					<span>{{ card.label }}</span>
					<strong>{{ counts[card.tab] || 0 }}</strong>
					<small>{{ card.hint }}</small>
				</button>
			</section>

			<el-card shadow="never" class="task-center__card">
				<div class="task-center__toolbar">
					<div>
						<h2>{{ activeTabLabel }}</h2>
						<span>{{ total ? `共 ${total} 项` : '暂无任务' }}</span>
					</div>
					<el-tag v-if="tab === 'pending' && counts.pending" type="warning" effect="light">需要及时处理</el-tag>
				</div>

				<el-skeleton v-if="loading" :rows="5" animated />
				<el-empty v-else-if="!items.length" description="当前分类暂无任务" :image-size="72" />
				<div v-else class="task-center__list">
					<article v-for="item in items" :key="item.id" class="task-center__item">
						<div class="task-center__item-main">
							<div class="task-center__item-title-row">
								<el-tag size="small" :type="statusType(item.status)">{{ item.status_label }}</el-tag>
								<h3>{{ item.title }}</h3>
							</div>
							<p>{{ item.summary }}</p>
							<div class="task-center__meta">
								<span>{{ item.source }}</span>
								<span>发起人：{{ item.actor.name }}</span>
								<span>{{ formatDate(item.updated_at || item.created_at) }}</span>
							</div>
						</div>
						<div class="task-center__item-actions">
							<el-button v-if="item.can_handle && item.flow_id" type="primary" @click="openTask(item)">处理</el-button>
							<el-button v-else type="primary" link @click="openTarget(item)">打开业务</el-button>
						</div>
					</article>
				</div>
				<div v-if="hasMore" class="task-center__load-more">
					<el-button plain :loading="loadingMore" @click="loadMore">加载更多</el-button>
				</div>
			</el-card>

			<el-alert class="task-center__note" type="info" :closable="false" show-icon>
				<template #title>任务中心只聚合入口和处理状态，单据数据与最终业务结果仍由来源系统负责。</template>
			</el-alert>
		</div>

		<el-drawer v-model="drawerVisible" title="任务处理" size="480px" destroy-on-close>
			<template v-if="activeTask">
				<div class="task-center__drawer-head">
					<el-tag :type="statusType(activeTask.status)">{{ activeTask.status_label }}</el-tag>
					<h2>{{ activeTask.title }}</h2>
					<p>{{ activeTask.summary }}</p>
				</div>
				<el-descriptions :column="1" border>
					<el-descriptions-item label="来源">{{ activeTask.source }}</el-descriptions-item>
					<el-descriptions-item label="发起人">{{ activeTask.actor.name }}</el-descriptions-item>
					<el-descriptions-item label="流程编号">{{ flowNo || '加载中…' }}</el-descriptions-item>
				</el-descriptions>
				<el-divider content-position="left">待审核内容</el-divider>
				<el-skeleton v-if="detailLoading" :rows="4" animated />
				<el-empty v-else-if="!detailEntries.length" description="暂无可展示的结构化内容" :image-size="56" />
				<dl v-else class="task-center__detail-list">
					<div v-for="entry in detailEntries" :key="entry[0]">
						<dt>{{ entry[0] }}</dt>
						<dd>{{ formatValue(entry[1]) }}</dd>
					</div>
				</dl>
				<div v-if="activeTask.can_handle" class="task-center__drawer-actions">
					<el-button type="danger" plain :loading="handling" @click="handleTask('reject')">驳回</el-button>
					<el-button type="primary" :loading="handling" @click="handleTask('pass')">通过</el-button>
				</div>
				<el-button v-else type="primary" plain @click="openTarget(activeTask)">打开来源业务</el-button>
			</template>
		</el-drawer>
	</div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import { Refresh } from '@element-plus/icons-vue';
import { useRouter } from 'vue-router';
import { getFlowPreChangeContent, getPortalTasks, handleFlowTask, type PortalTaskItem, type TaskCenterTab } from '/@/api/taskCenter';

const router = useRouter();
const tab = ref<TaskCenterTab>('pending');
const source = ref('');
const loading = ref(false);
const loadingMore = ref(false);
const handling = ref(false);
const items = ref<PortalTaskItem[]>([]);
const total = ref(0);
const offset = ref(0);
const hasMore = ref(false);
const counts = ref<Record<TaskCenterTab, number>>({ pending: 0, initiated: 0, completed: 0 });
const drawerVisible = ref(false);
const activeTask = ref<PortalTaskItem | null>(null);
const detailLoading = ref(false);
const flowNo = ref('');
const detailEntries = ref<[string, unknown][]>([]);

const summaryCards: Array<{ tab: TaskCenterTab; label: string; hint: string }> = [
	{ tab: 'pending', label: '待我处理', hint: '需要当前用户行动' },
	{ tab: 'initiated', label: '我发起的', hint: '持续跟踪个人事项' },
	{ tab: 'completed', label: '已处理', hint: '查看历史处理记录' },
];
const activeTabLabel = computed(() => summaryCards.find((card) => card.tab === tab.value)?.label || '任务');

function statusType(status: string) {
	if (status === 'pending') return 'warning';
	if (status === 'completed') return 'success';
	if (status === 'draft') return 'info';
	return '';
}

function formatDate(value: string | null) {
	if (!value) return '时间未知';
	return new Date(value).toLocaleString('zh-CN', { hour12: false });
}

function formatValue(value: unknown) {
	if (value == null || value === '') return '—';
	if (typeof value === 'object') return JSON.stringify(value);
	return String(value);
}

async function refresh(append = false) {
	if (append) loadingMore.value = true;
	else loading.value = true;
	try {
		const res = await getPortalTasks({
			tab: tab.value,
			source: source.value.trim() || undefined,
			limit: 20,
			offset: append ? offset.value : 0,
		});
		const data = res.data;
		const nextItems = data?.items || [];
		items.value = append ? [...items.value, ...nextItems] : nextItems;
		total.value = data?.total || 0;
		offset.value = (data?.offset || 0) + nextItems.length;
		hasMore.value = Boolean(data?.has_more);
		counts.value = data?.counts || { pending: 0, initiated: 0, completed: 0 };
	} catch {
		if (!append) {
			items.value = [];
			total.value = 0;
			offset.value = 0;
			hasMore.value = false;
		}
		ElMessage.error('任务中心加载失败，请稍后重试');
	} finally { loading.value = false; loadingMore.value = false; }
}

function changeTab(next: TaskCenterTab) {
	if (tab.value === next) return;
	tab.value = next;
	void refresh();
}

function loadMore() { void refresh(true); }

function openTarget(item: PortalTaskItem) {
	void router.push({ path: item.target.path, query: item.target.query });
}

async function openTask(item: PortalTaskItem) {
	activeTask.value = item;
	drawerVisible.value = true;
	detailLoading.value = true;
	flowNo.value = '';
	detailEntries.value = [];
	if (!item.flow_id) {
		detailLoading.value = false;
		return;
	}
	try {
		const res = await getFlowPreChangeContent(item.flow_id);
		const content = res.data || {};
		const formData = content.form_data || {};
		flowNo.value = String(formData['流程编号'] || formData['no'] || item.flow_id);
		detailEntries.value = Object.entries(formData).filter(([key]) => key !== '流程编号' && key !== 'no');
	} catch {
		ElMessage.warning('流程详情暂时不可用，可打开来源业务查看');
	} finally {
		detailLoading.value = false;
	}
}

async function handleTask(action: 'pass' | 'reject') {
	if (!activeTask.value?.flow_id) return;
	const message = action === 'pass' ? '确认通过该任务吗？' : '请输入驳回原因';
	let reason = '';
	if (action === 'reject') {
		const result = await ElMessageBox.prompt(message, '处理任务', { inputPlaceholder: '请输入处理意见', inputValidator: (value) => (value?.trim() ? true : '请填写驳回原因') });
		reason = result.value;
	} else {
		await ElMessageBox.confirm(message, '处理任务', { type: 'warning' });
	}
	handling.value = true;
	try {
		await handleFlowTask(activeTask.value.flow_id, action, reason);
		ElMessage.success(action === 'pass' ? '已通过' : '已驳回');
		drawerVisible.value = false;
		await refresh();
	} finally {
		handling.value = false;
	}
}

onMounted(() => void refresh());
</script>

<style scoped>
.task-center { min-height: 100%; background: var(--dms-page-bg, #f4f7fb); }
.task-center__shell { max-width: 1280px; margin: 0 auto; }
.task-center__header { display: flex; justify-content: space-between; gap: 24px; align-items: flex-end; margin-bottom: 20px; }
.task-center__eyebrow { margin: 0 0 8px; color: var(--el-color-primary); font-size: 12px; font-weight: 700; letter-spacing: .14em; text-transform: uppercase; }
.task-center__header h1 { margin: 0; color: var(--el-text-color-primary); font-size: 30px; }
.task-center__intro { margin: 8px 0 0; color: var(--el-text-color-secondary); }
.task-center__actions { display: flex; gap: 10px; width: min(360px, 100%); }
.task-center__summary { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; margin-bottom: 18px; }
.task-center__summary-card { min-height: 120px; padding: 18px; border: 1px solid var(--el-border-color-light); border-radius: 14px; background: var(--el-bg-color); color: var(--el-text-color-secondary); text-align: left; cursor: pointer; transition: border-color .2s, transform .2s, box-shadow .2s; }
.task-center__summary-card:hover, .task-center__summary-card:focus-visible { border-color: var(--el-color-primary-light-5); box-shadow: 0 8px 22px rgb(34 80 140 / 8%); transform: translateY(-1px); outline: none; }
.task-center__summary-card.is-active { border-color: var(--el-color-primary); box-shadow: inset 3px 0 var(--el-color-primary); }
.task-center__summary-card span, .task-center__summary-card small { display: block; }
.task-center__summary-card strong { display: block; margin: 8px 0 4px; color: var(--el-text-color-primary); font-size: 30px; }
.task-center__summary-card small { font-size: 12px; }
.task-center__card { border-radius: 14px; }
.task-center__toolbar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.task-center__toolbar h2 { display: inline; margin: 0 12px 0 0; font-size: 18px; }
.task-center__toolbar span { color: var(--el-text-color-secondary); font-size: 13px; }
.task-center__item { display: flex; justify-content: space-between; gap: 18px; padding: 18px 0; border-top: 1px solid var(--el-border-color-lighter); }
.task-center__item:first-child { border-top: 0; }
.task-center__item-main { min-width: 0; }
.task-center__item-title-row { display: flex; gap: 8px; align-items: center; }
.task-center__item h3 { margin: 0; color: var(--el-text-color-primary); font-size: 16px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.task-center__item p { margin: 8px 0; color: var(--el-text-color-secondary); }
.task-center__meta { display: flex; gap: 14px; flex-wrap: wrap; color: var(--el-text-color-placeholder); font-size: 12px; }
.task-center__item-actions { flex: none; align-self: center; }
.task-center__load-more { display: flex; justify-content: center; padding: 16px 0 4px; border-top: 1px solid var(--el-border-color-lighter); }
.task-center__note { margin-top: 16px; }
.task-center__drawer-head h2 { margin: 12px 0 6px; font-size: 20px; }
.task-center__drawer-head p { margin: 0 0 18px; color: var(--el-text-color-secondary); }
.task-center__detail-list { margin: 0; padding: 0; }
.task-center__detail-list div { display: grid; grid-template-columns: 110px minmax(0, 1fr); gap: 12px; padding: 9px 0; border-bottom: 1px solid var(--el-border-color-lighter); }
.task-center__detail-list dt { color: var(--el-text-color-secondary); }
.task-center__detail-list dd { margin: 0; word-break: break-word; }
.task-center__drawer-actions { display: flex; justify-content: flex-end; gap: 10px; margin-top: 24px; }
@media (max-width: 720px) {
	.task-center__header { align-items: stretch; flex-direction: column; }
	.task-center__actions { width: 100%; }
	.task-center__summary { grid-template-columns: 1fr; }
	.task-center__item { align-items: flex-start; flex-direction: column; }
	.task-center__item-actions { align-self: flex-end; }
}
</style>
