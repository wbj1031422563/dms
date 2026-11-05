<template>
	<div class="profile-card">
		<el-avatar :size="56" :src="avatar" class="profile-card__avatar">
			{{ name.slice(0, 1) }}
		</el-avatar>
		<div class="profile-card__name">{{ name }}</div>
		<div class="profile-card__dept">{{ dept }}</div>
	</div>
</template>

<script setup lang="ts">
/**
 * profile-card：个人信息卡（当前登录用户 store，无额外接口）。
 * /portal-home 是 frameOut 独立路由，不经过 layout 初始化链，store 可能为空——
 * 挂载时自助拉取（setUserInfos 内部先读 Session 缓存，没有再走接口）。
 */
import { computed, onMounted } from 'vue';
import { storeToRefs } from 'pinia';
import { useUserInfo } from '/@/stores/userInfo';
import type { PortalWidgetProps } from '/@/types/portalWidget';

defineProps<PortalWidgetProps>();

const userStore = useUserInfo();
const { userInfos } = storeToRefs(userStore);

onMounted(() => {
	if (!userInfos.value?.id) userStore.setUserInfos();
});

const name = computed(() => userInfos.value?.name || userInfos.value?.username || '未登录');
const avatar = computed(() => userInfos.value?.avatar || '');
const dept = computed(() => userInfos.value?.dept_info?.dept_name || '');
</script>

<style scoped>
.profile-card {
	display: flex;
	flex-direction: column;
	align-items: center;
	gap: var(--dms-space-2);
	padding: var(--dms-space-4) 0;
}
.profile-card__name {
	font-size: var(--dms-font-lg);
	font-weight: 600;
	color: var(--dms-text-primary);
}
.profile-card__dept {
	font-size: var(--dms-font-sm);
	color: var(--dms-text-secondary);
}
</style>
