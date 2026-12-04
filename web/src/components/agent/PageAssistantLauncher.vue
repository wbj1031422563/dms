<template>
	<div v-if="showLauncher" class="page-assistant" :class="['is-docked-' + dockSide, { 'is-open': panelOpen, 'is-docked': isDocked && !panelOpen }]" :style="widgetStyle">
		<transition name="page-assistant-panel">
			<section v-if="panelOpen" id="page-assistant-panel" class="page-assistant__panel" role="dialog" aria-modal="false" aria-labelledby="page-assistant-title" @keydown.esc="panelOpen = false">
				<header class="page-assistant__panel-head">
					<div class="page-assistant__identity">
						<span class="page-assistant__mini-orb" aria-hidden="true"><i v-for="bar in 5" :key="bar" :style="{ animationDelay: `${bar * 80}ms` }"></i></span>
						<div><h2 id="page-assistant-title">DMS 页面助手</h2><small aria-live="polite">{{ statusLabel }}</small></div>
					</div>
					<div class="page-assistant__panel-actions">
						<el-button text :icon="FullScreen" aria-label="进入完整助手" @click="openFullAssistant" />
						<el-button text :icon="Close" aria-label="关闭页面助手" @click="panelOpen = false" />
					</div>
				</header>

				<div class="page-assistant__context"><span class="page-assistant__context-dot"></span><span>当前页面：{{ pageTitle }}</span><code>{{ route.path }}</code></div>

				<div ref="messageListRef" class="page-assistant__messages" aria-live="polite">
					<div v-for="message in messages" :key="message.id" class="page-assistant__message" :class="`is-${message.role}`">
						<span class="page-assistant__message-avatar">{{ message.role === 'assistant' ? 'AI' : '我' }}</span>
						<div class="page-assistant__message-body">
							<strong>{{ message.role === 'assistant' ? '页面助手' : '我' }}</strong>
							<p v-if="message.content">{{ message.content }}</p>
							<span v-else class="page-assistant__typing"><i></i><i></i><i></i></span>
								<div v-if="message.cards?.length" class="page-assistant__cards">
									<article v-for="card in message.cards" :key="`${card.kind}-${card.id || card.route_code || card.title}`" v-show="card.kind === 'mcp_result'" class="page-assistant__mcp-card">
										<div class="page-assistant__mcp-card-head">
											<strong>{{ mcpCardTitle(card) }}</strong>
											<span>{{ card.source || '页面 MCP' }}</span>
										</div>
										<pre>{{ mcpCardContent(card) }}</pre>
										<small v-if="card.truncated" class="page-assistant__mcp-card-hint">结果较长，已截取部分内容；进入完整助手可查看完整回执。</small>
									</article>
									<article v-for="card in pageControlCards(message.cards)" :key="`page-control-${card.id || card.title}`" class="page-assistant__control-card">
										<strong>{{ card.status === 'ready' ? '页面按钮指令' : '页面按钮未执行' }}</strong>
										<span>{{ card.title || card.control_name || '目标控件' }}</span>
										<small>{{ card.status === 'ready' ? '已按安全策略触发一次点击' : card.status === 'ambiguous' ? '目标不唯一，请补充按钮序号' : '需要确认或当前页面未找到该控件' }}</small>
									</article>
									<article v-for="card in pageDataCards(message.cards)" :key="`page-data-${card.id || card.title}`" class="page-assistant__data-card">
										<strong>{{ card.title || '当前页面数据' }}</strong>
										<pre>{{ card.content || '当前页面没有可展示的结构化内容。' }}</pre>
										<small>只读取当前页面可见内容，不代表后台全量数据</small>
									</article>
									<article v-for="card in pageCapabilityCards(message.cards)" :key="`page-capability-${card.id || card.title}`" class="page-assistant__data-card page-assistant__capability-card">
										<strong>{{ card.title || '当前页面能力清单' }}</strong>
										<div v-if="card.routes?.length" class="page-assistant__capability-list"><button v-for="item in card.routes.slice(0, 8)" :key="item.code" type="button" @click.stop="usePrompt(item.prompt || `查看${item.title}`)"><span>{{ item.title }} · {{ item.risk_level === 'readonly' ? '查询' : '生成计划' }}</span><el-icon><ArrowRight /></el-icon></button></div>
										<div v-if="card.controls?.length" class="page-assistant__capability-list"><span v-for="item in card.controls.slice(0, 8)" :key="item.key">{{ item.name }} · {{ item.risk_level === 'readonly' ? '可定位' : '需确认' }}</span></div>
										<small>已结合当前页面控件与权限目录整理，不会自动执行操作</small>
									</article>
									<article v-for="card in processActionCards(message.cards)" :key="`process-action-${card.id || card.action_code}`" class="page-assistant__data-card page-assistant__action-card">
										<strong>{{ card.title || card.action_code }}</strong>
										<small>{{ card.description || '已登记流程动作' }} · {{ card.risk_level || '需确认' }}</small>
										<el-button size="small" type="warning" plain @click="usePrompt(card.prompt || `生成“${card.title || card.action_code}”的安全执行计划（动作编码：${card.action_code}）`)">生成安全计划</el-button>
									</article>
									<article v-if="message.actionPlan?.steps?.length" class="page-assistant__data-card page-assistant__action-plan-card">
										<div class="page-assistant__action-plan-head"><strong>{{ message.actionPlan.title }}</strong><span>{{ message.actionPlan.requires_confirmation ? '需确认' : '只读' }}</span></div>
										<ol><li v-for="step in message.actionPlan.steps.slice(0, 5)" :key="step.id">{{ step.label }}</li></ol>
										<small>{{ actionPlanFieldHint(message.actionPlan) }}</small>
										<el-button size="small" type="primary" plain @click="openFullAssistantForAction(message.actionPlan)">进入完整助手继续</el-button>
									</article>
									<article v-for="card in subsystemApiCards(message.cards)" :key="'subsystem-' + (card.id || card.route_code || card.capability_code)" class="page-assistant__data-card page-assistant__subsystem-card">
										<strong>{{ card.title || '子系统 API 结果' }}</strong>
										<pre>{{ prettyJson(card.data || card.content || {}) }}</pre>
										<small>{{ card.source || '子系统' }} · {{ card.capability_code || '已审核 GET 只读能力' }}</small>
									</article>
								</div>
							<div v-if="message.actions?.length" class="page-assistant__result-actions">
								<button v-for="action in message.actions" :key="action.key" type="button" @click="openAction(action)">{{ action.title }} <el-icon><ArrowRight /></el-icon></button>
							</div>
						</div>
					</div>
				</div>

				<div class="page-assistant__suggestions" aria-label="页面快捷问题">
					<button v-for="prompt in pagePrompts" :key="prompt" type="button" :disabled="sending" @click="usePrompt(prompt)">{{ prompt }}</button>
				</div>

				<form class="page-assistant__composer" @submit.prevent="send">
					<el-input v-model="draft" type="textarea" :autosize="{ minRows: 1, maxRows: 3 }" maxlength="1000" resize="none" :placeholder="`问问当前的${pageTitle}…`" aria-label="向页面助手提问" @keydown.enter.exact.prevent="send" />
					<div class="page-assistant__composer-foot"><span>Enter 发送</span><el-button v-if="sending" text type="danger" :icon="VideoPause" @click.prevent="stopRun">停止</el-button><el-button v-else type="primary" :icon="Promotion" :disabled="!draft.trim()" native-type="submit">发送</el-button></div>
				</form>

				<footer class="page-assistant__panel-foot"><span>查询和导航可直接执行，业务写入仍需确认</span><div><el-button link type="primary" @click="dockAssistant">贴边收起</el-button><el-button link type="primary" @click="openFullAssistant">打开完整助手</el-button></div></footer>
			</section>
		</transition>

		<button class="page-assistant__launcher" type="button" aria-controls="page-assistant-panel" :aria-expanded="panelOpen" :aria-label="panelOpen ? '关闭 DMS 页面助手' : '打开 DMS 页面助手；按住可拖动，拖到屏幕边缘可贴边收起'" @pointerdown="startDrag" @click="togglePanel">
			<span class="page-assistant__orb" :class="{ 'is-busy': sending }" aria-hidden="true"><i v-for="bar in 7" :key="bar" :style="{ animationDelay: `${bar * 70}ms` }"></i></span>
			<span class="page-assistant__launcher-copy"><strong>DMS 助手</strong><small>{{ statusLabel }}</small></span>
			<span v-if="!panelOpen" class="page-assistant__launcher-hint">问我</span>
		</button>
	</div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { useI18n } from 'vue-i18n';
