<template>
	<div class="nav-h-wrap">
		<!-- 左箭头 -->
		<button
			v-show="showArrows"
			type="button"
			class="nav-h-arrow nav-h-arrow--left"
			:class="{ 'nav-h-arrow--disabled': !canScrollLeft }"
			:disabled="!canScrollLeft"
			@mousedown.prevent="startPressScroll(-1)"
			@mouseup="stopPressScroll"
			@mouseleave="stopPressScroll"
			@touchstart.prevent="startPressScroll(-1)"
			@touchend="stopPressScroll"
			@click="scrollMenu(-1)"
		>
			<el-icon><ArrowLeft /></el-icon>
		</button>

		<!-- 滚动区域 -->
		<div ref="scrollRef" class="nav-h-scroll" @scroll.passive="syncState" @wheel.prevent="onWheel">
			<!--
				关键：inline style 优先级最高，可覆盖 element.scss 中
				.el-menu.el-menu--horizontal { width: 100% !important }
				从而让菜单以 max-content 展开，使滚动容器可以检测到溢出
			-->
			<el-menu
				:default-active="defaultActive"
				:ellipsis="false"
				:style="{ width: 'max-content', minWidth: '100%' }"
				router
				background-color="transparent"
				mode="horizontal"
			>
				<template v-for="(val, index) in menuLists" :key="val.path">
					<el-sub-menu
						v-if="val.children && val.children.length > 0"
						:index="val.path"
					>
						<template #title>
							<SvgIcon :name="val.meta.icon" />
							<span>{{ $t(val.meta.title) }}</span>
						</template>
						<SubItem :chil="val.children" />
					</el-sub-menu>
					<el-menu-item
						v-else
						:index="val.path"
						style="--el-menu-active-color: #fff"
						@click="onToRouteClick(val, index)"
					>
						<template #title v-if="!val.meta.isLink || (val.meta.isLink && val.meta.isIframe)">
							<SvgIcon :name="val.meta.icon" />
							{{ $t(val.meta.title) }}
						</template>
						<template #title v-else>
							<a class="w100" @click.prevent="onALinkClick(val)">
								<SvgIcon :name="val.meta.icon" />
								{{ $t(val.meta.title) }}
							</a>
						</template>
					</el-menu-item>
				</template>
			</el-menu>
		</div>

		<!-- 右箭头 -->
		<button
			v-show="showArrows"
			type="button"
			class="nav-h-arrow nav-h-arrow--right"
			:class="{ 'nav-h-arrow--disabled': !canScrollRight }"
			:disabled="!canScrollRight"
			@mousedown.prevent="startPressScroll(1)"
			@mouseup="stopPressScroll"
			@mouseleave="stopPressScroll"
			@touchstart.prevent="startPressScroll(1)"
			@touchend="stopPressScroll"
			@click="scrollMenu(1)"
		>
			<el-icon><ArrowRight /></el-icon>
		</button>
	</div>
</template>

<script setup lang="ts" name="navMenuHorizontal">
import {
	defineAsyncComponent,
	reactive,
	computed,
	onMounted,
	onBeforeMount,
	onBeforeUnmount,
	nextTick,
	ref,
	watch,
} from 'vue';
import { useRoute, RouteRecordRaw, useRouter } from 'vue-router';
import { storeToRefs } from 'pinia';
import { ArrowLeft, ArrowRight } from '@element-plus/icons-vue';
import { useRoutesList } from '/@/stores/routesList';
import { useThemeConfig } from '/@/stores/themeConfig';
import other from '/@/utils/other';
import mittBus from '/@/utils/mitt';

const router = useRouter();
const SubItem = defineAsyncComponent(() => import('/@/layout/navMenu/subItem.vue'));

// ─── props ────────────────────────────────────────────────────────────────────
const props = defineProps({
	menuList: {
		type: Array<RouteRecordRaw>,
		default: () => [],
	},
});

// ─── store / route ────────────────────────────────────────────────────────────
const stores = useRoutesList();
const storesThemeConfig = useThemeConfig();
const { routesList } = storeToRefs(stores);
const { themeConfig } = storeToRefs(storesThemeConfig);
const route = useRoute();

// ─── 菜单高亮 ─────────────────────────────────────────────────────────────────
const defaultActive = ref('');

const menuLists = computed(() => {
	return <RouteItems>props.menuList;
});

