<template>
	<el-tour
		v-if="!pickMode"
		v-model="open"
		v-model:current="stepIndex"
		:content-style="{ maxWidth: 'calc(100vw - 2 * var(--dms-space-4))', maxHeight: 'calc(100dvh - 2 * var(--dms-space-5))', overflow: 'auto' }"
		@close="onClose"
		@finish="onFinish"
	>
		<el-tour-step
			v-for="(step, i) in steps"
			:key="i"
			:target="step.target"
			:title="(step.title || `第 ${i + 1} 步`) + ' · ' + progress"
			:next-button-props="{
				disabled: !!step.follow_target,
				children: step.follow_target ? '等待点击目标' : i < steps.length - 1 ? '下一步' : hasNextGroup ? '下一页面' : '完成引导',
			}"
		>
			<p>{{ step.description }}</p>
			<p v-if="step.follow_target">请点击高亮的站内入口，页面打开后将继续引导。</p>
			<el-button v-if="step.follow_target" text size="small" @click="skipTargetAction">跳过操作</el-button>
			<el-button v-if="hasPreviousGroup && i === 0" text size="small" @click="goGroup(groupIndex - 1)">上一页面</el-button>
		</el-tour-step>
	</el-tour>
	<aside v-if="(navigating || waitingForTarget) && !problem" class="guide-runtime-panel" role="status">
		<strong>正在切换引导页面</strong>
		<p>页面切换完成后会继续定位引导区域。</p>
	</aside>
	<aside v-if="problem" class="guide-runtime-panel" role="alert">
		<strong>{{ mode === 'preview' ? '引导预览诊断' : '引导暂不可用' }}</strong>
		<p>{{ problem }}</p>
		<ul>
			<li v-for="item in findings.filter((item) => !item.target)" :key="item.index">第 {{ item.index }} 步：{{ item.status }}</li>
		</ul>
		<div class="guide-runtime-panel__actions">
			<el-button size="small" @click="retryGuide">{{ targetActionFailed ? '返回并重试' : '重新定位' }}</el-button>
			<el-button v-if="targetActionFailed" size="small" @click="skipTargetAction">跳过操作</el-button>
			<el-button v-else size="small" :disabled="!findings.length" @click="skipMissing">跳过失效步骤</el-button>
			<el-button size="small" @click="endTour('dismissed')">结束引导</el-button>
		</div>
	</aside>
	<aside v-if="recordError" class="guide-runtime-panel" role="status">
		<p>播放结果尚未保存。引导可能已更新或网络暂不可用。</p>
		<el-button size="small" @click="persistResult">重试记录</el-button>
		<el-button size="small" @click="recordError = false">关闭提示</el-button>
	</aside>
	<template v-if="pickMode && !pickFinished">
		<div class="guide-pick-bar" role="region" aria-label="引导区域点选">
			<span>按顺序点选区域（{{ picked.length }} / {{ MAX_GUIDE_STEPS }}）</span>
			<el-button size="small" type="primary" @click="finishPick">完成点选</el-button>
			<el-button size="small" @click="emitPicked(null)">取消点选</el-button>
		</div>
		<div v-if="highlightStyle" class="guide-pick-highlight" :style="highlightStyle" />
	</template>
</template>

<script setup lang="ts" name="PageGuidePlayer">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue';
import { usePortalOverlay } from '/@/stores/portalOverlay';
import { useRoute, useRouter, type LocationQuery } from 'vue-router';
import { ElMessage } from 'element-plus';
import { activeGuide, previewGuide, recordGuide, type GuideTour, type GuideStep, type GuideOutcome } from '/@/api/pageGuides';
import { guideRouteError, MAX_GUIDE_STEPS, resolveGuideTarget } from '/@/utils/pageGuide';
import { anchorSrcOf, anchorTextOf, buildSelector } from '/@/utils/guideSelector';
import { Session } from '/@/utils/storage';
import { ensureDynamicRoutes } from '/@/router/index';