import { ArrowRight, Close, FullScreen, Promotion, VideoPause } from '@element-plus/icons-vue';
import { sendAssistantMessage, getAssistantRun, heartbeatAgentRun, cancelAgentRun, streamAgentRunEvents, type AssistantActionPlan, type AssistantCard, type AssistantPageContext } from '/@/api/agentAssistant';
import type { AgentRunEvent, AgentRunStatus } from '/@/api/agentRuntime';
import { ensureDynamicRoutes } from '/@/router';

type MiniStatus = AgentRunStatus | 'idle';
type MiniAction = { key: string; title: string; path: string; query?: Record<string, unknown> };
type MiniMessage = { id: string; role: 'assistant' | 'user'; content: string; actions?: MiniAction[]; cards?: AssistantCard[]; actionPlan?: AssistantActionPlan };
type DockSide = 'none' | 'left' | 'right';
type AssistantPosition = { left: number; top: number };

const POSITION_STORAGE_KEY = 'dms-page-assistant-position';
const LAUNCHER_WIDTH = 176;
const LAUNCHER_HEIGHT = 58;

const route = useRoute();
const router = useRouter();
const { t } = useI18n();
const panelOpen = ref(false);
const draft = ref('');
const sending = ref(false);
const status = ref<MiniStatus>('idle');
const sessionId = ref('');
const activeRunId = ref('');
const abortController = ref<AbortController>();
const messageListRef = ref<HTMLElement>();
const dockSide = ref<DockSide>('none');
const widgetPosition = ref<AssistantPosition>();
const suppressClick = ref(false);
const dragState = ref<{ pointerId: number; startX: number; startY: number; originLeft: number; originTop: number; moved: boolean }>();
let heartbeatTimer: number | undefined;

