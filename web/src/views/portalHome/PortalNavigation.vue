<template>
	<div v-if="shownGroups.length" class="portal-nav" :aria-label="placement === 'menu' ? '门户菜单' : '门户快捷区'">
		<template v-for="group in shownGroups" :key="group.name">
			<el-dropdown v-if="placement === 'menu'" trigger="click" @command="open">
				<el-button size="small">{{ group.name }}</el-button>
				<template #dropdown>
					<el-dropdown-menu>
						<el-dropdown-item v-for="item in group.items" :key="`${item.kind}:${item.id}`" :command="item">{{ item.name }}</el-dropdown-item>
					</el-dropdown-menu>
				</template>
			</el-dropdown>
			<div v-else class="portal-nav__shortcuts">
				<span class="portal-nav__label">{{ group.name }}</span>
				<el-button v-for="item in group.items" :key="`${item.kind}:${item.id}`" size="small" @click="open(item)">{{ item.name }}</el-button>
			</div>
		</template>
	</div>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import type { NavigationEntry, NavigationGroup } from '/@/api/portal';
import { launchPortalApp } from './widgets/appLaunch';

const props = defineProps<{ groups: NavigationGroup<NavigationEntry>[]; placement: NavigationGroup['placement']; currentTopic?: string }>();
const router = useRouter();
const shownGroups = computed(() =>
	props.groups
		.filter((group) => group.placement === props.placement)
		.map((group) => ({ ...group, items: group.items.filter((item) => item.kind !== 'topic' || item.code !== props.currentTopic) }))
		.filter((group) => group.items.length)
);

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