const route = useRoute(),
	router = useRouter();
const open = ref(false),
	stepIndex = ref(0),
	steps = ref<GuideFinding[]>([]);
const progress = ref(''),
	hasNextGroup = ref(false),
	hasPreviousGroup = ref(false);
const pickMode = computed(() => route.query.guidePick === '1' && Boolean(Session.get('token')));
const picked = ref<GuideStep[]>([]),
	pickFinished = ref(false);
const highlightStyle = ref<Record<string, string> | null>(null);
let pickedElement: Element | null = null;
const mode = ref<'normal' | 'preview'>('normal');
const problem = ref('');
type GuideFinding = GuideStep & { index: number; status: string; element: Element | null };
const findings = ref<GuideFinding[]>([]);
let tour: GuideTour | null = null;
let groups: Array<{ route: string; steps: GuideStep[]; query?: LocationQuery; hash?: string }> = [];
let groupIndex = 0,
	active = false,
	skipped = false,
	navigationRequest = 0;
const navigating = ref(false);
const waitingForTarget = ref(false);
const targetActionFailed = ref(false);
let targetActionTimer: ReturnType<typeof setTimeout> | undefined;
let targetActionStep = 0;
let fetchVersion = 0;
let controller: AbortController | undefined;
let previewSession = '';
let iframePreview: { guidePreview: string; guideSession: string } | undefined;
const recordError = ref(false);
let pendingRecord: { tour_id: number; revision: string; outcome: GuideOutcome } | null = null;
const overlay = usePortalOverlay();

