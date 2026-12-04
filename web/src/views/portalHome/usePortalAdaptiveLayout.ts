import { computed, type ComputedRef, type Ref } from 'vue';

export type AdaptiveWidget = {
	id: string | number;
	title?: string;
	placeholder?: boolean;
	layout?: { slot?: string; sort?: number };
	[key: string]: any;
};
export type AdaptiveSlot = { flag: string; size?: string };
export type AdaptiveColumn = { flag: string; label: string; size?: string; items: AdaptiveWidget[] };

type AdaptiveLayoutSource = {
	slots: ComputedRef<AdaptiveSlot[]>;
	widgets: Ref<AdaptiveWidget[]>;
	widgetsBySlot: (flag: string) => AdaptiveWidget[];
};

/**
 * 门户浏览态布局：
 * - 管理员/用户保存的 slot + sort 是唯一的排版来源；
 * - 浏览器只负责按栏位宽度响应式缩放和窄屏换行，不自动重新分配卡片；
 * - 不读取或写入旧版 fixed/balanced 本地标记，避免旧缓存导致布局来回切换；
 * - 卡片内部高度变化不会触发整页重排，也不会触发组件重复卸载/挂载。
 *
 * 这里保留 widgets 参数，确保布局源接口与个人布局编辑器保持一致；实际的
 * 卡片筛选和排序由页面层 widgetsBySlot 统一完成。
 */
export function usePortalAdaptiveLayout({ slots, widgets, widgetsBySlot }: AdaptiveLayoutSource) {
	void widgets;

	const normalizedSlots = computed<AdaptiveSlot[]>(() => {
		if (slots.value.length) return slots.value;
		return [{ flag: 'center', size: '100%' }];
	});

	const displayColumns = computed<AdaptiveColumn[]>(() => normalizedSlots.value.map((slot) => {
		const items = widgetsBySlot(slot.flag);
		return {
			flag: slot.flag,
			label: slot.flag,
			size: slot.size,
			items,
		};
	}));

	function getColumnStyle(column: AdaptiveColumn) {
		return {
			width: column.size || 'auto',
			flex: column.size ? '0 1 auto' : '1 1 0',
		};
	}

	const layoutStyle = computed<Record<string, string>>(() => ({}));
	const layoutClass = computed(() => 'portal-engine__columns--fixed');

	return {
		displayColumns,
		getColumnStyle,
		layoutStyle,
		layoutClass,
	};
}