// ─── 滚动状态 ─────────────────────────────────────────────────────────────────
const scrollRef = ref<HTMLElement | null>(null);
const showArrows = ref(false);
const canScrollLeft = ref(false);
const canScrollRight = ref(false);

/** 检测溢出并更新箭头状态 */
const syncState = () => {
	const el = scrollRef.value;
	if (!el) return;
	// 菜单总宽 vs 可视宽，差值 > 2px 才认为真正溢出（避免亚像素误差）
	const overflows = el.scrollWidth > el.clientWidth + 2;
	showArrows.value = overflows;
	canScrollLeft.value = el.scrollLeft > 2;
	canScrollRight.value = el.scrollLeft + el.clientWidth < el.scrollWidth - 2;
};

/** 点击箭头滚动（每次滚动约 50% 可视宽度） */
const scrollMenu = (dir: -1 | 1) => {
	const el = scrollRef.value;
	if (!el) return;
	const step = Math.max(120, Math.floor(el.clientWidth * 0.5));
	el.scrollBy({ left: dir * step, behavior: 'smooth' });
	// smooth 动画约 300ms，动画结束后再同步状态
	setTimeout(syncState, 350);
};

/** 鼠标滚轮映射为横向滚动 */
const onWheel = (e: WheelEvent) => {
	const el = scrollRef.value;
	if (!el || !showArrows.value) return;
	const delta = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY;
	el.scrollLeft += delta;
	syncState();
};

let pressTimer: number | null = null;

/** 按住箭头时持续滚动 */
const startPressScroll = (dir: -1 | 1) => {
	const el = scrollRef.value;
	if (!el) return;
	stopPressScroll();
	pressTimer = window.setInterval(() => {
		el.scrollBy({ left: dir * 24 });
		syncState();
	}, 16);
};

const stopPressScroll = () => {
	if (pressTimer !== null) {
		window.clearInterval(pressTimer);
		pressTimer = null;
	}
};

// ─── ResizeObserver ───────────────────────────────────────────────────────────
let ro: ResizeObserver | null = null;

const bindObserver = () => {
	nextTick(() => {
		const el = scrollRef.value;
		if (!el) return;
		ro?.disconnect();
		ro = new ResizeObserver(syncState);
		ro.observe(el);
		// 同时观察菜单内层（菜单项增减时宽度变化）
		const inner = el.querySelector('.el-menu--horizontal') as HTMLElement | null;
		if (inner) ro.observe(inner);
		syncState();
	});
};

// ─── 路由高亮 + 滚动定位 ──────────────────────────────────────────────────────
const findFirstLevelIndex = (data: RouteItem[], path: string): number | null => {
	for (let i = 0; i < data.length; i++) {
		const item = data[i];
		if (item.children && item.children.length > 0) {
			const found = item.children.findIndex((c) => c.path === path);
			if (found !== -1) return i;
			const deep = findFirstLevelIndex(item.children, path);
			if (deep !== null) return i;
		}
	}
	return null;
};

const filterRoutesFun = <T extends RouteItem>(arr: T[]): T[] => {
	return arr
		.filter((item: T) => !item.meta?.isHide)
		.map((item: T) => {
			item = Object.assign({}, item);
			if (item.children) item.children = filterRoutesFun(item.children);
			return item;
		});
};

const setSendClassicChildren = (path: string) => {
	const currentPathSplit = path.split('/');
	let currentData: MittMenu = { children: [] };
	filterRoutesFun(routesList.value).map((v, k) => {
		if (v.path === `/${currentPathSplit[1]}`) {
			v['k'] = k;
			currentData['item'] = { ...v };
			currentData['children'] = [{ ...v }];
			if (v.children) currentData['children'] = v.children;
		}
	});
	return currentData;
};

const setCurrentRouterHighlight = (currentRoute: RouteToFrom) => {
	const { path, meta } = currentRoute;
	if (themeConfig.value.layout === 'classic') {
		const idx = findFirstLevelIndex(routesList.value, path as string);
		if (idx !== null && menuLists.value[idx]) {
			defaultActive.value = menuLists.value[idx].path;
		}
	} else {
		const pathSplit = meta?.isDynamic ? meta.isDynamicPath!.split('/') : (path as string).split('/');
		if (pathSplit.length >= 4 && meta?.isHide) {
			defaultActive.value = pathSplit.slice(0, 3).join('/');
		} else {
			defaultActive.value = path as string;
		}
	}
};

