<template>
	<div class="layout-navbars-breadcrumb-user-news">
		<div class="head-box">
			<div class="head-box-title">{{ $t('message.user.newTitle') }}</div>
			<!-- 全部已读：有未读角标即显示（不再依赖面板有无消息），点击调 mark_all_read 一键清零 -->
			<div class="head-box-btn" v-if="showAllReadBtn" @click="onAllReadClick">{{ $t('message.user.newBtn') }}</div>
		</div>
		<div class="content-box">
			<template v-if="state.newsList.length > 0">
				<div class="content-box-item" v-for="(v, k) in state.newsList" :key="k">
					<div>{{ v.title }}</div>
					<div class="content-box-msg">
						<div v-html="v.content"></div>
					</div>
					<div class="content-box-time">{{ v.create_datetime }}</div>
				</div>
			</template>
			<el-empty :description="$t('message.user.newDesc')" v-else></el-empty>
		</div>
		<div class="foot-box" @click="onGoToGiteeClick" v-if="state.newsList.length > 0">{{ $t('message.user.newGo') }}</div>
	</div>
</template>

<script setup lang="ts" name="layoutBreadcrumbUserNews">
import { reactive, onBeforeMount, ref, onMounted, computed } from 'vue';
import { messageCenterStore } from '/@/stores/messageCenter';
import { MarkAllRead } from '/@/views/system/messageCenter/api';
import { useRouter } from 'vue-router';
import { request } from '/@/utils/service';

// 定义变量内容
const state = reactive({
	newsList: [] as any,
});

const route = useRouter();
const messageCenter = messageCenterStore();

// 有未读角标（store 驱动）或面板有消息时显示「全部已读」
const showAllReadBtn = computed(() => messageCenter.unread > 0 || state.newsList.length > 0);

// 全部已读点击：调后端接口清零本人未读 → 清空面板 → 角标归零
const onAllReadClick = () => {
	MarkAllRead()
		.then(() => {
			messageCenter.setUnread(0);
			state.newsList = [];
		})
		.catch(() => {});
};
// 前往通知中心点击
const onGoToGiteeClick = () => {
	route.push('/messageCenter');
};
//获取最新消息

const getLastMsg = () => {
	request({
		url: '/api/system/message_center/get_newest_msg/',
		method: 'get',
		params: {},
	}).then((res: any) => {
		const { data } = res;
		if (data) state.newsList = [data];
		
	});
};
onMounted(() => {
	getLastMsg();
});
</script>

<style scoped lang="scss">
.layout-navbars-breadcrumb-user-news {
	.head-box {
		display: flex;
		border-bottom: 1px solid var(--el-border-color-lighter);
		box-sizing: border-box;
		color: var(--el-text-color-primary);
		justify-content: space-between;
		height: 35px;
		align-items: center;
		.head-box-btn {
			color: var(--el-color-primary);
			font-size: 13px;
			cursor: pointer;
			opacity: 0.8;
			&:hover {
				opacity: 1;
			}
		}
	}
	.content-box {
		font-size: 13px;
		.content-box-item {
			padding-top: 12px;
			&:last-of-type {
				padding-bottom: 12px;
			}
			.content-box-msg {
				color: var(--el-text-color-secondary);
				margin-top: 5px;
				margin-bottom: 5px;
			}
			.content-box-time {
				color: var(--el-text-color-secondary);
			}
		}
	}
	.foot-box {
		height: 35px;
		color: var(--el-color-primary);
		font-size: 13px;
		cursor: pointer;
		opacity: 0.8;
		display: flex;
		align-items: center;
		justify-content: center;
		border-top: 1px solid var(--el-border-color-lighter);
		&:hover {
			opacity: 1;
		}
	}
	:deep(.el-empty__description p) {
		font-size: 13px;
	}
}
</style>