const messages = ref<MiniMessage[]>([
	{ id: 'welcome', role: 'assistant', content: '你好，我可以结合当前页面帮你查询、解释、查找入口或进入完整助手。' },
]);

const showLauncher = computed(() => route.path !== '/login' && route.path !== '/agent-assistant' && route.path !== '/404' && !(route.meta as any)?.hidePageAssistant);
const isDocked = computed(() => dockSide.value !== 'none');
const widgetStyle = computed(() => {
	if (!widgetPosition.value || panelOpen.value || typeof window === 'undefined') return undefined;
	const collapsedWidth = 54;
	const left = dockSide.value === 'right' ? window.innerWidth - collapsedWidth : dockSide.value === 'left' ? 0 : widgetPosition.value.left;
	return {
		left: `${left}px`,
		top: `${widgetPosition.value.top}px`,
		right: 'auto',
		bottom: 'auto',
	};
});
const pageTitle = computed(() => {
	const rawTitle = String(route.meta?.title || route.name || '当前页面');
	const translatedTitle = t(rawTitle);
	return translatedTitle === rawTitle ? rawTitle.replace(/^message\.router\./, '') : translatedTitle;
});
const statusLabel = computed(() => ({ idle: '待命中', queued: '正在接收', running: '正在思考', completed: '刚刚完成', interrupted: '已停止', failed: '暂时不可用' } as Record<string, string>)[status.value] || '待命中');
const pagePrompts = computed(() => {
	const path = route.path.toLowerCase();
	if (path.includes('gallery')) return ['找小麦机照片', '打开当前图库相册', '解释这个图库页面'];
	if (path.includes('task') || path.includes('todo')) return ['整理当前待办', '找出逾期任务', '解释任务处理流程'];
	if (path.includes('office') || path.includes('supply')) return ['查询有库存的耗材', '打开耗材领用流程', '解释当前页面'];
	if (path.includes('notice') || path.includes('bulletin')) return ['查找相关公告', '总结当前公告', '打开公告管理'];
	return ['解释当前页面', '找一下相关功能', '进入完整助手'];
});

function usePrompt(prompt: string) {
	if (prompt === '进入完整助手') {
		openFullAssistant();
		return;
	}
	draft.value = prompt;
	void send();
}

function contextualMessage(message: string) {
	const trimmed = message.trim();
	const isNavigationRequest = /(打开|进入|跳转到|前往|导航到|去看看|返回|回到|回首页|回主页|切回首页|切换到|切到)/.test(trimmed);
	const isGalleryLookup = /(图库|图片库|图库中心|相册|照片|图片)/.test(trimmed) && /(找|查|搜索|检索|打开|进入|查看)/.test(trimmed);
	// Navigation and gallery lookups already carry their own target. Sending
	// them verbatim prevents the page description from becoming a false search
	// keyword (for example, “当前页面是首页…打开图库”).
	if (isNavigationRequest || isGalleryLookup) return trimmed.slice(0, 1900);
	return `当前页面是“${pageTitle.value}”，路由为 ${route.path}。如果问题与当前页面有关，请结合这个页面场景回答；用户问题：${message}`.slice(0, 1900);
}

function shouldCapturePageContext(message: string) {
	return /(当前页面|这个页面能做什么|页面能力|可用功能|页面有哪些功能|页面结构|页面元素|页面快照|页面内容|页面诊断|控制台|网络请求|点击|点一下|按一下|按下|选择|勾选|展开|收起|关闭|刷新|重置|查询按钮|添加按钮|新增按钮|导出按钮|导入按钮|编辑按钮|查看按钮|删除按钮|多少|几根|几个|几支|剩余|库存|数量|台账|表格|列表)/i.test(message);
}

function pageInteractiveElements(root: ParentNode) {
	return Array.from(root.querySelectorAll('a,button,input,select,textarea,[role="button"]')).filter((element) => !element.closest('.page-assistant')).slice(0, 60);
}

function buildPageContext(): AssistantPageContext | null {
	if (typeof document === 'undefined') return null;
	const app = document.querySelector('#app');
	if (!app) return { path: route.path, title: pageTitle.value };
	const clone = app.cloneNode(true) as HTMLElement;
	clone.querySelectorAll('.page-assistant').forEach((node) => node.remove());
	const text = String(clone.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 5000);
	const interactive = pageInteractiveElements(clone).map((element, index) => ({
			key: `control-${index}`,
			index,
			role: element.getAttribute('role') || element.tagName.toLowerCase(),
			name: String(element.getAttribute('aria-label') || element.textContent || element.getAttribute('placeholder') || '').replace(/\s+/g, ' ').trim().slice(0, 160),
			type: element.getAttribute('type') || '',
			disabled: element.hasAttribute('disabled') || element.getAttribute('aria-disabled') === 'true',
		}))
		.filter((item) => item.name || item.role);
	const tableElements = Array.from(clone.querySelectorAll('table')).slice(0, 10);
	const tableRows = tableElements.map((table) => Array.from(table.querySelectorAll('tr')).slice(0, 40).map((row) => Array.from(row.querySelectorAll('th,td')).slice(0, 20).map((cell) => String(cell.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 160)).filter(Boolean)).filter((row) => row.length));
	const sharedHeaders = tableElements
		.map((table, index) => ({ index, className: String((table as HTMLElement).className || ''), rows: tableRows[index] || [] }))
		.find((table) => /header|thead/i.test(table.className) && table.rows[0]?.length)?.rows[0] || [];
	const tables = tableRows.map((rows, index) => ({
		key: `table-${index}`,
		headers: /header|thead/i.test(String((tableElements[index] as HTMLElement)?.className || '')) ? (rows[0] || []) : sharedHeaders,
		rows: /header|thead/i.test(String((tableElements[index] as HTMLElement)?.className || '')) ? rows.slice(1) : rows,
	})).filter((table) => table.headers.length || table.rows.length);
	return { path: route.path, title: pageTitle.value, text, interactive, tables };
}

