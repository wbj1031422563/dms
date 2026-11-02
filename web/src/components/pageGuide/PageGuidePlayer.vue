<template>
	<!-- eslint-disable-next-line vue/no-multiple-template-root -->
	<!-- 正常引导播放 -->
	<el-tour v-if="!pickMode" v-model="open" @close="onTourClose" @finish="onTourFinish">
		<el-tour-step
			v-for="(s, i) in steps"
			:key="s.id || i"
			:target="s.target"
			:title="s.title || undefined"
			:description="s.description || undefined"
		/>
	</el-tour>

	<!-- 点选模式：浮条 + 高亮框 -->
	<!-- eslint-disable-next-line vue/no-multiple-template-root -->
	<template v-if="pickMode">
		<div class="guide-pick-bar">
			<span>点选模式：请按引导顺序点击页面区域（已选 {{ picked.length }} 个）</span>
			<el-button size="small" type="primary" @click="finishPick">完成</el-button>
			<el-button size="small" @click="cancelPick">取消</el-button>
		</div>
		<div v-if="highlightStyle" class="guide-pick-highlight" :style="highlightStyle">
			<span class="guide-pick-num">{{ picked.length }}</span>
		</div>
	</template>
</template>

<script setup lang="ts" name="PageGuidePlayer">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import { request } from '/@/utils/service';
import { anchorSrcOf, anchorTextOf, buildSelector, normalizeSrcBase } from '/@/utils/guideSelector';

/**
 * 页面引导全局播放器（挂载在 layout 根组件）。
 *
 * 双模式：
 * 1. 播放模式：路由变化时拉取当前路径的待展示引导（已发布、未完成），
 *    用 el-tour 渲染；关闭或走完都标记完成 —— 每条引导对每个用户只打扰一次。
 * 2. 点选模式（路由带 ?guidePick=1，由管理页 iframe 打开）：
 *    点击页面元素自动生成唯一 CSS 选择器，按点击顺序记录，
 *    「完成」通过 postMessage 回传管理页（新标签页场景走 sessionStorage 兜底）。
 */
const route = useRoute();
const router = useRouter();
const open = ref(false);
const steps = ref<any[]>([]);
const tourId = ref<number | null>(null);
const recorded = ref(false);

// ── 锚点解析：选择器失效（0 个或多个匹配）时按文本/图片锚点重新定位 ──
const resolveSteps = (rawSteps: any[]): any[] => {
	const out: any[] = [];
	for (const s of rawSteps) {
		let target: string | null = null;
		if (s.target && document.querySelectorAll(s.target).length === 1) target = s.target;
		if (!target && s.anchor_text) {
			const txt = String(s.anchor_text).trim();
			const cands = Array.from(document.querySelectorAll('*')).filter(
				(e) => (e.textContent || '').trim() === txt && e.children.length <= 3
			);
			if (cands.length === 1) target = buildSelector(cands[0]);
		}
		if (!target && s.anchor_src) {
			const base = String(s.anchor_src);
			const cands = Array.from(document.querySelectorAll('img')).filter(
				(img) => normalizeSrcBase(img.getAttribute('src') || '') === base
			);
			if (cands.length === 1) target = buildSelector(cands[0]);
		}
		if (target) {
			out.push({ ...s, target });
		} else {
			console.warn('[页面引导] 步骤无法定位，已跳过：', s.title || s.target);
		}
	}
	return out;
};

// ── 跨页面分组播放：步骤按 route 分组，组内 el-tour 一次播完，组结束导航到下一组 ──
const groups = ref<{ route: string; steps: any[] }[]>([]);
const groupIndex = ref(0);
const tourActive = ref(false);
let advanceHandled = false;

const buildGroups = (rawSteps: any[]): { route: string; steps: any[] }[] => {
	const gs: { route: string; steps: any[] }[] = [];
	let cur: { route: string; steps: any[] } | null = null;
	for (const s of rawSteps) {
		const r = String(s.route || '').trim();
		if (!cur || cur.route !== r) {
			cur = { route: r, steps: [] };
			gs.push(cur);
		}
		cur.steps.push(s);
	}
	return gs;
};

const playCurrentGroup = (attempt = 0) => {
	const group = groups.value[groupIndex.value];
	if (!group) return;
	const resolved = resolveSteps(group.steps);
	if (!resolved.length) {
		if (attempt < 2) {
			setTimeout(() => playCurrentGroup(attempt + 1), 700);
			return;
		}
		advance(); // 整组定位失败（页面未就绪等）→ 跳到下一组
		return;
	}
	if (resolved.length < group.steps.length && attempt < 2) {
		setTimeout(() => playCurrentGroup(attempt + 1), 700);
		return;
	}
	steps.value = resolved;
	open.value = true;
};

const recordComplete = () => {
	if (previewMode.value || tourId.value == null || recorded.value) return;
	recorded.value = true;
	request({
		url: '/api/page_guide/tours/complete/',
		method: 'post',
		data: { tour_id: tourId.value },
	}).catch(() => {});
};

// 组结束（完成按钮 / 关闭）统一走这里：有下一组 → 导航或续播；没有 → 记录完成
const advance = () => {
	if (advanceHandled) return;
	advanceHandled = true;
	open.value = false;
	groupIndex.value += 1;
	const next = groups.value[groupIndex.value];
	if (next) {
		if (next.route && next.route !== route.path) {
			router.push(next.route); // 跨页面：路由变化后 watch 继续播下一组
		} else {
			setTimeout(() => {
				advanceHandled = false;
				playCurrentGroup();
			}, 300);
		}
	} else {
		tourActive.value = false;
		recordComplete();
	}
};