function stop() {
	active = false;
	navigationRequest++;
	navigating.value = false;
	clearTargetWait();
	targetActionFailed.value = false;
	overlay.guideBusy = false;
	open.value = false;
	problem.value = '';
	findings.value = [];
	controller?.abort();
	fetchVersion++;
}
async function persistResult() {
	if (!pendingRecord) return;
	try {
		await recordGuide(pendingRecord);
		pendingRecord = null;
		recordError.value = false;
	} catch {
		recordError.value = true;
	}
}
function endTour(outcome: GuideOutcome) {
	const current = tour;
	stop();
	if (mode.value === 'normal' && current) {
		pendingRecord = { tour_id: current.id, revision: current.revision, outcome };
		void persistResult();
	}
}
function reportFindings() {
	if (mode.value !== 'preview' || window.parent === window) return;
	window.parent.postMessage(
		{
			type: 'page-guide-diagnostics',
			session: previewSession,
			tour_id: tour?.id,
			revision: tour?.revision,
			route: route.path,
			findings: findings.value.map((item) => ({ index: item.index, status: item.status })),
		},
		location.origin
	);
}
function pause(signal: AbortSignal) {
	return new Promise<void>((resolve) => {
		const finish = () => {
			clearTimeout(timer);
			signal.removeEventListener('abort', finish);
			resolve();
		};
		const timer = setTimeout(finish, 150);
		signal.addEventListener('abort', finish, { once: true });
		if (signal.aborted) finish();
	});
}
function isNavigationTarget(element: Element | null) {
	if (!(element instanceof HTMLElement) || element.closest('[aria-disabled="true"], [inert]') || element.matches(':disabled')) return false;
	if (element instanceof HTMLAnchorElement) {
		if (!element.getAttribute('href') || (element.target && element.target !== '_self') || element.hasAttribute('download')) return false;
		try {
			const url = new URL(element.href, location.href);
			return url.origin === location.origin && url.pathname === location.pathname && url.search === location.search && url.hash.startsWith('#/');
		} catch {
			return false;
		}
	}
	if (element instanceof HTMLButtonElement) return element.type === 'button';
	return element.matches('[role="button"], [role="link"], [role="menuitem"]');
}
async function prepareGroup(initialStep = 0) {
	if (!active || !groups[groupIndex]) return;
	controller?.abort();
	controller = new AbortController();
	const signal = controller.signal;
	open.value = false;
	problem.value = '';
	const group = groups[groupIndex];
	progress.value = `页面 ${groupIndex + 1} / ${groups.length}`;
	hasNextGroup.value = groupIndex + 1 < groups.length;
	hasPreviousGroup.value = groupIndex > 0;
	if (group.route !== route.path) {
		problem.value = '目标页面未能打开，请检查路由或访问权限；本次不会误记为完成。';
		return;
	}
	group.query = { ...route.query };
	group.hash = route.hash;
	await nextTick();
	for (let attempt = 0; attempt < 20; attempt++) {
		if (signal.aborted || !active) return;
		findings.value = group.steps.map((step, i) => {
			const found = resolveGuideTarget(step, !step.follow_target);
			if (step.follow_target && found.element && !isNavigationTarget(found.element))
				return { ...step, index: i + 1, element: null, target: '', status: '请选择可用的站内导航按钮或链接' };
			return { ...step, ...found, index: i + 1 };
		});
		if (findings.value.every((item) => item.target)) break;
		await pause(signal);
	}
	if (signal.aborted || !active) return;
	reportFindings();
	if (findings.value.some((item) => !item.target)) {
		problem.value = '部分区域未找到、不可见或匹配不唯一。可以重试、明确跳过或结束；不会自动记为完整完成。';
		return;
	}
	steps.value = findings.value;
	stepIndex.value = initialStep;
	open.value = steps.value.length > 0;
}
function retryGuide() {
	if (active && targetActionFailed.value) void goGroup(groupIndex, targetActionStep);
	else if (active && groups[groupIndex]?.route !== route.path) void goGroup(groupIndex);
	else if (active) void prepareGroup();
	else {
		problem.value = '';
		void loadTour();
	}
}
function isRegisteredPage(path: string) {
	const { matched } = router.resolve(path);
	return !!matched.length && !matched.some((item) => ['notFound', 'noPower'].includes(String(item.name)) || item.path.includes(':path(.*)'));
}
async function goGroup(index: number, initialStep = 0) {
	if (!active) return;
	const request = ++navigationRequest;
	clearTargetWait();
	targetActionFailed.value = false;
	open.value = false;
	controller?.abort();
	problem.value = '';
	findings.value = [];
	groupIndex = index;
	const next = groups[groupIndex];
	if (!next) {
		endTour(skipped ? 'skipped' : 'completed');
		return;
	}
	navigating.value = true;
	try {
		if (next.route !== route.path) {
			if (!isRegisteredPage(next.route)) await ensureDynamicRoutes(false);
			if (!active || request !== navigationRequest) return;
			if (!isRegisteredPage(next.route)) {
				problem.value = '目标页面未登记或当前账号无权访问，请检查菜单与路由；本次不会误记为完成。';
				return;
			}
			await router.push({
				path: next.route,
				query: {
					...next.query,
					...(mode.value === 'preview' ? { guidePreview: String(tour?.id), guideSession: previewSession } : {}),
				},
				hash: next.hash,
			});
			if (request !== navigationRequest) return;
			if (route.path !== next.route) {
				problem.value = '目标页面未能打开，请检查路由、菜单权限或页面加载状态；本次不会误记为完成。';
				return;
			}
		}
		if (!active || request !== navigationRequest) return;
		await prepareGroup(initialStep);
	} catch {
		if (active && request === navigationRequest) problem.value = '目标页面打开失败，请检查路由、菜单权限或页面加载状态。';
	} finally {
		if (request === navigationRequest) navigating.value = false;
	}
}
async function advance() {
	await goGroup(groupIndex + 1);
}
function onFinish() {
	if (active && !steps.value[stepIndex.value]?.follow_target) void advance();
}
function onClose() {
	// Element Plus 在同一次点击内先触发 close，再触发 finish。换页会同步更新请求序号。
	const request = navigationRequest;
	queueMicrotask(() => {
		if (active && request === navigationRequest && !open.value) endTour('dismissed');
	});
}
function clearTargetWait() {
	clearTimeout(targetActionTimer);
	waitingForTarget.value = false;
}
function failTargetAction(message: string) {
	clearTargetWait();
	targetActionFailed.value = true;
	problem.value = message;
}
function onTargetClick(event: MouseEvent) {
	if (!active || !open.value || navigating.value || waitingForTarget.value) return;
	if (!event.isTrusted || event.button !== 0 || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
	const step = steps.value[stepIndex.value];
	if (!step?.follow_target || !step.element || !event.composedPath().includes(step.element) || !isNavigationTarget(step.element)) return;
	// 只观察用户点击，保留业务按钮原有的导航、参数和路由守卫。
	targetActionStep = stepIndex.value;
	waitingForTarget.value = true;
	open.value = false;
	targetActionTimer = setTimeout(() => {
		const destination = groups[groupIndex + 1]?.route;
		failTargetAction(`点击后未打开配置的页面 ${destination}，请检查目标按钮或当前账号的访问权限。`);
	}, 5000);
}
function skipTargetAction() {
	skipped = true;
	void advance();
}
function skipMissing() {
	skipped = true;
	problem.value = '';
	steps.value = findings.value.filter((item) => item.target);
	if (steps.value.length) open.value = true;
	else void advance();
}
async function startTour(data: GuideTour) {
	tour = data;
	groups = [];
	groupIndex = 0;
	skipped = false;
	active = true;
	let inheritedRoute = route.path;
	for (const step of data.steps) {
		const path = step.route || inheritedRoute;
		inheritedRoute = path;
		if (guideRouteError(path)) {
			problem.value = '引导包含无效路由，请管理员修正。';
			return;
		}
		if (groups[groups.length - 1]?.route !== path) groups.push({ route: path, steps: [] });
		groups[groups.length - 1].steps.push(step);
	}
	if (!groups.length) {
		active = false;
		if (mode.value === 'preview') problem.value = '该引导没有可播放步骤，请先保存步骤。';
		return;
	}
	if (mode.value === 'preview' && groups[0].route !== route.path) {
		await goGroup(0);
		return;
	}
	await prepareGroup();
}
async function loadTour() {
	if (!Session.get('token') || pickMode.value || route.path === '/login') return;
	const version = ++fetchVersion;
	overlay.guideBusy = true;
	const preview = route.query.guidePreview;
	mode.value = preview ? 'preview' : 'normal';
	previewSession = String(route.query.guideSession || '');
	if (typeof preview === 'string' && previewSession && window.parent !== window)
		iframePreview = { guidePreview: preview, guideSession: previewSession };
	try {
		const result = preview ? await previewGuide(Number(preview)) : await activeGuide(route.path);
		if (version !== fetchVersion) return;
		if (result.data && Array.isArray(result.data.steps)) await startTour(result.data);
	} catch {
		if (version === fetchVersion && preview) problem.value = '预览加载失败，请检查引导是否存在以及当前账号权限。';
	} finally {
		if (version === fetchVersion && !active) overlay.guideBusy = false;
	}
}

function updateHighlight() {
	if (!pickedElement) return;
	const rect = pickedElement.getBoundingClientRect();
	highlightStyle.value = { left: rect.left + 'px', top: rect.top + 'px', width: rect.width + 'px', height: rect.height + 'px' };
}
function onPickClick(event: MouseEvent) {
	if (!pickMode.value || pickFinished.value) return;
	const raw = event.target;
	if (!(raw instanceof Element) || raw.closest('.guide-pick-bar,.guide-pick-highlight')) return;
	event.preventDefault();
	event.stopPropagation();
	const el = raw.closest('button,a,input,select,textarea') || raw.closest('[data-guide]') || raw;
	const target = buildSelector(el);
	if (!target || target === 'body' || target.length > 256) {
		ElMessage.warning('请点选更具体的区域');
		return;
	}
	if (picked.value.length >= MAX_GUIDE_STEPS) {
		ElMessage.warning('最多选择 40 个步骤');
		return;
	}
	if (picked.value.some((item) => item.target === target && item.route === route.path)) return;
	picked.value.push({ target, route: route.path, anchor_text: anchorTextOf(el), anchor_src: anchorSrcOf(el), title: '', description: '' });
	pickedElement = el;
	updateHighlight();
}
function emitPicked(result: GuideStep[] | null) {
	const session = String(route.query.guideSession || '');
	if (!session) {
		ElMessage.warning('点选会话已失效，请从管理页重新打开');
		return;
	}
	const payload = { type: 'page-guide-picked', session, steps: result?.map((step) => ({ ...step })) ?? null };
	sessionStorage.setItem('pageGuidePick:' + session, JSON.stringify(payload));
	if (window.parent !== window) window.parent.postMessage(payload, location.origin);
	pickFinished.value = true;
}
function finishPick() {
	if (picked.value.length) emitPicked(picked.value);
	else ElMessage.warning('请先点选至少一个区域');
}
const removePreviewGuard = router.beforeEach((to) => {
	if (!iframePreview || to.path === '/login') return;
	if (to.query.guidePreview === iframePreview.guidePreview && to.query.guideSession === iframePreview.guideSession) return;
	return { path: to.path, query: { ...to.query, ...iframePreview }, hash: to.hash };
});
watch(
	() => route.fullPath,
	() => {
		if (navigating.value) return;
		if (waitingForTarget.value && route.path !== '/login') {
			if (route.path === groups[groupIndex]?.route) return;
			const destination = groups[groupIndex + 1]?.route;
			if (route.path === destination) void advance();
			else failTargetAction(`点击后进入了 ${route.path}，当前步骤配置的下一页面为 ${destination}。`);
			return;
		}
		if (targetActionFailed.value && route.path !== '/login') return;
		if (active && groups[groupIndex]?.route === route.path) {
			void prepareGroup();
			return;
		}
		stop();
		void loadTour();
	},
	{ immediate: true }
);
document.addEventListener('click', onPickClick, true);
document.addEventListener('click', onTargetClick, true);
window.addEventListener('scroll', updateHighlight, true);
window.addEventListener('resize', updateHighlight);
onBeforeUnmount(() => {
	stop();
	removePreviewGuard();
	document.removeEventListener('click', onPickClick, true);
	document.removeEventListener('click', onTargetClick, true);
	window.removeEventListener('scroll', updateHighlight, true);
	window.removeEventListener('resize', updateHighlight);
});
</script>

<style scoped lang="scss">
.guide-runtime-panel,
.guide-pick-bar {
	position: fixed;
	z-index: 3001;
	left: var(--dms-space-4);
	right: var(--dms-space-4);
	padding: var(--dms-space-4);
	border: 1px solid var(--dms-card-border);
	border-radius: var(--dms-radius-md);
	background: var(--dms-card-bg);
	color: var(--dms-text-primary);
	box-shadow: var(--dms-shadow-pop);
	font-size: var(--dms-font-sm);
}
.guide-runtime-panel {
	bottom: var(--dms-space-4);
	max-height: 45vh;
	overflow: auto;
}
.guide-runtime-panel__actions,
.guide-pick-bar {
	display: flex;
	align-items: center;
	flex-wrap: wrap;
	gap: var(--dms-space-2);
}
.guide-pick-bar {
	top: var(--dms-space-4);
}
.guide-pick-bar .el-button + .el-button,
.guide-runtime-panel .el-button + .el-button {
	margin-left: 0;
}
.guide-pick-highlight {
	position: fixed;
	z-index: 3000;
	pointer-events: none;
	border: 2px dashed var(--dms-color-primary);
	border-radius: var(--dms-radius-sm);
}
</style>