function extractActions(cards: AssistantCard[] = []) {
	return cards.flatMap((card, index) => {
		const target = card.target || {};
		const path = String(target.path || card.path || '');
		if (!path.startsWith('/') || path.startsWith('//') || path.includes('://')) return [];
		return [{ key: `${card.kind}-${card.id || index}`, title: String(card.title || card.name || '打开结果'), path, query: target.query }];
	}).slice(0, 3);
}

function mcpCardTitle(card: AssistantCard) {
	const title = String(card.title || card.tool_code || '页面 MCP 结果');
	return title === 'browser_snapshot' ? '当前页面结构快照' : title;
}

function mcpCardContent(card: AssistantCard) {
	const content = String(card.content || '').trim();
	return content || 'MCP 已返回，但没有可展示的页面内容。请确认页面 MCP 已打开目标页面。';
}

function pageControlCards(cards?: AssistantCard[]) {
	return (cards || []).filter((card) => card.kind === 'page_control');
}

function pageDataCards(cards?: AssistantCard[]) {
	return (cards || []).filter((card) => card.kind === 'page_data');
}
function pageCapabilityCards(cards?: AssistantCard[]) {
	return (cards || []).filter((card) => card.kind === 'page_capability');
}
function processActionCards(cards?: AssistantCard[]) {
	return (cards || []).filter((card) => card.kind === 'process_action');
}

function actionPlanFieldHint(plan?: AssistantActionPlan | null) {
	if (!plan) return '';
	const properties = plan.input_schema?.properties;
	const count = properties && typeof properties === 'object' ? Object.keys(properties).length : 0;
	return count ? `已识别 ${count} 个参数，请进入完整助手填写并继续预览。` : '当前动作无需额外参数，可在完整助手中继续确认。';
}

function subsystemApiCards(cards?: AssistantCard[]) {
	return (cards || []).filter((card) => card.kind === 'subsystem_api_result');
}

function prettyJson(value: unknown) {
	const text = JSON.stringify(value || {}, null, 2);
	return text.length > 5000 ? `${text.slice(0, 4997)}...` : text;
}

function executePageControl(card: AssistantCard) {
	if (card.status !== 'ready' || card.action !== 'click') return false;
	const app = document.querySelector('#app');
	if (!app) return false;
	const elements = pageInteractiveElements(app);
	const rawIndex = card.control_index ?? String(card.control_key || '').replace(/^control-/, '');
	const index = Number(rawIndex);
	const element = Number.isInteger(index) ? elements[index] as HTMLElement | undefined : undefined;
	if (!element || element.hasAttribute('disabled') || element.getAttribute('aria-disabled') === 'true') return false;
	element.click();
	return true;
}

async function scrollMessages() {
	await nextTick();
	messageListRef.value?.scrollTo({ top: messageListRef.value.scrollHeight, behavior: 'smooth' });
}

function appendAssistantText(text: string) {
	const current = messages.value[messages.value.length - 1];
	if (current?.role === 'assistant') current.content += text;
}

async function createAssistantRun(message: string, pageContext?: AssistantPageContext | null) {
	// Page actions are short, read-only or navigational requests. Execute them
	// synchronously so the floating assistant remains useful when a local
	// deployment has no Celery worker consuming the background queue. The full
	// assistant keeps the durable background/SSE path for longer conversations.
	return (await sendAssistantMessage({
		message,
		session_id: sessionId.value || undefined,
		request_id: `page-assistant-sync-${Date.now()}`,
		deadline_seconds: 120,
		background: false,
		page_context: pageContext,
		notifyError: false,
	})).data;
}

async function handleEvent(event: AgentRunEvent) {
	if (event.event_type === 'run.running' || event.event_type === 'tool.call') status.value = 'running';
	if (event.event_type === 'output.delta') {
		appendAssistantText(String(event.payload?.text || ''));
		await scrollMessages();
	}
	if (event.event_type === 'run.completed') status.value = 'completed';
	if (event.event_type === 'run.interrupted') status.value = 'interrupted';
	if (event.event_type === 'run.failed') status.value = 'failed';
}

