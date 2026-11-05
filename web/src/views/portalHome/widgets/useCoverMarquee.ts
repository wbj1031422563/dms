/**
 * useCoverMarquee：封面轮播（原样抽自旧首页 home/index.vue 的 createHomeCoverMarquee）。
 *
 * 行为保持一致：双 segment 复制无缝循环 / 悬停暂停 / 页面隐藏停表 / ResizeObserver 重测步长。
 * 与旧实现的两处工程化差异（视觉零影响）：
 *   1. dwell/move 时长可由 config 覆盖（旧为文件级常量 2000/480）；
 *   2. setupResizeObserver 重复调用时先断开旧观察器（旧首页 onMounted+onActivated 双调用会泄漏一个）。
 */
import { computed, nextTick, ref, watch } from 'vue';

/** 封面轮播：每张静止展示时长（毫秒），再滑到下一张 */
const DEFAULT_DWELL_MS = 2000;
/** 封面轮播：横向切换动画时长（毫秒） */
const DEFAULT_MOVE_MS = 480;

export type CoverMarqueeConfig = {
	getRows: () => unknown[];
	getLoading: () => boolean;
	getPaused: () => boolean;
	/** 覆盖每张停留时长（对应 party-carousel 的 config.interval） */
	dwellMs?: number;
	/** 覆盖切换动画时长 */
	moveMs?: number;
};

