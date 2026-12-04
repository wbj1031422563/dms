import { computed, onBeforeUnmount, onMounted, ref, watch, type ComputedRef, type Ref } from 'vue';

export type PortalLayoutMode = 'balanced' | 'fixed';
export type AdaptiveWidget = { id: string | number; title?: string; placeholder?: boolean; layout?: { slot?: string; sort?: number }; [key: string]: any };
export type AdaptiveSlot = { flag: string; size?: string };
export type AdaptiveColumn = { flag: string; label: string; size?: string; items: AdaptiveWidget[]; estimatedHeight: number };

type AdaptiveLayoutSource = {
	slots: ComputedRef<AdaptiveSlot[]>;
	widgets: Ref<AdaptiveWidget[]>;
	widgetsBySlot: (flag: string) => AdaptiveWidget[];
};

const COLUMN_GAP = 16;
const MIN_COLUMN_WIDTH = 320;
const MAX_COLUMN_COUNT = 4;
const STABLE_WIDGET_TYPES = new Set(['app-shortcuts', 'sso-app-grid']);

function readLayoutMode(): PortalLayoutMode {
	try {
		return window.localStorage.getItem('dms.portal.layout-mode') === 'fixed' ? 'fixed' : 'balanced';
	} catch {
		return 'balanced';
	}
}

/**
 * 门户浏览态自适应布局：
 * - 根据内容区宽度推导可用列数，不把 3 栏写死在 CSS 中；
 * - 首屏先用估算高度分配，ResizeObserver 获取真实卡片高度后重新均衡；
 * - 只改变浏览态渲染顺序，个人布局保存仍由 slot/sort 负责。
 */
