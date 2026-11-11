<template>
	<div v-loading="loading" class="portal-engine" :style="{ background: page?.bgcolor || 'var(--dms-page-bg)' }">
		<template v-if="page">
			<PromotionHost v-if="!previewMode && !editMode && page.code" :page="page.code" />
			<!-- 顶栏：自定义入口 / 编辑态操作 -->
			<div class="portal-engine__bar">
				<span class="portal-engine__bar-title">{{ page.name }}</span>
				<div class="portal-engine__bar-actions">
					<el-button v-if="previewMode" size="small" @click="backToEditor">返回门户维护</el-button>
					<el-button v-if="topicCode && !previewMode" size="small" @click="goPortalHome">返回门户首页</el-button>
					<PortalNavigation v-if="!editMode && !previewMode" :groups="navigation" placement="menu" :current-topic="topicCode" />
					<template v-if="!topicCode && !editMode && !previewMode">
						<el-button size="small" :icon="EditPen" data-guide="portal-personalize" @click="enterEdit">自定义</el-button>
					</template>
					<template v-else-if="editMode">
						<span class="portal-engine__bar-tip">拖拽卡片调整位置，保存只影响你自己的首页</span>
						<el-button size="small" type="success" plain :icon="Plus" @click="openMarket">添加组件</el-button>
						<el-button size="small" type="primary" :loading="saving" @click="onSave">保存</el-button>
						<el-button size="small" @click="onCancel">取消</el-button>
						<el-button size="small" type="danger" plain @click="onReset">恢复默认</el-button>
					</template>
				</div>
			</div>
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
			<div v-if="!editMode" class="portal-engine__columns">
				<div
					v-for="slotDef in slots"
					:key="slotDef.flag"
					class="portal-engine__column"
					:style="{ width: slotDef.size || 'auto', flex: slotDef.size ? '0 1 auto' : '1 1 0' }"
				>
					<PortalCard
						v-for="w in widgetsBySlot(slotDef.flag)"
						:key="w.id"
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
					<el-empty v-if="!widgetsBySlot(slotDef.flag).length" description="该栏暂无组件" :image-size="48" />
				</div>
			</div>

			<!-- 编辑态：跨栏/栏内拖拽（vue-draggable-plus，轻量档；栅格档随阶段 2.5） -->
			<div v-else class="portal-engine__columns">
				<div
					v-for="col in editCols"
					:key="col.flag"
					class="portal-engine__column portal-engine__column--edit"
					:style="{ width: col.size || 'auto', flex: col.size ? '0 1 auto' : '1 1 0' }"
				>
					<VueDraggable
						v-model="col.items"
						:animation="160"
						group="portal-widgets"
						ghost-class="portal-ghost"
						chosen-class="portal-chosen"
						class="portal-engine__drag-body"
					>
						<div v-for="w in col.items" :key="w.id" class="portal-engine__drag-item">
							<div class="portal-engine__drag-title">
								<el-icon class="portal-engine__drag-handle"><Rank /></el-icon>
								<span>{{ w.title }}</span>
								<el-tag v-if="w.placeholder" size="small" type="info">占位</el-tag>
								<el-tag v-if="w.source === 'user'" size="small" type="success">我的</el-tag>
								<el-icon
									v-if="w.source === 'user'"
									class="portal-engine__drag-remove"
									title="移除该组件"
									@click.stop="removeUserWidget(col, w)"
									><Close
								/></el-icon>
							</div>
						</div>
					</VueDraggable>
					<div v-if="!col.items.length" class="portal-engine__drag-empty">拖到这里</div>
				</div>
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

		<!-- 组件市场：allow_user_add 的上架类型，添加即建个人组件 -->
		<el-dialog v-model="marketVisible" class="portal-engine__market-dialog" title="添加组件" width="440px">
			<el-input v-model="marketKeyword" clearable placeholder="搜索组件名称、标识或说明" class="portal-engine__market-filter" />
			<div v-if="filteredMarketList.length" class="portal-engine__market">
				<div v-for="t in filteredMarketList" :key="t.code" class="portal-engine__market-item">
					<div class="portal-engine__market-info">
						<span class="portal-engine__market-name">{{ t.name }}</span>
						<span class="portal-engine__market-desc">{{ t.description || '添加到首页后可拖动换位' }}</span>
					</div>
					<el-button size="small" type="primary" plain :loading="addingCode === t.code" @click="addFromMarket(t)">添加</el-button>
				</div>
			</div>
			<el-empty v-else :description="marketList.length ? '没有匹配的组件' : '暂无可添加的组件'" :image-size="56" />
		</el-dialog>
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
import { ElMessage, ElMessageBox } from 'element-plus';
import { Close, EditPen, Plus, Rank } from '@element-plus/icons-vue';
import { VueDraggable } from 'vue-draggable-plus';
import { request } from '/@/utils/service';
import { getPortalHome, getPortalNavigation, type NavigationEntry, type NavigationGroup } from '/@/api/portal';
import PortalNavigation from './PortalNavigation.vue';
import PromotionHost from './promotions/PromotionHost.vue';
import PortalCard from './widgets/PortalCard.vue';
import WidgetHost from './widgets/WidgetHost.vue';
import { resolveWidgetRuntime } from './widgets/registry';
import { widgetMoreHandlers } from './widgets/moreHandlers';
import { reportPortalTelemetry } from '/@/utils/portalTelemetry';