/** 将当前高亮菜单项滚动到可视区域 */
const scrollActiveIntoView = () => {
	nextTick(() => {
		const wrap = scrollRef.value;
		if (!wrap) return;
		const activeItem =
			(wrap.querySelector('.el-menu--horizontal > .el-menu-item.is-active') as HTMLElement | null) ||
			(wrap.querySelector('.el-menu--horizontal > .el-sub-menu.is-active') as HTMLElement | null);
		if (!activeItem) return;
		const left = activeItem.offsetLeft;
		const right = left + activeItem.offsetWidth;
		if (left < wrap.scrollLeft) {
			wrap.scrollTo({ left: Math.max(0, left - 16), behavior: 'smooth' });
		} else if (right > wrap.scrollLeft + wrap.clientWidth) {
			wrap.scrollTo({ left: right - wrap.clientWidth + 16, behavior: 'smooth' });
		}
		setTimeout(syncState, 350);
	});
};

// ─── 跳转 ─────────────────────────────────────────────────────────────────────
const onALinkClick = (val: RouteItem) => {
	other.handleOpenLink(val);
};

const onToRouteClick = (val: RouteItem, index: number) => {
	let children = val.children;
	if (children === undefined) {
		defaultActive.value = val.path;
		children = setSendClassicChildren(val.path).children;
	}
	if (children && children.length >= 1) {
		if (children[0].is_catalog) {
			onToRouteClick(children[0] as RouteItem, index);
			return;
		}
		router.push(children[0].path);
		const { layout, isClassicSplitMenu } = themeConfig.value;
		if (layout === 'classic' && isClassicSplitMenu) {
			mittBus.emit('setSendClassicChildren', children[0]);
		}
	} else {
		router.push('/home');
	}
};

// ─── 生命周期 ─────────────────────────────────────────────────────────────────
onBeforeMount(() => {
	setCurrentRouterHighlight(route);
});

onMounted(() => {
	bindObserver();
	window.addEventListener('resize', syncState);
});

onBeforeUnmount(() => {
	window.removeEventListener('resize', syncState);
	stopPressScroll();
	ro?.disconnect();
	ro = null;
});

// 菜单数据变化（权限刷新）后重新测量
watch(
	() => props.menuList,
	() => bindObserver(),
	{ deep: true }
);

// 路由变化：更新高亮 + 滚动定位
watch(
	() => route.fullPath,
	() => {
		setCurrentRouterHighlight(route);
		nextTick(scrollActiveIntoView);
	}
);
</script>

<style scoped lang="scss">
/* 外层容器：flex 布局，两端放箭头，中间放滚动区 */
.nav-h-wrap {
	flex: 1;
	min-width: 0;
	display: flex;
	align-items: stretch;
	overflow: hidden;
	margin-right: 30px;
}

/* 滚动容器：隐藏滚动条，保留滚动能力 */
.nav-h-scroll {
	flex: 1;
	min-width: 0;
	overflow-x: auto;
	overflow-y: hidden;
	scrollbar-width: none;
	-ms-overflow-style: none;

	&::-webkit-scrollbar {
		display: none;
	}

	:deep(a) {
		width: 100%;
	}

	/* 关闭 Element Plus 省略号后，菜单按内容展开，由外层容器横向滚动 */
	:deep(.el-menu.el-menu--horizontal) {
		width: max-content !important;
		min-width: 100%;
		flex-wrap: nowrap;
		border-bottom: none;

		> .el-menu-item,
		> .el-sub-menu {
			flex-shrink: 0;
		}
	}
}

/* 箭头按钮 */
.nav-h-arrow {
	flex-shrink: 0;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	width: 26px;
	min-width: 26px;
	height: 50px;
	padding: 0;
	border: none;
	outline: none;
	background: transparent;
	color: var(--next-bg-topBarColor);
	cursor: pointer;
	transition: background-color 0.2s, opacity 0.2s;

	&:hover:not(:disabled):not(.nav-h-arrow--disabled) {
		background: rgba(0, 0, 0, 0.12);
	}

	&--disabled,
	&:disabled {
		opacity: 0.3;
		cursor: not-allowed;
	}

	.el-icon {
		font-size: 14px;
	}
}
</style>
