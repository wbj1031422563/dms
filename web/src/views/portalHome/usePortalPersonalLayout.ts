import { computed, ref, watch, type ComputedRef, type Ref } from 'vue';
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router';
import { ElMessage, ElMessageBox } from 'element-plus';
import { request } from '/@/utils/service';

export type EditWidget = { id: number | string; title: string; source: 'template' | 'user'; type?: string; layout?: { slot?: string }; required?: boolean; placeholder?: boolean; newType?: number };
type EditColumn = { flag: string; size?: string; items: EditWidget[] };
type MarketType = { id: number; code: string; name: string; description?: string; default_slot?: string };

type PersonalLayoutSource = {
	slots: ComputedRef<{ flag: string; size?: string }[]>;
	widgets: Ref<EditWidget[]>;
	hiddenWidgets: Ref<EditWidget[]>;
	unavailableWidgets: ComputedRef<{ widgetType: string }[]>;
	page: Ref<{ code?: string; version?: string } | null>;
	widgetsBySlot: (flag: string) => EditWidget[];
	load: (force?: boolean) => Promise<void>;
};

/** Keep the personal layout local until all changes can be committed together. */
export function usePortalPersonalLayout({ slots, widgets, hiddenWidgets, unavailableWidgets, page, widgetsBySlot, load }: PersonalLayoutSource) {
	const saving = ref(false);

	const editMode = ref(false);
	const editCols = ref<EditColumn[]>([]);
	const hiddenEdit = ref<EditWidget[]>([]);
	const initialLayout = ref('');
	const versionConflict = ref(false);
	const editSignature = computed(() => JSON.stringify([
		editCols.value.map((col) => col.items.map((item) => item.id)),
		hiddenEdit.value.map((item) => item.id).sort(),
	]));
	const dirty = computed(() => editMode.value && editSignature.value !== initialLayout.value);
	const marketVisible = ref(false);
	const marketList = ref<MarketType[]>([]);
	const marketKeyword = ref('');
	const marketLoading = ref(false);
	const marketFailed = ref(false);
	let newCardSequence = 0;

	const columnOptions = computed(() => editCols.value.map((col) => ({ flag: col.flag, label: slotLabel(col.flag) })));
	const filteredMarketList = computed(() => {
		const keyword = String(marketKeyword.value || '').trim().toLowerCase();
		if (!keyword) return marketList.value;
		return marketList.value.filter((item) => `${item.name || ''} ${item.code || ''} ${item.description || ''}`.toLowerCase().includes(keyword));
	});

	function slotLabel(flag: string) {
		const labels: Record<string, string> = { left: '左栏', center: '主栏', right: '右栏' };
		return labels[flag] || flag;
	}

	function enterEdit() {
		editCols.value = slots.value.map((s) => ({ flag: s.flag, size: s.size, items: widgetsBySlot(s.flag) }));
		hiddenEdit.value = [...hiddenWidgets.value];
		versionConflict.value = false;
		editMode.value = true;
		initialLayout.value = editSignature.value;
	}

	async function confirmDiscard() {
		if (saving.value) return false;
		if (!dirty.value) return true;
		try {
			await ElMessageBox.confirm('离开后，本次添加、移除、隐藏和位置调整都会丢弃。', '放弃未保存的改动？', {
				type: 'warning', confirmButtonText: '放弃改动', cancelButtonText: '继续编辑',
			});
			return true;
		} catch {
			return false;
		}
	}

	async function onCancel() {
		if (await confirmDiscard()) editMode.value = false;
	}

	async function reloadAfterConflict() {
		if (!(await confirmDiscard())) return;
		editMode.value = false;
		await load(true);
		if (page.value) enterEdit();
	}

	function shiftCard(col: EditColumn, index: number, direction: number) {
		const target = index + direction;
		if (target < 0 || target >= col.items.length) return;
		const [card] = col.items.splice(index, 1);
		col.items.splice(target, 0, card);
	}

	function moveCard(col: EditColumn, index: number, flag: string) {
		const target = editCols.value.find((item) => item.flag === flag);
		if (!target || target === col) return;
		const [card] = col.items.splice(index, 1);
		target.items.push(card);
	}

	function hideCard(col: EditColumn, index: number) {
		const card = col.items[index];
		if (card.required) return;
		col.items.splice(index, 1);
		if (card.source === 'template') hiddenEdit.value.push({ ...card, layout: { ...card.layout, slot: col.flag } });
	}

	function restoreCard(card: EditWidget) {
		const col = editCols.value.find((item) => item.flag === card.layout?.slot) || editCols.value[0];
		if (!col) return;
		col.items.push(card);
		hiddenEdit.value = hiddenEdit.value.filter((item) => item.id !== card.id);
	}

	async function onSave() {
		saving.value = true;
		try {
			const overrides: { instance: number; slot?: string; sort?: number; hidden: boolean }[] = [];
			const user_widgets: { id: number; slot: string; sort: number }[] = [];
			const add_widgets: { widget_type: number; title: string; slot: string; sort: number }[] = [];
			const remaining = new Set(editCols.value.flatMap((col) => col.items.map((item) => item.id)));
			const remove_widgets = widgets.value
				.filter((item) => item.source === 'user' && !remaining.has(item.id))
				.map((item) => Number(String(item.id).slice(1)));
			const alreadyHidden = new Set(hiddenWidgets.value.map((item) => item.id));
			for (const card of hiddenEdit.value) {
				if (!alreadyHidden.has(card.id)) overrides.push({ instance: Number(card.id), hidden: true, slot: card.layout?.slot });
			}
			for (const col of editCols.value) {
				const before = widgetsBySlot(col.flag);
				if (before.length === col.items.length && col.items.every((item, index) => item.id === before[index].id)) continue;
				col.items.forEach((card, idx) => {
					const position = { slot: col.flag, sort: idx + 1 };
					if (card.newType) add_widgets.push({ ...position, widget_type: card.newType, title: card.title });
					else if (card.source === 'user') user_widgets.push({ ...position, id: Number(String(card.id).slice(1)) });
					else overrides.push({ ...position, instance: Number(card.id), hidden: false });
				});
			}
			await request({
				url: '/api/portal/user-layout/',
				method: 'post',
				notifyError: false,
				data: { overrides, user_widgets, add_widgets, remove_widgets, page_code: page.value?.code || 'home', page_version: page.value?.version || '' },
			});
			ElMessage.success('布局已保存');
			editMode.value = false;
			await load(true);
		} catch (error: any) {
			if (error?.code === 409 || error?.response?.status === 409) versionConflict.value = true;
			else ElMessage.error(error?.msg || error?.response?.data?.msg || '保存失败，请重试');
		} finally {
			saving.value = false;
		}
	}

	async function onReset() {
		try {
			await ElMessageBox.confirm('将移除你添加的组件并清空个人调整，恢复管理员发布的首页。', '恢复默认布局？', {
				type: 'warning', confirmButtonText: '恢复默认', cancelButtonText: '取消',
			});
		} catch {
			return;
		}
		saving.value = true;
		try {
			await request({ url: '/api/portal/user-layout/', method: 'post', data: { reset: true }, notifyError: false });
			ElMessage.success('已恢复默认布局');
			editMode.value = false;
			await load(true);
		} catch (error: any) {
			ElMessage.error(error?.msg || error?.response?.data?.msg || '恢复失败，请重试');
		} finally {
			saving.value = false;
		}
	}

	function openMarket() {
		marketVisible.value = true;
		marketKeyword.value = '';
		void loadMarket();
	}

	async function loadMarket() {
		if (marketLoading.value) return;
		marketLoading.value = true;
		marketFailed.value = false;
		try {
			const response = await request({ url: '/api/portal/widget-types/market/', method: 'get', notifyError: false });
			marketList.value = response?.data || [];
		} catch {
			marketFailed.value = true;
			marketList.value = [];
		} finally {
			marketLoading.value = false;
		}
	}

	function marketCount(type: MarketType) {
		return editCols.value.flatMap((col) => col.items).filter((item) => item.source === 'user' && item.type === type.code).length
			+ unavailableWidgets.value.filter((item) => item.widgetType === type.code).length;
	}

	function addFromMarket(type: MarketType) {
		const col = editCols.value.find((item) => item.flag === type.default_slot) || editCols.value[0];
		if (!col || marketCount(type) >= 3) return;
		col.items.push({ id: 'new-' + ++newCardSequence, source: 'user', title: type.name, type: type.code, newType: type.id });
		marketVisible.value = false;
		ElMessage.success('已加入编辑区，保存后生效');
	}

	onBeforeRouteLeave(confirmDiscard);
	onBeforeRouteUpdate((to, from) => to.path === from.path && to.query.preview === from.query.preview ? true : confirmDiscard());
	watch(dirty, (value, _, cleanup) => {
		if (!value) return;
		const beforeUnload = (event: BeforeUnloadEvent) => {
			event.preventDefault();
			event.returnValue = '';
		};
		window.addEventListener('beforeunload', beforeUnload);
		cleanup(() => window.removeEventListener('beforeunload', beforeUnload));
	});

	return {
		saving, editMode, editCols, hiddenEdit, versionConflict, dirty, marketVisible, marketKeyword, marketLoading, marketFailed,
			columnOptions, filteredMarketList, slotLabel, enterEdit, onCancel, reloadAfterConflict, shiftCard, moveCard, hideCard,
			restoreCard, onSave, onReset, openMarket, loadMarket, marketCount, addFromMarket
	};
}