const onTourFinish = () => advance();
const onTourClose = () => advance();

const startTour = (rawSteps: any[]) => {
	groups.value = buildGroups(rawSteps);
	groupIndex.value = 0;
	tourActive.value = true;
	advanceHandled = false;
	const first = groups.value[0];
	if (first && first.route && first.route !== route.path) {
		router.push(first.route);
	} else {
		playCurrentGroup();
	}
};

// ── 播放模式 ──────────────────────────────
const fetchActive = async () => {
	try {
		const res: any = await request({
			url: '/api/page_guide/tours/active/',
			method: 'get',
			params: { path: route.path },
		});
		if (res.code === 2000 && res.data) {
			tourId.value = res.data.id;
			recorded.value = false;
			startTour(res.data.steps || []);
		}
	} catch {
		// 未登录/无引导时静默
	}
};

// 预览模式：URL 带 ?guidePreview=<id>，在目标页面直接播放指定引导（不记完成）
const fetchPreview = async () => {
	try {
		const res: any = await request({
			url: `/api/page_guide/tours/${String(route.query.guidePreview)}/`,
			method: 'get',
		});
		if (res.code === 2000 && res.data) {
			tourId.value = null;
			startTour(res.data.steps || []);
		}
	} catch {
		// 静默
	}
};

// ── 点选模式 ──────────────────────────────
const pickMode = computed(() => route.query.guidePick === '1');
const previewMode = computed(() => Boolean(route.query.guidePreview));
const picked = ref<{ target: string; anchor_text: string; anchor_src: string; route: string }[]>([]);
const highlightStyle = ref<Record<string, string> | null>(null);
const pickEl = ref<Element | null>(null);

const updateHighlight = () => {
	if (!pickEl.value) return;
	const rect = pickEl.value.getBoundingClientRect();
	highlightStyle.value = {
		left: `${rect.left}px`,
		top: `${rect.top}px`,
		width: `${rect.width}px`,
		height: `${rect.height}px`,
	};
};

const onPickClick = (ev: MouseEvent) => {
	const el = ev.target as Element;
	if (!el || !(el instanceof Element)) return;
	// 浮条/高亮框自身不参与点选
	if (el.closest('.guide-pick-bar') || el.closest('.guide-pick-highlight')) return;
	ev.preventDefault();
	ev.stopPropagation();
	const sel = buildSelector(el);
	if (!sel || sel === 'body') {
		ElMessage.warning('未识别到可用的元素选择器，请点击更具体的区域');
		return;
	}
	if (picked.value.some((p) => p.target === sel)) {
		ElMessage.info('该区域已点选，继续点选下一个');
		return;
	}
	picked.value.push({
		target: sel,
		anchor_text: anchorTextOf(el),
		anchor_src: anchorSrcOf(el),
		route: route.path,
	});
	pickEl.value = el;
	updateHighlight();
	ElMessage.success(`已选中第 ${picked.value.length} 个区域`);
};

const emitPickResult = (result: { target: string; anchor_text: string; anchor_src: string; route: string }[] | null) => {
	// 双通道：sessionStorage 永远写一份（管理页轮询兜底），iframe 场景再加 postMessage 即时回传
	sessionStorage.setItem('pageGuidePickResult', JSON.stringify(result));
	if (window.parent !== window) {
		window.parent.postMessage({ type: 'page-guide-picked', steps: result }, location.origin);
	}
};
const finishPick = () => {
	if (!picked.value.length) {
		ElMessage.warning('还没有点选任何区域，请先点击页面元素');
		return;
	}
	emitPickResult(picked.value);
	ElMessage.success(`已回传 ${picked.value.length} 个步骤，可返回管理页查看`);
};
const cancelPick = () => {
	emitPickResult(null);
	ElMessage.info('已取消点选');
};

watch(
	() => route.path,
	() => {
		if (!pickMode.value && !previewMode.value) {
			if (tourActive.value && groups.value.length) {
				// 跨页面引导：路由跳转后继续播当前组
				advanceHandled = false;
				playCurrentGroup();
			} else {
				fetchActive();
			}
		}
	}
);
onMounted(() => {
	if (pickMode.value) {
		document.addEventListener('click', onPickClick, true);
		// 高亮框跟随滚动/窗口变化
		window.addEventListener('scroll', updateHighlight, true);
		window.addEventListener('resize', updateHighlight);
	} else if (previewMode.value) {
		fetchPreview();
	} else {
		fetchActive();
	}
});
onUnmounted(() => {
	document.removeEventListener('click', onPickClick, true);
	window.removeEventListener('scroll', updateHighlight, true);
	window.removeEventListener('resize', updateHighlight);
});
</script>

<style scoped lang="scss">
.guide-pick-bar {
	position: fixed;
	top: 16px;
	left: 50%;
	transform: translateX(-50%);
	z-index: 3000;
	display: flex;
	align-items: center;
	gap: 12px;
	padding: 10px 16px;
	background: #fff;
	border-radius: 8px;
	box-shadow: 0 4px 16px rgba(0, 0, 0, 0.2);
	font-size: 13px;
	color: #303133;
}
.guide-pick-highlight {
	position: fixed;
	z-index: 2999;
	border: 2px dashed #409eff;
	border-radius: 4px;
	pointer-events: none;
	.guide-pick-num {
		position: absolute;
		top: -14px;
		left: -14px;
		width: 24px;
		height: 24px;
		line-height: 24px;
		text-align: center;
		background: #409eff;
		color: #fff;
		border-radius: 50%;
		font-size: 13px;
	}
}
</style>