const router = useRouter();
const route = useRoute();
const topicCode = computed(() => (route.name === 'portalTopic' ? String(route.params.code || '') : ''));
const navigation = ref<NavigationGroup<NavigationEntry>[]>([]);
let loadSequence = 0;
const loading = ref(false);
const saving = ref(false);
const page = ref<any>(null);
const widgets = ref<any[]>([]);
const degraded = ref<any>({ suppressedTemplateCount: 0, userWidgetCount: 0, userWidgets: [] });
const editMode = ref(false);
const editCols = ref<{ flag: string; size?: string; items: any[] }[]>([]);
const marketVisible = ref(false);
const marketList = ref<any[]>([]);
const marketKeyword = ref('');
const addingCode = ref('');
const previewMode = ref(false);
const fallbackEnabled = ref(true);
type WidgetHostHandle = { reload: () => Promise<void> };
const widgetHosts = new Map<string, WidgetHostHandle>();
const refreshingWidgets = ref(new Set<string>());

function setWidgetHost(id: string | number, value: unknown) {
	if (value && typeof (value as WidgetHostHandle).reload === 'function') widgetHosts.set(String(id), value as WidgetHostHandle);
	else widgetHosts.delete(String(id));
}

const slots = computed(() => page.value?.layoutConfig?.slots || []);
const filteredMarketList = computed(() => {
	const keyword = String(marketKeyword.value || '').trim().toLowerCase();
	if (!keyword) return marketList.value;
	return marketList.value.filter((item) => `${item.name || ''} ${item.code || ''} ${item.description || ''}`.toLowerCase().includes(keyword));
});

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

function enterEdit() {
	editCols.value = slots.value.map((s: any) => ({
		flag: s.flag,
		size: s.size,
		items: widgetsBySlot(s.flag),
	}));
	editMode.value = true;
}

function onCancel() {
	editMode.value = false;
	editCols.value = [];
}

async function onSave() {
	saving.value = true;
	try {
		const overrides: any[] = [];
		const userWidgetPos: any[] = [];
		editCols.value.forEach((col) => {
			col.items.forEach((w, idx) => {
				const sort = idx + 1;
				if (w.source === 'user') {
					userWidgetPos.push({ id: Number(String(w.id).replace(/^u/, '')), slot: col.flag, sort });
				} else {
					overrides.push({ instance: w.id, slot: col.flag, sort });
				}
			});
		});
		await request({
			url: '/api/portal/user-layout/',
			method: 'post',
			data: {
				overrides,
				user_widgets: userWidgetPos,
				page_code: page.value?.code || 'home',
				page_version: page.value?.version || '',
			},
		});
		ElMessage.success('布局已保存');
		editMode.value = false;
		await load();
	} catch (e: any) {
		if (e?.code === 409 || e?.response?.status === 409) {
			ElMessage.warning('管理员刚更新了门户模板，已刷新页面，请重新保存你的布局');
			editMode.value = false;
			await load();
		} else {
			ElMessage.error(e?.msg || '保存失败，请重试');
		}
	} finally {
		saving.value = false;
	}
}

async function onReset() {
	try {
		await ElMessageBox.confirm('将清空你的全部自定义（位置调整 + 自助添加的组件），恢复管理员默认布局。确定？', '恢复默认', {
			type: 'warning',
			confirmButtonText: '恢复默认',
			cancelButtonText: '取消',
		});
	} catch {
		return;
	}
	await request({ url: '/api/portal/user-layout/', method: 'post', data: { reset: true } });
	ElMessage.success('已恢复默认布局');
	editMode.value = false;
	await load();
}

/** 组件市场：上架类型（allow_user_add）拉取 */
async function openMarket() {
	marketVisible.value = true;
	marketKeyword.value = '';
	try {
		const res: any = await request({ url: '/api/portal/widget-types/market/', method: 'get' });
		marketList.value = res?.data || [];
	} catch {
		marketList.value = [];
	}
}

