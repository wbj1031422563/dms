<template>
	<div v-if="shownGroups.length" class="portal-nav" :aria-label="placement === 'menu' ? '门户菜单' : '门户快捷区'">
		<el-menu
			v-if="placement === 'menu'"
			class="portal-nav__menu"
			:mode="menuMode"
			:ellipsis="false"
			:unique-opened="true"
			:aria-label="menuMode === 'horizontal' ? '横向门户菜单' : '纵向门户菜单'"
			@select="openByKey"
		>
			<el-sub-menu v-for="group in shownGroups" :key="group.name" :index="`group:${group.name}`">
				<template #title>{{ displayGroupName(group.name) }}</template>
				<el-menu-item v-for="item in group.items" :key="itemKey(group, item)" :index="itemKey(group, item)">{{ item.name }}</el-menu-item>
			</el-sub-menu>
		</el-menu>
		<template v-else>
			<div v-for="group in shownGroups" :key="group.name" class="portal-nav__shortcuts">
				<span class="portal-nav__label">{{ displayGroupName(group.name) }}</span>
				<el-button v-for="item in group.items" :key="`${item.kind}:${item.id}`" size="small" @click="open(item)">{{ item.name }}</el-button>
			</div>
		</template>
	</div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import type { NavigationEntry, NavigationGroup } from '/@/api/portal';
import { launchPortalApp } from './widgets/appLaunch';

const props = defineProps<{ groups: NavigationGroup<NavigationEntry>[]; placement: NavigationGroup['placement']; currentTopic?: string; mode?: 'horizontal' | 'vertical' }>();
const router = useRouter();
const responsiveMode = ref<'horizontal' | 'vertical'>('horizontal');
const menuMode = computed(() => props.mode || responsiveMode.value);
const shownGroups = computed(() =>
	props.groups
		.filter((group) => group.placement === props.placement)
		.map((group) => ({ ...group, items: group.items.filter((item) => item.kind !== 'topic' || item.code !== props.currentTopic) }))
		.filter((group) => group.items.length)
);

function itemKey(group: NavigationGroup<NavigationEntry>, item: NavigationEntry) {
	return `${group.name}:${item.kind}:${item.id}`;
}

function displayGroupName(name: string) {
	return name === '功能导航' ? '快捷入口' : name;
}

function openByKey(key: string) {
	for (const group of shownGroups.value) {
		const item = group.items.find((entry) => itemKey(group, entry) === key);
		if (item) {
			open(item);
			return;
		}
	}
}

function open(item: NavigationEntry) {
	if (item.kind === 'topic') {
		void router.push({ name: 'portalTopic', params: { code: item.code } });
		return;
	}
	if (item.kind === 'app') {
		if (!launchPortalApp(item.app, router)) ElMessage.warning('应用入口暂不可用');
		return;
	}
	// 独立门户直达时动态路由可能尚未初始化，交由已有路由守卫加载。
	void router.push(item.path);
}

function updateResponsiveMode() {
	responsiveMode.value = window.innerWidth < 860 ? 'vertical' : 'horizontal';
}

onMounted(() => {
	updateResponsiveMode();
	window.addEventListener('resize', updateResponsiveMode);
});
onBeforeUnmount(() => window.removeEventListener('resize', updateResponsiveMode));
</script>

<style scoped lang="scss">
.portal-nav,
.portal-nav__shortcuts {
	display: flex;
	align-items: center;
	flex-wrap: wrap;
	gap: var(--dms-space-2);
	min-width: 0;
}
.portal-nav__menu {
	max-width: 100%;
	border-bottom: 0;
	background: transparent;
}
.portal-nav__menu :deep(.el-menu--horizontal) {
	height: auto;
	border-bottom: 0;
}
.portal-nav__menu :deep(.el-menu-item),
.portal-nav__menu :deep(.el-sub-menu__title) {
	height: 32px;
	line-height: 32px;
	padding: 0 var(--dms-space-3);
	border-radius: var(--dms-radius-sm);
	font-size: var(--dms-font-sm);
}
.portal-nav__menu :deep(.el-sub-menu__title) {
	color: var(--dms-text-primary);
}
.portal-nav__menu :deep(.el-menu-item:hover),
.portal-nav__menu :deep(.el-sub-menu__title:hover) {
	background: var(--dms-page-bg);
	color: var(--dms-color-primary);
}
.portal-nav__menu :deep(.el-menu--vertical) {
	border-right: 0;
}
.portal-nav__menu :deep(.el-menu--vertical .el-sub-menu__title),
.portal-nav__menu :deep(.el-menu--vertical .el-menu-item) {
	padding-left: var(--dms-space-3);
}
.portal-nav__shortcuts {
	padding: var(--dms-space-2);
	background: var(--dms-page-bg);
	border-radius: var(--dms-radius-sm);
}
.portal-nav__label {
	font-size: var(--dms-font-sm);
	color: var(--dms-text-secondary);
	overflow-wrap: anywhere;
}
.portal-nav__shortcuts :deep(.el-button + .el-button) {
	margin-left: 0;
}
.portal-nav :deep(.el-dropdown),
.portal-nav :deep(.el-button) {
	max-inline-size: 100%;
	min-inline-size: 0;
}
.portal-nav :deep(.el-button > span) {
	display: block;
	overflow: hidden;
	text-overflow: ellipsis;
}
</style>
