<template>
	<el-scrollbar ref="scrollbarRef" class="portal-widget-scroll" :max-height="maxHeight" :always="hasOverflow" :aria-label="ariaLabel">
		<slot />
	</el-scrollbar>
</template>

<script setup lang="ts">
/**
 * 门户组件通用滚动容器。
 *
 * 卡片内容不应该因为列表数据增长而撑高整页；列表类组件统一封顶高度，
 * 超出后交给 Element Plus 的原生滚动条处理，窄屏仍保留卡片内部滚动。
 */
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue';

withDefaults(
	defineProps<{
		maxHeight?: string | number;
		ariaLabel?: string;
	}>(),
	{
		maxHeight: 320,
		ariaLabel: '门户组件内容',
	},
);

const scrollbarRef = ref<any>();
const hasOverflow = ref(false);
let resizeObserver: ResizeObserver | undefined;
let mutationObserver: MutationObserver | undefined;

function getWrapElement(): HTMLElement | null {
	const instance = scrollbarRef.value;
	const exposedWrap = instance?.wrapRef?.value || instance?.wrapRef;
	if (exposedWrap instanceof HTMLElement) return exposedWrap;
	const root = instance?.$el as HTMLElement | undefined;
	return root?.querySelector<HTMLElement>('.el-scrollbar__wrap') || null;
}

function refreshOverflow() {
	const wrap = getWrapElement();
	if (!wrap) return;
	hasOverflow.value = wrap.scrollHeight > wrap.clientHeight + 1;
}

defineExpose({ scrollToTop: () => { const wrap = getWrapElement(); if (wrap) wrap.scrollTop = 0; } });

onMounted(() => {
	void nextTick(() => {
		refreshOverflow();
		const wrap = getWrapElement();
		const view = wrap?.querySelector<HTMLElement>('.el-scrollbar__view');
		if (!wrap || !view) return;
		if (typeof ResizeObserver !== 'undefined') {
			resizeObserver = new ResizeObserver(refreshOverflow);
			resizeObserver.observe(wrap);
			resizeObserver.observe(view);
		}
		if (typeof MutationObserver !== 'undefined') {
			mutationObserver = new MutationObserver(refreshOverflow);
			mutationObserver.observe(view, { childList: true, subtree: true, characterData: true });
		}
	});
});

onBeforeUnmount(() => {
	resizeObserver?.disconnect();
	mutationObserver?.disconnect();
});
</script>

<style scoped>
.portal-widget-scroll {
	width: 100%;
	max-width: 100%;
}

.portal-widget-scroll :deep(.el-scrollbar__wrap) {
	overflow-x: hidden;
}

.portal-widget-scroll :deep(.el-scrollbar__view) {
	min-width: 0;
}
</style>
