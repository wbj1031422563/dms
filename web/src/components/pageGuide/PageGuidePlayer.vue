<template>
	<el-tour
		v-if="!pickMode"
		v-model="open"
		:content-style="{ maxWidth: 'calc(100vw - 2 * var(--dms-space-4))', maxHeight: 'calc(100dvh - 2 * var(--dms-space-5))', overflow: 'auto' }"
		@close="onClose"
		@finish="onFinish"
	>
		<el-tour-step
			v-for="(step, i) in steps"
			:key="i"
			:target="step.target"
			:title="(step.title || `第 ${i + 1} 步`) + ' · ' + progress"
			:next-button-props="{ children: i < steps.length - 1 ? '下一步' : hasNextGroup ? '下一页面' : '完成引导' }"
		>
			<p>{{ step.description }}</p>
			<el-button v-if="hasPreviousGroup && i === 0" text size="small" @click="goGroup(groupIndex - 1)">上一页面</el-button>
		</el-tour-step>
	</el-tour>
	<aside v-if="problem" class="guide-runtime-panel" role="alert">
		<strong>{{ mode === 'preview' ? '引导预览诊断' : '引导暂不可用' }}</strong>
		<p>{{ problem }}</p>
		<ul>
			<li v-for="item in findings.filter((item) => !item.target)" :key="item.index">第 {{ item.index }} 步：{{ item.status }}</li>
		</ul>
		<div class="guide-runtime-panel__actions">
			<el-button size="small" @click="retryGuide">重新定位</el-button>
			<el-button size="small" :disabled="!findings.length" @click="skipMissing">跳过失效步骤</el-button>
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
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { usePortalOverlay } from '/@/stores/portalOverlay';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import { activeGuide, previewGuide, recordGuide, type GuideTour, type GuideStep, type GuideOutcome } from '/@/api/pageGuides';
import { guideRouteError, MAX_GUIDE_STEPS, resolveGuideTarget } from '/@/utils/pageGuide';
import { anchorSrcOf, anchorTextOf, buildSelector } from '/@/utils/guideSelector';
import { Session } from '/@/utils/storage';

const route = useRoute(),
	router = useRouter();
const open = ref(false),
	steps = ref<GuideStep[]>([]);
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
const findings = ref<Array<GuideStep & { index: number; status: string }>>([]);
let tour: GuideTour | null = null;
let groups: Array<{ route: string; steps: GuideStep[] }> = [];
let groupIndex = 0,
	active = false,
	navigating = false,
	finishedEvent = false,
	skipped = false;
let fetchVersion = 0;
let controller: AbortController | undefined;
let previewSession = '';
const recordError = ref(false);
let pendingRecord: { tour_id: number; revision: string; outcome: GuideOutcome } | null = null;
const overlay = usePortalOverlay();

function stop() {
	active = false;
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
async function prepareGroup() {
	if (!active || !groups[groupIndex]) return;
	controller?.abort();
	controller = new AbortController();
	const signal = controller.signal;
	open.value = false;
	problem.value = '';
	finishedEvent = false;
	const group = groups[groupIndex];
	progress.value = `页面 ${groupIndex + 1} / ${groups.length}`;
	hasNextGroup.value = groupIndex + 1 < groups.length;
	hasPreviousGroup.value = groupIndex > 0;
	if (group.route !== route.path) {
		problem.value = '目标页面未能打开，请检查路由或访问权限；本次不会误记为完成。';
		return;
	}
	for (let attempt = 0; attempt < 20; attempt++) {
		if (signal.aborted || !active) return;
		findings.value = group.steps.map((step, i) => {
			const found = resolveGuideTarget(step);
			return { ...step, index: i + 1, target: found.target, status: found.status };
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
	open.value = steps.value.length > 0;
}
function retryGuide() {
	if (active && groups[groupIndex]?.route !== route.path) void goGroup(groupIndex);
	else if (active) void prepareGroup();
	else {
		problem.value = '';
		void loadTour();
	}
}
async function goGroup(index: number) {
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
	if (next.route !== route.path) {
		const resolved = router.resolve(next.route);
		if (
			!resolved.matched.length ||
			resolved.matched.some((item) => ['notFound', 'noPower'].includes(String(item.name)) || item.path.includes(':path(.*)'))
		) {
			problem.value = '目标页面未登记或当前账号无权访问，请检查菜单与路由；本次不会误记为完成。';
			return;
		}
		navigating = true;
		try {
			await router.push({
				path: next.route,
				query: mode.value === 'preview' ? { guidePreview: String(tour?.id), guideSession: previewSession } : {},
			});
		} catch {
			/* 由下方目标页面诊断统一提示 */
		} finally {
			navigating = false;
		}
	}
	await prepareGroup();
}
async function advance() {
	await goGroup(groupIndex + 1);
}
function onFinish() {
	finishedEvent = true;
	if (active) void advance();
}
function onClose() {
	// Element Plus 完成按钮先发 close 再发 finish，延迟到同次事件结束后区分。
	queueMicrotask(() => {
		if (!finishedEvent && active) endTour('dismissed');
	});
}
function skipMissing() {
	skipped = true;
	problem.value = '';
	finishedEvent = false;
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
watch(
	() => route.fullPath,
	() => {
		if (navigating) return;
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
window.addEventListener('scroll', updateHighlight, true);
window.addEventListener('resize', updateHighlight);
onBeforeUnmount(() => {
	stop();
	document.removeEventListener('click', onPickClick, true);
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
