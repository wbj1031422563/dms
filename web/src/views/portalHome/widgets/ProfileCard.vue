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
/** profile-card：个人信息卡（当前登录用户 store，无额外接口）。 */
import { computed } from 'vue';
import { storeToRefs } from 'pinia';
import { useUserInfo } from '/@/stores/userInfo';

const { userInfos } = storeToRefs(useUserInfo());

const name = computed(() => userInfos.value?.name || userInfos.value?.username || '未登录');
const avatar = computed(() => userInfos.value?.avatar || '');
const dept = computed(() => userInfos.value?.dept?.dept_name || userInfos.value?.dept_name || '');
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