async function send() {
	const message = draft.value.trim();
	if (!message || sending.value) return;
	draft.value = '';
	messages.value.push({ id: `user-${Date.now()}`, role: 'user', content: message });
	messages.value.push({ id: `assistant-${Date.now()}`, role: 'assistant', content: '' });
	sending.value = true;
	status.value = 'queued';
	abortController.value = new AbortController();
	await scrollMessages();
	try {
		const run = await createAssistantRun(contextualMessage(message), shouldCapturePageContext(message) ? buildPageContext() : null);
		sessionId.value = run.session_id || sessionId.value;
		activeRunId.value = run.run_id;
		status.value = run.status;
		window.clearInterval(heartbeatTimer);
		heartbeatTimer = window.setInterval(() => {
			if (activeRunId.value && status.value === 'running') void heartbeatAgentRun(activeRunId.value).catch(() => {});
		}, 25000);
		if (!['completed', 'interrupted', 'failed'].includes(String(run.status))) await streamAgentRunEvents(run.run_id, 0, handleEvent, abortController.value.signal);
		const finalRun = (await getAssistantRun(run.run_id)).data;
		status.value = finalRun.status;
		const current = messages.value[messages.value.length - 1];
		if (current?.role === 'assistant') {
			if (!current.content) current.content = finalRun.result?.answer || '运行已结束，但没有返回可展示内容。';
			const cards = finalRun.result?.cards || [];
			current.cards = cards;
			current.actionPlan = finalRun.result?.action_plan;
			current.actions = extractActions(cards);
			const pageControlCard = cards.find((card: AssistantCard) => card.kind === 'page_control');
			if (pageControlCard?.status === 'ready') {
				const executed = executePageControl(pageControlCard);
				current.content += executed ? `\n已在当前页面点击“${pageControlCard.control_name || pageControlCard.title || '目标按钮'}”。` : '\n已识别按钮，但当前页面控件已变化，未执行点击。';
			}
			const navigationCard = cards.find((card: AssistantCard) => card.kind === 'navigation');
			const navigationAction = navigationCard ? extractActions([navigationCard])[0] : undefined;
			if (navigationAction) await openAction(navigationAction);
		}
	} catch (error: any) {
		if (error?.name === 'AbortError') return;
		status.value = 'failed';
		const current = messages.value[messages.value.length - 1];
		if (current?.role === 'assistant') current.content = '这次查询没有完成，请进入完整助手查看详细状态。';
	} finally {
		sending.value = false;
		window.clearInterval(heartbeatTimer);
		heartbeatTimer = undefined;
		await scrollMessages();
	}
}

async function stopRun() {
	abortController.value?.abort();
	if (activeRunId.value) {
		try { await cancelAgentRun(activeRunId.value, 'page_assistant_cancelled'); } catch { /* 已经结束时无需重复提示 */ }
	}
	status.value = 'interrupted';
	sending.value = false;
}

function togglePanel() {
	if (suppressClick.value) {
		suppressClick.value = false;
		return;
	}
	panelOpen.value = !panelOpen.value;
}

function clampPosition(left: number, top: number): AssistantPosition {
	const maxLeft = Math.max(12, window.innerWidth - LAUNCHER_WIDTH - 12);
	const maxTop = Math.max(12, window.innerHeight - LAUNCHER_HEIGHT - 12);
	return {
		left: Math.min(Math.max(12, left), maxLeft),
		top: Math.min(Math.max(12, top), maxTop),
	};
}

function persistPosition() {
	if (typeof window === 'undefined' || !widgetPosition.value) return;
	window.localStorage.setItem(POSITION_STORAGE_KEY, JSON.stringify({ position: widgetPosition.value, dockSide: dockSide.value }));
}

function startDrag(event: PointerEvent) {
	if (panelOpen.value || event.button !== 0) return;
	const position = widgetPosition.value || clampPosition(window.innerWidth - LAUNCHER_WIDTH - 24, window.innerHeight - LAUNCHER_HEIGHT - 24);
	widgetPosition.value = position;
	dragState.value = {
		pointerId: event.pointerId,
		startX: event.clientX,
		startY: event.clientY,
		originLeft: position.left,
		originTop: position.top,
		moved: false,
	};
	window.addEventListener('pointermove', handleDrag);
	window.addEventListener('pointerup', finishDrag, { once: true });
}

function handleDrag(event: PointerEvent) {
	const state = dragState.value;
	if (!state || state.pointerId !== event.pointerId) return;
	const left = state.originLeft + event.clientX - state.startX;
	const top = state.originTop + event.clientY - state.startY;
	if (!state.moved && Math.hypot(event.clientX - state.startX, event.clientY - state.startY) > 5) state.moved = true;
	if (state.moved) {
		event.preventDefault();
		dockSide.value = 'none';
		widgetPosition.value = clampPosition(left, top);
	}
}

function finishDrag(event: PointerEvent) {
	const state = dragState.value;
	if (!state || state.pointerId !== event.pointerId) return;
	window.removeEventListener('pointermove', handleDrag);
	dragState.value = undefined;
	if (!state.moved || !widgetPosition.value) return;
	const midpoint = (window.innerWidth - LAUNCHER_WIDTH) / 2;
	const side: DockSide = widgetPosition.value.left < midpoint ? 'left' : 'right';
	dockSide.value = side;
	widgetPosition.value = clampPosition(side === 'left' ? 12 : window.innerWidth - LAUNCHER_WIDTH - 12, widgetPosition.value.top);
	persistPosition();
	suppressClick.value = true;
	window.setTimeout(() => { suppressClick.value = false; }, 0);
}

