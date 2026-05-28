<template>
	<fs-page>
		<el-text type="info">请从「后台管理」列表进入编辑；正在跳转…</el-text>
	</fs-page>
</template>

<script lang="ts" setup name="dailyTipsManageDetail">
import { onMounted } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { DAILY_TIPS_MANAGE_PATH } from '/@/views/daily_tips/routes';

const route = useRoute();
const router = useRouter();

onMounted(() => {
	router.replace({
		path: DAILY_TIPS_MANAGE_PATH,
		query: { edit: route.params.tipId as string },
	});
});
</script>