export function useCoverMarquee(config: CoverMarqueeConfig) {
	const dwellMs = () => (config.dwellMs && config.dwellMs > 0 ? config.dwellMs : DEFAULT_DWELL_MS);
	const moveMs = () => (config.moveMs && config.moveMs > 0 ? config.moveMs : DEFAULT_MOVE_MS);

	let dwellTimer: ReturnType<typeof setTimeout> | null = null;
	let transitionCleanup: (() => void) | null = null;
	let resizeObserver: ResizeObserver | null = null;
	let isAnimating = false;
	let pageHidden = false;
	const onVisibilityChange = () => {
		pageHidden = document.hidden;
		if (pageHidden) {
			clearDwell();
			clearTransition();
		} else if (config.getRows().length > 1 && !config.getPaused() && !config.getLoading()) {
			measureStep();
			scheduleDwell();
		}
	};

	const outerRef = ref<HTMLElement | null>(null);
	const trackRef = ref<HTMLElement | null>(null);
	const translate = ref(0);
	const noTransition = ref(false);
	const stepPx = ref(0);
	const loopWidth = ref(0);

	const trackStyle = computed(() => ({
		transform: `translate3d(${translate.value}px,0,0)`,
		transition: noTransition.value ? 'none' : `transform ${moveMs()}ms ease`,
	}));

	const slideItemStyle = computed(() => {
		const w = stepPx.value;
		if (w <= 0) return {};
		return {
			flex: `0 0 ${w}px`,
			width: `${w}px`,
			minWidth: `${w}px`,
		};
	});

	const clearDwell = () => {
		if (dwellTimer != null) {
			clearTimeout(dwellTimer);
			dwellTimer = null;
		}
	};

	const clearTransition = () => {
		if (transitionCleanup) {
			transitionCleanup();
			transitionCleanup = null;
		}
	};

	const measureStep = () => {
		const outer = outerRef.value;
		if (!outer) {
			stepPx.value = 0;
			loopWidth.value = 0;
			return;
		}
		const w = Math.max(0, Math.round(outer.clientWidth));
		const n = config.getRows().length;
		stepPx.value = w;
		loopWidth.value = n > 0 ? n * w : 0;
	};

	const scheduleDwell = () => {
		clearDwell();
		if (config.getRows().length <= 1 || config.getPaused() || config.getLoading()) return;
		dwellTimer = setTimeout(() => {
			dwellTimer = null;
			if (config.getRows().length <= 1 || config.getPaused()) return;
			moveByDirection(1);
		}, dwellMs());
	};

	const runAnimatedMove = (target: number, willSnapLoop: boolean) => {
		const track = trackRef.value;
		if (!track) return;

		isAnimating = true;
		clearTransition();

		let settled = false;
		let moveFallbackTimer: ReturnType<typeof setTimeout> | null = null;

		const finish = () => {
			if (settled) return;
			settled = true;
			if (moveFallbackTimer != null) {
				clearTimeout(moveFallbackTimer);
				moveFallbackTimer = null;
			}
			track.removeEventListener('transitionend', onEnd);
			transitionCleanup = null;
			if (willSnapLoop) {
				noTransition.value = true;
				translate.value = 0;
				requestAnimationFrame(() => {
					requestAnimationFrame(() => {
						noTransition.value = false;
						isAnimating = false;
						scheduleDwell();
					});
				});
			} else {
				isAnimating = false;
				scheduleDwell();
			}
		};

		const onEnd = (e: TransitionEvent) => {
			if (e.propertyName !== 'transform' || e.target !== track) return;
			finish();
		};

		track.addEventListener('transitionend', onEnd);
		transitionCleanup = () => {
			track.removeEventListener('transitionend', onEnd);
			if (moveFallbackTimer != null) {
				clearTimeout(moveFallbackTimer);
				moveFallbackTimer = null;
			}
		};

		moveFallbackTimer = setTimeout(() => {
			moveFallbackTimer = null;
			finish();
		}, moveMs() + 80);

		translate.value = target;
	};

	/** dir 1 = 下一张（向左），-1 = 上一张（向右） */
	const moveByDirection = (dir: 1 | -1) => {
		if (config.getRows().length <= 1) return;
		const step = stepPx.value;
		const loopW = loopWidth.value;
		if (step <= 0 || loopW <= 0) {
			measureStep();
			scheduleDwell();
			return;
		}

		clearTransition();

		let target = translate.value - dir * step;

		if (dir === -1 && target > 0) {
			noTransition.value = true;
			translate.value = -loopW + step;
			requestAnimationFrame(() => {
				noTransition.value = false;
				scheduleDwell();
			});
			return;
		}

		if (dir === 1 && Math.abs(target) >= loopW) {
			target = -loopW;
		}

		const willSnapLoop = dir === 1 && Math.abs(target) >= loopW - 1;
		runAnimatedMove(target, willSnapLoop);
	};

	const next = () => {
		clearDwell();
		clearTransition();
		moveByDirection(1);
	};

	const prev = () => {
		clearDwell();
		clearTransition();
		moveByDirection(-1);
	};

	watch(
		() => [config.getLoading(), config.getRows().length] as const,
		([loading, len], prevState) => {
			if (loading) return;
			const prevLen = prevState?.[1];
			if (prevLen != null && len !== prevLen) {
				translate.value = 0;
				noTransition.value = true;
			}
			nextTick(() => {
				measureStep();
				if (prevLen != null && len !== prevLen) {
					requestAnimationFrame(() => {
						noTransition.value = false;
					});
				}
				clearDwell();
				clearTransition();
				if (len > 1 && !config.getPaused()) {
					scheduleDwell();
				}
			});
		},
		{ flush: 'post' },
	);

	watch(
		() => config.getPaused(),
		(paused) => {
			if (paused) {
				clearDwell();
				clearTransition();
			} else if (config.getRows().length > 1 && !config.getLoading()) {
				scheduleDwell();
			}
		},
	);

	const setupResizeObserver = () => {
		nextTick(() => {
			const el = outerRef.value;
			if (!el || typeof ResizeObserver === 'undefined') return;
			// 重复调用（onMounted + onActivated）时先断开旧观察器，避免泄漏
			if (resizeObserver != null) {
				resizeObserver.disconnect();
				resizeObserver = null;
			}
			resizeObserver = new ResizeObserver(() => {
				measureStep();
				const loopW = loopWidth.value;
				if (loopW > 0 && Math.abs(translate.value) >= loopW) {
					noTransition.value = true;
					translate.value = 0;
					requestAnimationFrame(() => {
						noTransition.value = false;
					});
				}
				// 窗口变化后重排轮播计时，避免残留旧定时器导致卡顿
				clearDwell();
				clearTransition();
				if (config.getRows().length > 1 && !config.getPaused() && !config.getLoading() && !pageHidden) {
					scheduleDwell();
				}
			});
			resizeObserver.observe(el);
			document.removeEventListener('visibilitychange', onVisibilityChange);
			document.addEventListener('visibilitychange', onVisibilityChange);
		});
	};

	const cleanup = () => {
		clearDwell();
		clearTransition();
		if (resizeObserver != null) {
			resizeObserver.disconnect();
			resizeObserver = null;
		}
		document.removeEventListener('visibilitychange', onVisibilityChange);
	};

	return {
		outerRef,
		trackRef,
		trackStyle,
		slideItemStyle,
		next,
		prev,
		setupResizeObserver,
		cleanup,
	};
}
