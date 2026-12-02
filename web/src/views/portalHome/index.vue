<template>
	<div v-loading="loading" class="portal-engine" :style="{ background: page?.bgcolor || 'var(--dms-page-bg)' }">
		<template v-if="page">
			<PromotionHost v-if="!previewMode && !editMode && page.code" :page="page.code" />
			<header class="portal-engine__bar" :class="{ 'portal-engine__bar--edit': editMode }">
				<div class="portal-engine__identity">
					<el-icon class="portal-engine__identity-icon" aria-hidden="true"><Grid /></el-icon>
					<div>
					<h1 class="portal-engine__bar-title">{{ editMode ? '编辑我的首页' : pageTitle }}</h1>
						<p v-if="editMode" class="portal-engine__bar-tip">拖动卡片或使用排序按钮。所有改动在保存后生效。</p>
					</div>
				</div>
				<div class="portal-engine__bar-actions">
					<div v-if="!editMode && !previewMode" class="portal-engine__layout-controls">
						<el-radio-group v-model="layoutMode" size="small" aria-label="门户布局模式" title="均衡布局只改变浏览态排列，不会修改已保存的个人栏位和排序">
							<el-radio-button value="balanced">均衡布局</el-radio-button>
							<el-radio-button value="fixed">固定栏位</el-radio-button>
						</el-radio-group>
						<span class="portal-engine__layout-summary">{{ layoutSummary }}</span>
					</div>
					<el-button v-if="previewMode" size="small" @click="backToEditor">返回门户维护</el-button>
					<el-button v-if="topicCode && !previewMode" size="small" @click="goPortalHome">返回门户首页</el-button>
					<PortalNavigation v-if="!editMode && !previewMode" :groups="navigation" placement="menu" :current-topic="topicCode" />
					<template v-if="!topicCode && !editMode && !previewMode">
						<PortalWorkspaceSearch />
						<el-button :icon="ChatDotRound" aria-label="智能助手" @click="router.push('/agent-assistant')">智能助手</el-button>
						<el-button :icon="List" aria-label="任务中心" @click="router.push('/task-center')">任务中心</el-button>
						<el-badge v-if="messageCenterAvailable" :value="messages.unread" :hidden="!messages.unread" :max="99">
							<el-button :icon="Bell" :aria-label="messages.unread ? '消息中心，' + messages.unread + ' 条未读' : '消息中心'"
								@click="router.push({ path: '/messageCenter', query: { tab: 'receive' } })">消息中心</el-button>
						</el-badge>
						<el-button :icon="EditPen" data-guide="portal-personalize" @click="enterEdit">自定义</el-button>
					</template>
					<template v-else-if="editMode">
						<span v-if="dirty" class="portal-engine__unsaved" role="status">有未保存的改动</span>
						<el-button :disabled="saving" :icon="Plus" @click="openMarket">添加组件</el-button>
						<el-button :disabled="saving" @click="onCancel">取消</el-button>
						<el-button type="primary" :disabled="!dirty || versionConflict" :loading="saving" @click="onSave">保存</el-button>
					</template>
				</div>
			</header>
			<el-alert v-if="editMode && versionConflict" type="warning" :closable="false" show-icon class="portal-engine__degraded">
				<template #title>管理员已更新首页。当前调整仍在，可重新加载最新布局后再编辑。</template>
				<el-button link type="primary" @click="reloadAfterConflict">重新加载并重新编辑</el-button>
			</el-alert>
			<PortalNavigation v-if="!editMode && !previewMode" :groups="navigation" placement="shortcuts" :current-topic="topicCode" class="portal-engine__shortcuts" />
			<el-alert
				v-if="previewMode"
				title="管理员草稿预览"
				type="warning"
				:closable="false"
				show-icon
				class="portal-engine__preview-tip"
			/>
			<el-alert
				v-if="degraded.userWidgetCount"
				type="warning"
				:closable="false"
				show-icon
				class="portal-engine__degraded"
				:title="`有 ${degraded.userWidgetCount} 个个人组件暂不可用；数据已保留，组件重新上架后会自动恢复。`"
			/>
			<el-alert
				v-if="degraded.suppressedTemplateCount"
				type="info"
				:closable="false"
				show-icon
				class="portal-engine__degraded"
				:title="`有 ${degraded.suppressedTemplateCount} 个模板组件当前已下架，暂不渲染。`"
			/>

			<!-- 浏览态：静态渲染 -->
			<div v-if="!editMode" ref="displayCanvas" class="portal-engine__columns" :class="layoutClass" :style="layoutStyle">
				<div
					v-for="column in displayColumns"
					:key="column.flag"
					class="portal-engine__column"
					:style="layoutMode === 'fixed' ? { width: column.size || 'auto', flex: column.size ? '0 1 auto' : '1 1 0' } : undefined"
				>
					<div v-if="layoutMode === 'balanced' && displayColumns.length > 1" class="portal-engine__column-meta">
						<span>{{ column.label }}</span><span>{{ column.items.length }} 个模块</span>
					</div>
					<div v-for="w in column.items" :key="w.id" class="portal-engine__card-shell" :ref="(el) => setCardElement(w.id, el)">
						<PortalCard
							:title="w.title"
							:chrome="w.chrome"
							:placeholder="w.placeholder"
							:refreshing="refreshingWidgets.has(String(w.id))"
							class="portal-engine__card"
							@refresh="onRefresh(w)"
							@more="onMore(w)"
						>
							<WidgetHost
								v-if="!w.placeholder"
								:ref="(el) => setWidgetHost(w.id, el)"
								:component="resolveWidgetRuntime(w.type, w.runtime)"
								:type="w.type"
								:widget-id="w.id"
								:page-code="page.code"
								:config="w.config"
								:chrome="w.chrome"
								:data-adapter="w.dataAdapter"
								:runtime="w.runtime"
								@saved="load"
							/>
						</PortalCard>
					</div>
				</div>
			</div>

			<el-empty v-if="!editMode && !widgets.length && !loading" description="此页面暂无可见卡片" :image-size="56" />
			<div v-if="editMode" class="portal-engine__workspace">
				<div class="portal-engine__edit-container">
					<section class="portal-engine__columns portal-engine__edit-canvas" aria-label="我的首页排版">
						<div
							v-for="col in editCols"
							:key="col.flag"
							class="portal-engine__column portal-engine__column--edit"
							:style="{ width: col.size || 'auto', flex: col.size ? '0 1 auto' : '1 1 0' }"
						>
							<div class="portal-engine__column-title"><b>{{ slotLabel(col.flag) }}</b><span>{{ col.items.length }} 张卡片</span></div>
							<VueDraggable
								v-model="col.items"
								:animation="160"
								:disabled="saving"
								handle=".portal-engine__drag-title"
								group="portal-widgets"
								ghost-class="portal-ghost"
								chosen-class="portal-chosen"
								class="portal-engine__drag-body"
								:class="{ 'portal-engine__drag-body--empty': !col.items.length }"
							>
								<div v-for="(w, index) in col.items" :key="w.id" class="portal-engine__drag-item">
									<div class="portal-engine__drag-title" title="按住卡片标题拖动">
										<el-icon class="portal-engine__drag-handle" aria-hidden="true"><Rank /></el-icon>
										<strong>{{ w.title }}</strong>
										<el-tag v-if="w.placeholder" size="small" type="info">占位</el-tag>
										<el-tag v-if="w.required" size="small" type="info">全局必显</el-tag>
										<el-tag v-else-if="w.source === 'user'" size="small" type="info">我的组件</el-tag>
									</div>
									<div class="portal-engine__drag-actions">
										<PortalCardOrder :title="w.title" :index="index" :count="col.items.length" :column="col.flag"
											:columns="columnOptions" :disabled="saving" @shift="shiftCard(col, index, $event)" @move="moveCard(col, index, $event)" />
										<el-button v-if="!w.required" link :disabled="saving" :aria-label="(w.source === 'user' ? '移除 ' : '隐藏 ') + w.title"
											@click="hideCard(col, index)">{{ w.source === 'user' ? '移除' : '隐藏' }}</el-button>
									</div>
								</div>
							</VueDraggable>
						</div>
					</section>
				</div>
				<aside class="portal-engine__hidden" aria-labelledby="portal-hidden-heading">
					<h2 id="portal-hidden-heading">已隐藏的卡片</h2>
					<ul v-if="hiddenEdit.length">
						<li v-for="w in hiddenEdit" :key="w.id">
							<span>{{ w.title }}</span>
							<el-button link type="primary" :disabled="saving" :aria-label="'显示 ' + w.title" @click="restoreCard(w)">显示</el-button>
						</li>
					</ul>
					<p v-else>暂无隐藏卡片</p>
					<footer>
						<el-button link :disabled="saving" @click="onReset">恢复默认</el-button>
					</footer>
				</aside>
			</div>
		</template>

		<!-- 降级（00 规划 §4.3）：引擎数据失败时保证门户可用 -->
		<el-result
			v-else-if="!loading"
			icon="warning"
			:title="topicCode ? '专题门户暂不可用' : '门户引擎数据加载失败'"
			:sub-title="topicCode ? '专题可能尚未发布、已停用或超出您的可见范围' : '可重试，或回到旧版首页'"
		>
			<template #extra>
				<el-button type="primary" @click="load">重试</el-button>
				<el-button v-if="topicCode" @click="goPortalHome">返回门户首页</el-button>
				<el-button v-else @click="goLegacy">回旧版首页</el-button>
			</template>
		</el-result>

		<PageDialog v-model="marketVisible" title="添加组件" width="520px">
			<el-input v-model="marketKeyword" clearable aria-label="搜索组件" placeholder="搜索组件名称、标识或说明" class="portal-engine__market-filter" />
			<PageState v-if="marketLoading" kind="loading" title="正在加载组件" />
			<PageState v-else-if="marketFailed" kind="error" title="组件库加载失败" action-label="重试" @action="loadMarket" />
			<div v-else-if="filteredMarketList.length" class="portal-engine__market">
				<div v-for="t in filteredMarketList" :key="t.code" class="portal-engine__market-item">
					<div class="portal-engine__market-info">
						<span class="portal-engine__market-name">{{ t.name }}</span>
						<span class="portal-engine__market-desc">{{ t.description || '添加到首页后可拖动换位' }}</span>
					</div>
					<el-button size="small" :disabled="marketCount(t) >= 3" :aria-label="'添加 ' + t.name" @click="addFromMarket(t)">
						{{ marketCount(t) >= 3 ? '已达上限' : '添加' }}
					</el-button>
				</div>
			</div>
			<el-empty v-else :description="marketList.length ? '没有匹配的组件' : '暂无可添加的组件'" :image-size="56" />
		</PageDialog>
	</div>