function dockAssistant() {
	const currentLeft = widgetPosition.value?.left ?? window.innerWidth - LAUNCHER_WIDTH - 24;
	const side: DockSide = currentLeft < (window.innerWidth - LAUNCHER_WIDTH) / 2 ? 'left' : 'right';
	dockSide.value = side;
	widgetPosition.value = clampPosition(side === 'left' ? 12 : window.innerWidth - LAUNCHER_WIDTH - 12, widgetPosition.value?.top ?? window.innerHeight - LAUNCHER_HEIGHT - 24);
	panelOpen.value = false;
	persistPosition();
}

function keepWidgetInViewport() {
	if (widgetPosition.value) widgetPosition.value = clampPosition(widgetPosition.value.left, widgetPosition.value.top);
}

async function openAction(action: MiniAction) {
	panelOpen.value = false;
	const location = { path: action.path, query: action.query as Record<string, string> | undefined };
	// Page assistants can be opened before backend-controlled routes finish
	// loading. Resolve only after the same dynamic-route bootstrap used by the
	// main router, otherwise a valid menu target can briefly fall through to 404.
	await ensureDynamicRoutes(false);
	const resolved = router.resolve(location);
	if (resolved.matched.some((record) => ['notFound', 'noPower'].includes(String(record.name)))) return;
	await router.push(location);
}

function openFullAssistant() {
	panelOpen.value = false;
	void router.push({ path: '/agent-assistant', query: { from: route.path, page: pageTitle.value } });
}

function openFullAssistantForAction(plan?: AssistantActionPlan | null) {
	if (!plan) return;
	panelOpen.value = false;
	void router.push({ path: '/agent-assistant', query: { from: route.path, page: pageTitle.value, action_code: plan.action_code, action_title: plan.title } });
}

watch(() => route.path, () => {
	if (route.path === '/agent-assistant' || route.path === '/login') panelOpen.value = false;
});

onMounted(() => {
	try {
		const saved = JSON.parse(window.localStorage.getItem(POSITION_STORAGE_KEY) || 'null');
		if (saved?.position) widgetPosition.value = clampPosition(Number(saved.position.left), Number(saved.position.top));
		if (saved?.dockSide === 'left' || saved?.dockSide === 'right') dockSide.value = saved.dockSide;
	} catch {
		// 本地位置损坏时使用默认右下角入口。
	}
	window.addEventListener('resize', keepWidgetInViewport);
});

onBeforeUnmount(() => {
	abortController.value?.abort();
	window.clearInterval(heartbeatTimer);
	window.removeEventListener('pointermove', handleDrag);
	window.removeEventListener('pointerup', finishDrag);
	window.removeEventListener('resize', keepWidgetInViewport);
});
</script>

