import { nextTick, onBeforeUnmount } from 'vue';

interface LayoutScrollbar {
	update: () => void;
	wrapRef?: HTMLElement;
}

/** 异步布局就绪后复位滚动，布局替换或卸载时取消旧任务。 */
export function useLayoutScrollbars(getScrollbars: () => Array<LayoutScrollbar | null | undefined>) {
	let timer: ReturnType<typeof setTimeout> | undefined;
	let generation = 0;
	let disposed = false;
	const updateScrollbar = () => {
		if (disposed) return;
		getScrollbars().forEach((scrollbar) => scrollbar?.update());
	};
	const initScrollBarHeight = () => {
		const current = ++generation;
		clearTimeout(timer);
		nextTick(() => {
			if (disposed || current !== generation) return;
			timer = setTimeout(() => {
				if (disposed || current !== generation) return;
				updateScrollbar();
				getScrollbars().forEach((scrollbar) => {
					if (scrollbar?.wrapRef) scrollbar.wrapRef.scrollTop = 0;
				});
			}, 500);
		});
	};
	onBeforeUnmount(() => {
		disposed = true;
		generation++;
		clearTimeout(timer);
	});
	return { updateScrollbar, initScrollBarHeight };
}