/** 从市场添加：建个人组件（落到该类型默认栏，随后可拖） */
async function addFromMarket(t: any) {
	addingCode.value = t.code;
	try {
		await request({
			url: '/api/portal/user-widgets/',
			method: 'post',
			data: { widget_type: t.id, title: t.name, slot: t.default_slot || 'right', sort: 99, config: {} },
		});
		ElMessage.success(`已添加「${t.name}」，拖动可调整位置，保存后生效`);
		marketVisible.value = false;
		await load();
		enterEdit(); // 刷新后重建编辑态列，新组件立即可拖
	} catch (e: any) {
		ElMessage.error(e?.msg || '添加失败（同类型最多 3 份）');
	} finally {
		addingCode.value = '';
	}
}

/** 编辑态移除个人组件（立即删除，不进保存报文） */
async function removeUserWidget(col: any, w: any) {
	try {
		await ElMessageBox.confirm(`移除「${w.title}」？（不影响管理员默认布局）`, '移除组件', {
			type: 'warning',
			confirmButtonText: '移除',
			cancelButtonText: '取消',
		});
	} catch {
		return;
	}
	const id = Number(String(w.id).replace(/^u/, ''));
	await request({ url: `/api/portal/user-widgets/${id}/`, method: 'delete' });
	col.items = col.items.filter((x: any) => x.id !== w.id);
	ElMessage.success('已移除');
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
}
.portal-engine__bar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: var(--dms-space-3);
	flex-wrap: wrap;
	margin-bottom: var(--dms-space-3);
}
.portal-engine__bar-title {
	min-width: 0;
	flex: 0 1 auto;
	font-size: var(--dms-font-lg);
	font-weight: 600;
	color: var(--dms-text-primary);
}
.portal-engine__bar-actions {
	display: flex;
	align-items: center;
	gap: var(--dms-space-2);
	min-width: 0;
	flex-wrap: wrap;
	justify-content: flex-end;
}
.portal-engine__bar-tip {
	min-width: 220px;
	flex: 1 1 260px;
	font-size: var(--dms-font-sm);
	color: var(--dms-text-secondary);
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
.portal-engine__column {
	display: flex;
	flex-direction: column;
	gap: var(--dms-card-gap);
	min-width: 0;
}
.portal-engine__card {
	width: 100%;
}
/* ---- 编辑态 ---- */
.portal-engine__column--edit {
	background: var(--dms-page-bg-deep);
	border-radius: var(--dms-radius-md);
	padding: var(--dms-space-2);
	min-height: 200px;
}
.portal-engine__drag-body {
	display: flex;
	flex-direction: column;
	gap: var(--dms-space-2);
	min-height: 120px;
}
.portal-engine__drag-item {
	background: var(--dms-card-bg);
	border: 1px dashed var(--dms-line);
	border-radius: var(--dms-radius-md);
	padding: var(--dms-space-3);
	cursor: move;
	box-shadow: var(--dms-shadow-card);
}
.portal-engine__drag-title {
	display: flex;
	align-items: center;
	gap: var(--dms-space-2);
	font-size: var(--dms-font-md);
	color: var(--dms-text-primary);
}
.portal-engine__drag-handle {
	color: var(--dms-text-secondary);
}
.portal-engine__drag-remove {
	margin-left: auto;
	color: var(--dms-text-placeholder);
	cursor: pointer;
}
.portal-engine__drag-remove:hover {
	color: var(--dms-color-danger, #f56c6c);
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
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
:deep(.portal-engine__market-dialog.el-dialog) {
	max-width: calc(100vw - 24px);
}
.portal-engine__drag-empty {
	text-align: center;
	color: var(--dms-text-placeholder);
	font-size: var(--dms-font-sm);
	padding: var(--dms-space-5) 0;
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
/* 窄屏降级：槽位百分比是内联样式，媒体查询需 !important 覆盖；
   <1200px 左右栏收进中栏流式排，<768px 单栏（手机桌面式竖排） */
@media (max-width: 1200px) {
	.portal-engine__columns {
		flex-wrap: wrap;
	}
	.portal-engine__column {
		width: 100% !important;
		flex: none !important;
	}
}
@media (min-width: 769px) and (max-width: 1200px) {
	.portal-engine__columns .portal-engine__column:nth-child(odd) {
		width: calc(50% - var(--dms-card-gap) / 2) !important;
	}
	.portal-engine__columns .portal-engine__column:nth-child(even) {
		width: calc(50% - var(--dms-card-gap) / 2) !important;
	}
}
@media (max-width: 600px) {
	.portal-engine {
		padding: var(--dms-space-3);
	}
	.portal-engine__bar-title,
	.portal-engine__bar-actions {
		width: 100%;
	}
	.portal-engine__bar-actions {
		justify-content: flex-start;
	}
	.portal-engine__bar-actions .el-button {
		flex: 1 1 auto;
	}
	.portal-engine__bar-tip {
		min-width: 0;
		flex-basis: 100%;
	}
}
</style>