<style scoped>
.page-assistant { position: fixed; right: 24px; bottom: 24px; z-index: 3000; display: flex; align-items: flex-end; flex-direction: column; gap: 12px; font-family: var(--el-font-family); }
.page-assistant__launcher { display: flex; align-items: center; gap: 10px; min-width: 154px; padding: 9px 14px 9px 10px; border: 1px solid rgba(255, 255, 255, .7); border-radius: 999px; background: linear-gradient(135deg, #1d5fd1, #7147d8); box-shadow: 0 12px 30px rgba(43, 69, 145, .25); color: #fff; cursor: grab; touch-action: none; transition: transform .2s ease, box-shadow .2s ease; }
.page-assistant__launcher:hover { transform: translateY(-2px); box-shadow: 0 16px 34px rgba(43, 69, 145, .33); }
.page-assistant__launcher-copy { display: flex; align-items: flex-start; flex: 1; flex-direction: column; text-align: left; }
.page-assistant__launcher-copy strong { font-size: 13px; line-height: 1.2; }
.page-assistant__launcher-copy small { margin-top: 2px; color: rgba(255, 255, 255, .78); font-size: 11px; }
.page-assistant__launcher-hint { padding: 3px 7px; border: 1px solid rgba(255, 255, 255, .25); border-radius: 999px; color: rgba(255, 255, 255, .82); font-size: 11px; }
.page-assistant__orb, .page-assistant__mini-orb { display: flex; align-items: center; justify-content: center; gap: 2px; border-radius: 50%; background: rgba(255, 255, 255, .18); box-shadow: inset 0 0 0 1px rgba(255, 255, 255, .3), 0 0 0 5px rgba(255, 255, 255, .08); }
.page-assistant__orb { width: 36px; height: 36px; }
.page-assistant__mini-orb { width: 30px; height: 30px; }
.page-assistant__orb i, .page-assistant__mini-orb i { display: block; width: 2px; height: 9px; border-radius: 99px; background: #fff; animation: page-assistant-wave 1.1s ease-in-out infinite; }
.page-assistant__orb.is-busy i { animation-duration: .65s; }
.page-assistant__panel { display: flex; width: min(390px, calc(100vw - 28px)); max-height: min(650px, calc(100vh - 100px)); flex-direction: column; overflow: hidden; border: 1px solid var(--el-border-color-lighter); border-radius: 18px; background: var(--el-bg-color); box-shadow: 0 20px 60px rgba(31, 45, 75, .2); }
.page-assistant__panel-head { display: flex; align-items: center; justify-content: space-between; padding: 15px 16px 12px; background: linear-gradient(135deg, #f2f6ff, #f8f4ff); }
.page-assistant__identity, .page-assistant__panel-actions { display: flex; align-items: center; gap: 10px; }
.page-assistant__identity > div { display: flex; flex-direction: column; }
.page-assistant__identity h2 { margin: 0; color: var(--el-text-color-primary); font-size: 14px; font-weight: 600; }
.page-assistant__identity small { margin-top: 3px; color: var(--el-text-color-secondary); font-size: 11px; }
.page-assistant__context { display: flex; align-items: center; gap: 6px; padding: 9px 16px; border-bottom: 1px solid var(--el-border-color-lighter); color: var(--el-text-color-secondary); font-size: 11px; }
.page-assistant__context-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--el-color-success); box-shadow: 0 0 0 4px var(--el-color-success-light-8); }
.page-assistant__context code { max-width: 130px; margin-left: auto; overflow: hidden; color: var(--el-text-color-placeholder); text-overflow: ellipsis; white-space: nowrap; }
.page-assistant__messages { min-height: 180px; max-height: 330px; padding: 14px; overflow: auto; background: var(--el-fill-color-lighter); }
.page-assistant__message { display: flex; align-items: flex-start; gap: 8px; margin-bottom: 14px; }
.page-assistant__message:last-child { margin-bottom: 0; }
.page-assistant__message.is-user { flex-direction: row-reverse; }
.page-assistant__message-avatar { display: grid; width: 26px; height: 26px; flex: 0 0 26px; place-items: center; border-radius: 9px; background: #e7edff; color: var(--el-color-primary); font-size: 10px; font-weight: 700; }
.page-assistant__message.is-user .page-assistant__message-avatar { background: var(--el-color-primary); color: #fff; }
.page-assistant__message-body { max-width: 82%; }
.page-assistant__message-body > strong { display: block; margin: 2px 0 4px; color: var(--el-text-color-secondary); font-size: 11px; }
.page-assistant__message.is-user .page-assistant__message-body { text-align: right; }
.page-assistant__message-body p { margin: 0; padding: 9px 11px; border: 1px solid var(--el-border-color-lighter); border-radius: 4px 12px 12px; background: var(--el-bg-color); color: var(--el-text-color-primary); font-size: 13px; line-height: 1.55; white-space: pre-wrap; word-break: break-word; }
.page-assistant__message.is-user .page-assistant__message-body p { border-radius: 12px 4px 12px 12px; background: #eaf1ff; color: #214b99; text-align: left; }
.page-assistant__typing { display: flex; gap: 4px; padding: 12px; border-radius: 4px 12px 12px; background: var(--el-bg-color); }
.page-assistant__typing i { width: 5px; height: 5px; border-radius: 50%; background: var(--el-color-primary); animation: page-assistant-dot 1s ease-in-out infinite; }
.page-assistant__typing i:nth-child(2) { animation-delay: .15s; }.page-assistant__typing i:nth-child(3) { animation-delay: .3s; }
.page-assistant__result-actions { display: grid; gap: 6px; margin-top: 7px; }
.page-assistant__result-actions button { display: flex; align-items: center; justify-content: space-between; gap: 6px; padding: 7px 9px; border: 1px solid var(--el-color-primary-light-7); border-radius: 8px; background: var(--el-color-primary-light-9); color: var(--el-color-primary); cursor: pointer; font-size: 12px; text-align: left; }
.page-assistant__result-actions button:hover { background: var(--el-color-primary-light-8); }
.page-assistant__cards { display: grid; gap: 7px; margin-top: 7px; }
.page-assistant__mcp-card { overflow: hidden; border: 1px solid var(--el-border-color-lighter); border-radius: 10px; background: var(--el-bg-color); }
.page-assistant__mcp-card-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 8px 10px; border-bottom: 1px solid var(--el-border-color-lighter); background: var(--el-color-primary-light-9); color: var(--el-text-color-primary); font-size: 11px; }
.page-assistant__mcp-card-head span { overflow: hidden; color: var(--el-text-color-secondary); text-overflow: ellipsis; white-space: nowrap; }
.page-assistant__mcp-card pre { max-height: 190px; margin: 0; padding: 9px 10px; overflow: auto; color: var(--el-text-color-primary); font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 11px; line-height: 1.5; white-space: pre-wrap; word-break: break-word; }
.page-assistant__mcp-card-hint { display: block; padding: 0 10px 8px; color: var(--el-color-warning); font-size: 10px; }
.page-assistant__control-card { display: grid; gap: 3px; padding: 9px 10px; border: 1px solid var(--el-color-success-light-5); border-radius: 10px; background: var(--el-color-success-light-9); color: var(--el-text-color-primary); font-size: 11px; }
.page-assistant__control-card span { font-weight: 600; }
.page-assistant__control-card small { color: var(--el-text-color-secondary); line-height: 1.4; }
.page-assistant__data-card { overflow: hidden; border: 1px solid var(--el-color-info-light-5); border-radius: 10px; background: var(--el-color-info-light-9); color: var(--el-text-color-primary); font-size: 11px; }
.page-assistant__data-card strong, .page-assistant__data-card small { display: block; padding: 8px 10px 0; }
.page-assistant__data-card pre { max-height: 180px; margin: 0; padding: 7px 10px; overflow: auto; color: var(--el-text-color-primary); font-size: 11px; line-height: 1.45; white-space: pre-wrap; word-break: break-word; }
.page-assistant__data-card small { padding: 0 10px 8px; color: var(--el-text-color-secondary); }
.page-assistant__subsystem-card { border-color: var(--el-color-success-light-5); background: var(--el-color-success-light-9); }
.page-assistant__capability-card { border-color: var(--el-color-primary-light-5); background: var(--el-color-primary-light-9); }
.page-assistant__capability-list { display: grid; gap: 4px; padding: 7px 10px 0; }
.page-assistant__capability-list button { display: flex; align-items: center; justify-content: space-between; gap: 6px; width: 100%; padding: 5px 7px; border: 0; border-radius: 6px; background: rgb(255 255 255 / 65%); color: var(--el-color-primary); cursor: pointer; line-height: 1.35; text-align: left; }
.page-assistant__capability-list button:hover { background: rgb(255 255 255 / 95%); }
.page-assistant__action-card { border-color: var(--el-color-warning-light-5); background: var(--el-color-warning-light-9); }
.page-assistant__action-plan-card { border-color: var(--el-color-warning-light-5); background: #fffaf0; }
.page-assistant__action-plan-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 8px 10px 0; }
.page-assistant__action-plan-head span { color: var(--el-color-warning); font-size: 10px; }
.page-assistant__action-plan-card ol { display: grid; gap: 4px; margin: 7px 10px; padding-left: 18px; color: var(--el-text-color-regular); font-size: 10px; line-height: 1.4; }
.page-assistant__action-plan-card .el-button { margin: 0 10px 9px; }
.page-assistant__suggestions { display: flex; gap: 6px; padding: 10px 14px 4px; overflow-x: auto; }
.page-assistant__suggestions button { flex: 0 0 auto; padding: 5px 9px; border: 1px solid var(--el-border-color); border-radius: 999px; background: var(--el-bg-color); color: var(--el-text-color-secondary); cursor: pointer; font-size: 11px; white-space: nowrap; }
.page-assistant__suggestions button:hover { border-color: var(--el-color-primary-light-5); color: var(--el-color-primary); }
.page-assistant__composer { padding: 8px 14px 10px; }
.page-assistant__composer :deep(.el-textarea__inner) { padding: 9px 10px; border-radius: 10px; box-shadow: none; font-size: 13px; }
.page-assistant__composer-foot { display: flex; align-items: center; justify-content: space-between; margin-top: 6px; color: var(--el-text-color-placeholder); font-size: 10px; }
.page-assistant__panel-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 9px 14px; border-top: 1px solid var(--el-border-color-lighter); color: var(--el-text-color-placeholder); font-size: 10px; }
.page-assistant__panel-foot > div { display: flex; flex: 0 0 auto; gap: 2px; }
.page-assistant.is-docked .page-assistant__launcher { width: 54px; min-width: 54px; padding: 9px; border-radius: 16px; }
.page-assistant.is-docked .page-assistant__launcher-copy, .page-assistant.is-docked .page-assistant__launcher-hint { display: none; }
.page-assistant.is-docked-left .page-assistant__launcher { border-radius: 0 16px 16px 0; }
.page-assistant.is-docked-right .page-assistant__launcher { border-radius: 16px 0 0 16px; }
.page-assistant.is-docked .page-assistant__launcher:hover { transform: translateX(2px); }
.page-assistant.is-docked-right .page-assistant__launcher:hover { transform: translateX(-2px); }
.page-assistant button:focus-visible, .page-assistant textarea:focus-visible, .page-assistant :deep(.el-button:focus-visible) { outline: 2px solid var(--el-color-primary); outline-offset: 2px; }
@keyframes page-assistant-wave { 0%, 100% { height: 7px; opacity: .65; } 50% { height: 15px; opacity: 1; } }
@keyframes page-assistant-dot { 0%, 100% { transform: translateY(0); opacity: .45; } 50% { transform: translateY(-3px); opacity: 1; } }
.page-assistant-panel-enter-active, .page-assistant-panel-leave-active { transition: opacity .2s ease, transform .2s ease; transform-origin: bottom right; }
.page-assistant-panel-enter-from, .page-assistant-panel-leave-to { opacity: 0; transform: translateY(10px) scale(.96); }
@media (max-width: 680px) { .page-assistant { right: 12px !important; bottom: 12px !important; left: auto !important; top: auto !important; align-items: flex-end; }.page-assistant__panel { width: min(100%, 430px); max-height: calc(100vh - 82px); }.page-assistant__launcher { min-width: 144px; } }
@media (prefers-reduced-motion: reduce) { .page-assistant__orb i, .page-assistant__mini-orb i, .page-assistant__typing i { animation: none; } }
</style>