</template>

<script setup lang="ts">
/**
 * 门户引擎渲染器（阶段 1 · 2026-11-04）。
 *
 * 数据：GET /api/portal/home/（后端已合并 模板→个人覆盖→个人组件 三段）。
 * 浏览态：slots 分栏 + PortalCard 外壳 + registry 组件；placeholder 实例渲染占位卡。
 * 编辑态（手机桌面式，阶段 2.5 提前到本阶段验证）：
 *   - 拖拽只产出布局字段（slot/sort），模板覆盖和个人组件位置一次写入个人层 POST /api/portal/user-layout/；
 *   - 恢复默认 = POST user-layout {reset:true}（连清个人组件，后端已定义）。
 *   - 管理端统一排版走 batch_layout（阶段 2 门户管理中心），本页只动个人布局。
 * 降级：接口失败 → el-result + 回旧版首页。
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import { Bell, ChatDotRound, EditPen, Grid, List, Plus, Rank } from '@element-plus/icons-vue';
import { VueDraggable } from 'vue-draggable-plus';
import { getPortalHome, getPortalNavigation, type NavigationEntry, type NavigationGroup } from '/@/api/portal';
import { ensureDynamicRoutes } from '/@/router';
import { messageCenterStore } from '/@/stores/messageCenter';
import PortalNavigation from './PortalNavigation.vue';
import PortalWorkspaceSearch from './PortalWorkspaceSearch.vue';
import { usePortalPersonalLayout, type EditWidget } from './usePortalPersonalLayout';
import PageDialog from '/@/components/page/PageDialog.vue';
import PageState from '/@/components/page/PageState.vue';
import PortalCardOrder from '/@/components/page/PortalCardOrder.vue';
import PromotionHost from './promotions/PromotionHost.vue';
import PortalCard from './widgets/PortalCard.vue';
import WidgetHost from './widgets/WidgetHost.vue';
import { resolveWidgetRuntime } from './widgets/registry';
import { widgetMoreHandlers } from './widgets/moreHandlers';
import { reportPortalTelemetry } from '/@/utils/portalTelemetry';
import { usePortalAdaptiveLayout } from './usePortalAdaptiveLayout';

const router = useRouter();
const route = useRoute();
const messages = messageCenterStore();
const topicCode = computed(() => (route.name === 'portalTopic' ? String(route.params.code || '') : ''));
const navigation = ref<NavigationGroup<NavigationEntry>[]>([]);
let loadSequence = 0;
const loading = ref(false);
const page = ref<any>(null);
const messageCenterAvailable = ref(false);
const widgets = ref<any[]>([]);
const hiddenWidgets = ref<EditWidget[]>([]);
const degraded = ref<any>({ suppressedTemplateCount: 0, userWidgetCount: 0, userWidgets: [] });
const previewMode = ref(false);
const fallbackEnabled = ref(true);
type WidgetHostHandle = { reload: () => Promise<void> };
const widgetHosts = new Map<string, WidgetHostHandle>();
const refreshingWidgets = ref(new Set<string>());

// 草稿是后台发布状态，不应把内部实现状态暴露在普通用户首页标题中。
const pageTitle = computed(() => {
	const rawTitle = String(page.value?.name || '首页').trim();
	return rawTitle.replace(/\s*[（(]草稿[）)]\s*$/, '') || '首页';
});

function setWidgetHost(id: string | number, value: unknown) {
	if (value && typeof (value as WidgetHostHandle).reload === 'function') widgetHosts.set(String(id), value as WidgetHostHandle);
	else widgetHosts.delete(String(id));
}

const slots = computed(() => page.value?.layoutConfig?.slots || []);
const unavailableWidgets = computed(() => degraded.value.userWidgets || []);
const {
	displayCanvas, layoutMode, displayColumns, layoutStyle, layoutClass, layoutSummary, setCardElement,
} = usePortalAdaptiveLayout({ slots, widgets, widgetsBySlot });
const {
	saving, editMode, editCols, hiddenEdit, versionConflict, dirty, marketVisible, marketKeyword, marketLoading, marketFailed,
	columnOptions, filteredMarketList, slotLabel, enterEdit, onCancel, reloadAfterConflict, shiftCard, moveCard, hideCard,
	restoreCard, onSave, onReset, openMarket, loadMarket, marketCount, addFromMarket,
} = usePortalPersonalLayout({ slots, widgets, hiddenWidgets, unavailableWidgets, page, widgetsBySlot, load });

function widgetsBySlot(flag: string) {
	return widgets.value
		.filter((w) => (w.layout?.slot || '') === flag)
		.sort((a, b) => (a.layout?.sort ?? 99) - (b.layout?.sort ?? 99));
}


function portalFailureType(error: any): 'network' | 'timeout' | 'http' | 'unknown' {
	const status = Number(error?.response?.status || error?.status || 0);
	const code = String(error?.code || '').toUpperCase();
	if (status === 408 || code.includes('TIMEOUT')) return 'timeout';
	if (status >= 400) return 'http';
	if (error) return 'network';
	return 'unknown';
}

async function load() {
	const sequence = ++loadSequence;
	loading.value = true;
	const startedAt = performance.now();
	const isDraftPreview = route.query.preview === 'draft';
	const code = topicCode.value || 'home';
	const isHome = code === 'home' && !topicCode.value;
	if (isHome && !isDraftPreview) {
		void ensureDynamicRoutes(false).then(() => {
			if (sequence === loadSequence) {
				messageCenterAvailable.value = router.resolve('/messageCenter').matched.some((record) => record.path === '/messageCenter');
			}
		}).catch(() => {});
	}
	const pageCode = isDraftPreview ? `${code}__draft` : code;
	navigation.value = [];
	if (!isDraftPreview) {
		void getPortalNavigation()
			.then((result) => {
				if (sequence === loadSequence && Array.isArray(result.data?.groups)) navigation.value = result.data.groups;
			})
			.catch(() => {});
	}
	try {
		const res = await getPortalHome(code, isDraftPreview);
		if (sequence !== loadSequence) return;
		const data = res?.data;
		if (data?.rollout) fallbackEnabled.value = data.rollout.fallback_enabled !== false;
		if (isHome && data?.rollout?.use_engine === false && !isDraftPreview) {
			page.value = null;
			previewMode.value = false;
			reportPortalTelemetry({
				event: 'home_request',
				page_code: pageCode,
				duration_ms: performance.now() - startedAt,
				preview: false,
				status: 'success',
			});
			void router.replace('/home-legacy');
			return;
		}
		if (data?.page) {
			page.value = data.page;
			previewMode.value = Boolean(data.page.preview);
			widgets.value = data.widgets || [];
			hiddenWidgets.value = data.hiddenWidgets || [];
			degraded.value = data.degraded || { suppressedTemplateCount: 0, userWidgetCount: 0, userWidgets: [] };
			reportPortalTelemetry({
				event: 'home_request',
				page_code: pageCode,
				duration_ms: performance.now() - startedAt,
				preview: isDraftPreview,
				status: 'success',
			});
		} else {
			page.value = null;
			previewMode.value = false;
			degraded.value = { suppressedTemplateCount: 0, userWidgetCount: 0, userWidgets: [] };
			reportPortalTelemetry({
				event: 'home_request',
				page_code: pageCode,
				duration_ms: performance.now() - startedAt,
				failure_type: 'unknown',
				preview: isDraftPreview,
				status: 'failure',
			});
		}
	} catch (e: any) {
		if (sequence !== loadSequence) return;
		page.value = null;
		degraded.value = { suppressedTemplateCount: 0, userWidgetCount: 0, userWidgets: [] };
		reportPortalTelemetry({
			event: 'home_request',
			page_code: pageCode,
			duration_ms: performance.now() - startedAt,
			failure_type: portalFailureType(e),
			preview: isDraftPreview,
			status: 'failure',
		});
		if (isHome && !isDraftPreview && fallbackEnabled.value) void router.replace('/home-legacy');
	} finally {
		if (sequence === loadSequence) loading.value = false;
	}
}


async function onRefresh(w: { id: string | number }) {
	const key = String(w.id);
	const host = widgetHosts.get(key);
	if (!host || refreshingWidgets.value.has(key)) return;
	refreshingWidgets.value.add(key);
	try {
		await host.reload();
	} catch {
		ElMessage.warning('当前卡片刷新失败，请重试');
	} finally {
		refreshingWidgets.value.delete(key);
	}
}

function onMore(w: any) {
	const href = w.config?.moreHref;
	if (href) {
		router.push(href);
		return;
	}
	// 无静态 moreHref 时按类型复刻旧首页「更多」行为（BI/工具软件动态菜单搜索、党委公开页、文章三数据源）
	widgetMoreHandlers[w.type]?.(router, w);
}

function goLegacy() {
	router.push('/home-legacy');
}

function goPortalHome() {
	void router.push('/portal-home');
}

function backToEditor() {
	void router.push({ path: '/portal_admin', query: topicCode.value ? { page: topicCode.value } : {} });
}

watch(
	[topicCode, () => route.query.preview],
	() => {
		page.value = null;
		widgets.value = [];
		hiddenWidgets.value = [];
		editMode.value = false;
		marketVisible.value = false;
		fallbackEnabled.value = true;
		void load();
	},
	{ immediate: true }
);
onBeforeUnmount(() => loadSequence++);
</script>

<style scoped>
.portal-engine {
	min-height: 100%;
	padding: var(--dms-space-4);
	box-sizing: border-box;
	container-type: inline-size;
}
.portal-engine__bar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: var(--dms-space-3);
	flex-wrap: wrap;
	margin-bottom: var(--dms-space-4);
	padding: var(--dms-space-4) var(--dms-space-5);
	border: 1px solid var(--dms-card-border);
	border-radius: var(--dms-radius-lg);
	background: var(--dms-card-bg);
}
.portal-engine__bar--edit {
	border-color: var(--el-color-primary-light-5);
}
.portal-engine__identity {
	display: flex;
	align-items: center;
	gap: var(--dms-space-3);
	min-width: 0;
}
.portal-engine__identity-icon {
	display: grid;
	place-items: center;
	flex: none;
	width: var(--dms-widget-icon-size);
	height: var(--dms-widget-icon-size);
	border-radius: var(--dms-radius-md);
	background: var(--el-color-primary-light-9);
	color: var(--el-color-primary);
	font-size: var(--dms-font-xl);
}
.portal-engine__bar-title {
	margin: 0;
	font-size: var(--dms-font-xxl);
	font-weight: 700;
	color: var(--dms-text-primary);
	overflow-wrap: anywhere;
}
.portal-engine__bar-actions {
	display: flex;
	align-items: center;
	gap: var(--dms-space-2);
	min-width: 0;
	flex-wrap: wrap;
	justify-content: flex-end;
}
.portal-engine__bar-actions :deep(.el-button) {
	margin-inline-start: 0;
}
.portal-engine__layout-controls {
	display: flex;
	align-items: center;
	gap: var(--dms-space-2);
	min-width: 0;
	max-width: 100%;
}
.portal-engine__layout-summary {
	font-size: var(--dms-font-xs);
	color: var(--dms-text-secondary);
	white-space: nowrap;
}
.portal-engine__bar-tip {
	margin: var(--dms-space-1) 0 0;
	font-size: var(--dms-font-sm);
	color: var(--dms-text-regular);
}
.portal-engine__unsaved {
	font-size: var(--dms-font-sm);
	color: var(--dms-text-regular);
}
.portal-engine__degraded {
	margin-bottom: var(--dms-space-3);
}
.portal-engine__preview-tip {
	margin-bottom: var(--dms-space-3);
}
.portal-engine__shortcuts {
	margin-bottom: var(--dms-space-3);
}
.portal-engine__columns {
	display: flex;
	gap: var(--dms-card-gap);
	align-items: flex-start;
}
.portal-engine__columns--balanced {
	display: grid;
	grid-template-columns: repeat(var(--portal-column-count, 1), minmax(0, 1fr));
	align-items: stretch;
}
.portal-engine__columns--balanced .portal-engine__column {
	width: auto !important;
	flex: none !important;
}
.portal-engine__columns--balanced .portal-engine__card-shell {
	display: flex;
	flex: 1 1 0;
	min-height: min-content;
}
.portal-engine__columns--balanced .portal-engine__card-shell :deep(.portal-card) {
	height: 100%;
}
.portal-engine__column {
	display: flex;
	flex-direction: column;
	gap: var(--dms-card-gap);
	min-width: 0;
}
.portal-engine__column-meta {
	display: flex;
	justify-content: space-between;
	gap: var(--dms-space-2);
	padding: 0 var(--dms-space-1) var(--dms-space-1);
	font-size: var(--dms-font-xs);
	color: var(--dms-text-secondary);
}
.portal-engine__card-shell {
	width: 100%;
	min-width: 0;
}
.portal-engine__card {
	width: 100%;
}
/* ---- 编辑态 ---- */
.portal-engine__column--edit {
	background: var(--dms-page-bg-deep);
	border-radius: var(--dms-radius-md);
	padding: var(--dms-space-3);
}
.portal-engine__workspace {
	display: grid;
	grid-template-columns: minmax(0, 1fr) minmax(12rem, 16rem);
	gap: var(--dms-card-gap);
	align-items: start;
}
.portal-engine__edit-container {
	min-width: 0;
	container-type: inline-size;
}
.portal-engine__column-title {
	display: flex;
	justify-content: space-between;
	flex-wrap: wrap;
	gap: var(--dms-space-2);
	font-size: var(--dms-font-sm);
	color: var(--dms-text-regular);
}
.portal-engine__drag-body {
	display: flex;
	flex-direction: column;
	gap: var(--dms-space-2);
	min-height: calc(var(--dms-space-6) * 2);
}
.portal-engine__drag-body--empty {
	display: grid;
	place-items: center;
	border: 1px dashed var(--dms-line);
	border-radius: var(--dms-radius-md);
}
.portal-engine__drag-body--empty::before {
	content: '拖到这里';
	color: var(--dms-text-regular);
	font-size: var(--dms-font-sm);
	pointer-events: none;
}
.portal-engine__drag-item {
	background: var(--dms-card-bg);
	border: 1px solid var(--dms-card-border);
	border-radius: var(--dms-radius-md);
	padding: var(--dms-space-3);
}
.portal-engine__drag-title {
	display: flex;
	align-items: center;
	gap: var(--dms-space-2);
	flex-wrap: wrap;
	font-size: var(--dms-font-md);
	color: var(--dms-text-primary);
	cursor: grab;
	touch-action: none;
}
.portal-engine__drag-handle {
	color: var(--dms-text-secondary);
}
.portal-engine__drag-title strong {
	overflow-wrap: anywhere;
}
.portal-engine__drag-actions {
	display: flex;
	align-items: center;
	flex-wrap: wrap;
	gap: var(--dms-space-2);
	margin-top: var(--dms-space-2);
}
.portal-engine__hidden {
	padding: var(--dms-space-4);
	border: 1px solid var(--dms-card-border);
	border-radius: var(--dms-radius-md);
	background: var(--dms-card-bg);
}
.portal-engine__hidden p {
	color: var(--dms-text-regular);
	font-size: var(--dms-font-sm);
	margin: var(--dms-space-2) 0;
}
.portal-engine__hidden footer {
	margin-top: var(--dms-space-3);
	padding-top: var(--dms-space-2);
	border-top: 1px solid var(--dms-line-lighter);
}
.portal-engine__hidden h2 {
	margin: 0 0 var(--dms-space-2);
	font-size: var(--dms-font-lg);
}
.portal-engine__hidden ul {
	list-style: none;
	margin: 0;
	padding: 0;
}
.portal-engine__hidden li {
	display: flex;
	justify-content: space-between;
	gap: var(--dms-space-2);
	padding: var(--dms-space-1) 0;
	border-top: 1px solid var(--dms-line-lighter);
}
.portal-engine__market {
	display: flex;
	flex-direction: column;
	gap: var(--dms-space-2);
}
.portal-engine__market-filter {
	margin-bottom: var(--dms-space-3);
}
.portal-engine__market-item {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: var(--dms-space-3);
	padding: var(--dms-space-2) var(--dms-space-3);
	border: 1px solid var(--dms-line-lighter);
	border-radius: var(--dms-radius-md);
}
.portal-engine__market-item :deep(.el-button) {
	flex: 0 0 auto;
}
.portal-engine__market-info {
	display: flex;
	flex-direction: column;
	flex: 1 1 auto;
	min-width: 0;
}
.portal-engine__market-name {
	font-size: var(--dms-font-md);
	color: var(--dms-text-primary);
}
.portal-engine__market-desc {
	font-size: var(--dms-font-xs);
	color: var(--dms-text-secondary);
	overflow-wrap: anywhere;
}
:deep(.portal-ghost) {
	opacity: 0.5;
	background: var(--dms-drag-placeholder-bg);
	border: 1px dashed var(--dms-drag-placeholder-border);
}
:deep(.portal-chosen) {
	box-shadow: var(--dms-shadow-card-hover, 0 4px 16px rgb(0 0 0 / 12%));
	border-color: var(--dms-color-primary);
}
@container (max-width: 900px) {
	.portal-engine__workspace {
		grid-template-columns: minmax(0, 1fr);
	}
	.portal-engine__columns:not(.portal-engine__columns--balanced) {
		flex-wrap: wrap;
	}
	.portal-engine__columns:not(.portal-engine__columns--balanced) .portal-engine__column {
		width: 100% !important;
		flex: none !important;
	}
}
@container (min-width: 640px) and (max-width: 900px) {
	.portal-engine__columns:not(.portal-engine__columns--balanced) .portal-engine__column:not(:only-child, :last-child:nth-child(odd)) {
		width: calc(50% - var(--dms-card-gap) / 2) !important;
	}
}
@media (max-width: 600px) {
	.portal-engine {
		padding: var(--dms-space-3);
	}
	.portal-engine__bar {
		padding: var(--dms-space-3);
	}
	.portal-engine__bar-actions {
		width: 100%;
	}
	.portal-engine__bar-actions {
		justify-content: flex-start;
	}
	.portal-engine__layout-controls {
		width: 100%;
		align-items: flex-start;
		flex-direction: column;
	}
	.portal-engine__layout-summary {
		white-space: normal;
	}
	.portal-engine__bar-actions .el-button {
		flex: 1 1 auto;
	}
	.portal-engine__unsaved {
		flex-basis: 100%;
	}
}
</style>