export function usePortalAdaptiveLayout({ slots, widgets, widgetsBySlot }: AdaptiveLayoutSource) {
	const displayCanvas = ref<HTMLElement | null>(null);
	const canvasWidth = ref(0);
	const viewportWidth = ref(0);
	const viewportHeight = ref(0);
	const layoutMode = ref<PortalLayoutMode>(readLayoutMode());
	const measuredHeights = ref(new Map<string, number>());
	const observedCards = new Map<string, HTMLElement>();
	const elementKeys = new WeakMap<HTMLElement, string>();
	let resizeObserver: ResizeObserver | null = null;
	let observedCanvas: HTMLElement | null = null;

	const normalizedSlots = computed<AdaptiveSlot[]>(() => {
		if (slots.value.length) return slots.value;
		return [{ flag: 'center', size: '100%' }];
	});

	const orderedWidgets = computed(() => {
		const ordered: AdaptiveWidget[] = [];
		const seen = new Set<string>();
		for (const slot of normalizedSlots.value) {
			for (const widget of widgetsBySlot(slot.flag)) {
				const key = String(widget.id);
				if (seen.has(key)) continue;
				seen.add(key);
				ordered.push(widget);
			}
		}
		for (const widget of widgets.value) {
			const key = String(widget.id);
			if (seen.has(key)) continue;
			seen.add(key);
			ordered.push(widget);
		}
		return ordered;
	});

	function estimateHeight(widget: AdaptiveWidget) {
		const measured = measuredHeights.value.get(String(widget.id));
		if (measured) return measured;
		return estimateWidgetHeight(widget);
	}

	/**
	 * 只用于决定卡片落在哪一列的稳定估算值。
	 *
	 * 不能把 ResizeObserver 测得的真实高度用于重新分栏：卡片换列后宽度
	 * 会变化，宽度变化又会改变高度，进而形成「换列 → 变高 → 再换列」的
	 * 振荡，导致 Vue 反复卸载/挂载 Widget，并触发重复请求。
	 */
	function estimateWidgetHeight(widget: AdaptiveWidget) {
		if (widget.placeholder) return 176;
		const type = String(widget.type || '').toLowerCase();
		if (type.includes('banner') || type.includes('promotion')) return 210;
		if (type.includes('profile') || type.includes('shortcut') || type.includes('app')) return 188;
		return 236;
	}

	const responsiveColumnCount = computed(() => {
		const configuredCount = Math.min(MAX_COLUMN_COUNT, Math.max(1, normalizedSlots.value.length));
		const width = canvasWidth.value || viewportWidth.value;
		if (!width) return configuredCount;
		return Math.min(configuredCount, Math.max(1, Math.floor((width + COLUMN_GAP) / (MIN_COLUMN_WIDTH + COLUMN_GAP))));
	});

	const fixedColumns = computed<AdaptiveColumn[]>(() => normalizedSlots.value.map((slot) => ({
		flag: slot.flag,
		label: slot.flag,
		size: slot.size,
		items: widgetsBySlot(slot.flag),
		estimatedHeight: widgetsBySlot(slot.flag).reduce((total, widget) => total + estimateHeight(widget), 0),
	})));

	const balancedColumns = computed<AdaptiveColumn[]>(() => {
		const columns = Array.from({ length: responsiveColumnCount.value }, (_, index) => ({
			flag: `balanced-${index + 1}`,
			label: `第 ${index + 1} 列`,
			items: [] as AdaptiveWidget[],
			estimatedHeight: 0,
		}));
		// 入口类组件先固定到原栏位，其余内容卡片再按高度从大到小
		// 分配给当前最短列，避免一张大卡片最后落位造成明显高差。
		// 最终在每列内恢复原始顺序，避免内容阅读顺序发生跳变。
		const ordered = orderedWidgets.value.map((widget, index) => ({ widget, index }));
		const columnIndexes = new Map<string, number>();
		const stable = ordered.filter(({ widget }) => STABLE_WIDGET_TYPES.has(String(widget.type || '')));
		const movable = ordered
			.filter(({ widget }) => !STABLE_WIDGET_TYPES.has(String(widget.type || '')))
			.sort((left, right) => estimateHeight(right.widget) - estimateHeight(left.widget) || left.index - right.index);

		// 入口类组件属于用户导航数据，不参与自动换列；在响应式变窄时
		// 只将它映射到最近的可用列，不改变组件内部的 appIds 顺序。
		for (const { widget, index } of stable) {
			const sourceSlotIndex = normalizedSlots.value.findIndex((slot) => slot.flag === widget.layout?.slot);
			const targetIndex = Math.min(
				columns.length - 1,
				Math.max(0, sourceSlotIndex < 0 ? 0 : Math.floor(sourceSlotIndex * columns.length / normalizedSlots.value.length)),
			);
			const target = columns[targetIndex];
			target.items.push(widget);
			target.estimatedHeight += estimateWidgetHeight(widget);
			columnIndexes.set(String(widget.id), index);
		}
		for (const { widget, index } of movable) {
			const targetIndex = columns.reduce((shortestIndex, column, index) => {
				return column.estimatedHeight < columns[shortestIndex].estimatedHeight ? index : shortestIndex;
			}, 0);
			const target = columns[targetIndex];
			target.items.push(widget);
			target.estimatedHeight += estimateWidgetHeight(widget);
			columnIndexes.set(String(widget.id), index);
		}
		for (const column of columns) {
			column.items.sort((left, right) => (columnIndexes.get(String(left.id)) ?? 0) - (columnIndexes.get(String(right.id)) ?? 0));
		}
		return columns;
	});

	const displayColumns = computed(() => layoutMode.value === 'balanced' ? balancedColumns.value : fixedColumns.value);

	/**
	 * 不论是自动均衡还是保留原栏位，浏览态都使用统一的列高。
	 * 目标高度取当前所有列中最高的一列，短列通过卡片的 flex-grow 吸收剩余空间，
	 * 这样新增一个卡片后，其他列不会停留在原来的矮高度。
	 */
	const displayColumnHeight = computed(() => {
		const heights = displayColumns.value.map((column) => {
			const cardsHeight = column.items.reduce((total, widget) => total + estimateHeight(widget), 0);
			const gapsHeight = Math.max(0, column.items.length - 1) * COLUMN_GAP;
			return cardsHeight + gapsHeight;
		});
		return Math.max(0, ...heights);
	});

	function getColumnStyle(column: AdaptiveColumn) {
		const style: Record<string, string> = {
			minHeight: displayColumnHeight.value ? `${displayColumnHeight.value}px` : '0px',
		};
		if (layoutMode.value === 'fixed') {
			style.width = column.size || 'auto';
			style.flex = column.size ? '0 1 auto' : '1 1 0';
		}
		return style;
	}

	const layoutStyle = computed(() => layoutMode.value === 'balanced' ? ({ '--portal-column-count': String(displayColumns.value.length) } as Record<string, string>) : {});
	const layoutClass = computed(() => layoutMode.value === 'balanced' ? 'portal-engine__columns--balanced' : 'portal-engine__columns--fixed');
	const layoutSummary = computed(() => {
		const viewport = viewportWidth.value && viewportHeight.value ? `${viewportWidth.value}×${viewportHeight.value}` : '自适应分辨率';
		const contentWidth = canvasWidth.value ? `内容区 ${Math.round(canvasWidth.value)}px` : '内容区自适应';
		return `${viewport} · ${contentWidth} · ${displayColumns.value.length} 列 · ${widgets.value.length} 个模块`;
});

	function updateViewport() {
		viewportWidth.value = window.innerWidth;
		viewportHeight.value = window.innerHeight;
		if (!displayCanvas.value) canvasWidth.value = Math.max(0, window.innerWidth);
	}

	function observeCanvas() {
		if (observedCanvas === displayCanvas.value) return;
		if (observedCanvas) resizeObserver?.unobserve(observedCanvas);
		observedCanvas = displayCanvas.value;
		if (observedCanvas) {
			resizeObserver?.observe(observedCanvas);
			canvasWidth.value = observedCanvas.getBoundingClientRect().width;
		}
	}

	function updateMeasuredHeight(key: string, height: number) {
		const normalizedHeight = Math.round(height);
		if (!normalizedHeight || measuredHeights.value.get(key) === normalizedHeight) return;
		const next = new Map(measuredHeights.value);
		next.set(key, normalizedHeight);
		measuredHeights.value = next;
	}

	function setCardElement(id: string | number, value: Element | null) {
		const key = String(id);
		const element = value instanceof HTMLElement ? value : null;
		const previous = observedCards.get(key);
		if (previous && previous !== element) {
			resizeObserver?.unobserve(previous);
			elementKeys.delete(previous);
			observedCards.delete(key);
		}
		if (!element) return;
		observedCards.set(key, element);
		elementKeys.set(element, key);
		resizeObserver?.observe(element);
		updateMeasuredHeight(key, element.getBoundingClientRect().height);
	}

	onMounted(() => {
		updateViewport();
		if (typeof ResizeObserver !== 'undefined') {
			resizeObserver = new ResizeObserver((entries) => {
				for (const entry of entries) {
					if (entry.target === observedCanvas) canvasWidth.value = entry.contentRect.width;
					else {
						const key = elementKeys.get(entry.target as HTMLElement);
						if (key) updateMeasuredHeight(key, entry.contentRect.height);
					}
				}
			});
			observeCanvas();
			for (const element of observedCards.values()) resizeObserver.observe(element);
		}
		window.addEventListener('resize', updateViewport, { passive: true });
	});

	watch(displayCanvas, observeCanvas);
	watch(layoutMode, (value) => {
		try {
			window.localStorage.setItem('dms.portal.layout-mode', value);
		} catch {
			// 浏览器禁用本地存储时仍保持当前会话的布局模式。
		}
	});

	onBeforeUnmount(() => {
		resizeObserver?.disconnect();
		resizeObserver = null;
		window.removeEventListener('resize', updateViewport);
	});

	return {
		displayCanvas,
		layoutMode,
		displayColumns,
		getColumnStyle,
		layoutStyle,
		layoutClass,
		layoutSummary,
		setCardElement,
	};
}
