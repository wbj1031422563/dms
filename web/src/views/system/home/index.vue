<template>
	<div class="home-container">
		<div class="home-columns-grid">
    
			<!-- 1 单点登录 -->
			<el-card class="column-card" shadow="hover">
				<template #header>
					<div class="card-header">
						<span class="card-title">
							<el-icon class="title-icon"><Key /></el-icon>
							单点登录
						</span>
					</div>
				</template>
				<el-scrollbar class="column-scroll">
					<div class="card-body-flex">
						<el-text type="info" size="small" class="sso-desc"> 通过统一身份认证（IAM）与院内系统安全对接，一次登录即可访问授权应用。 </el-text>
						<div class="sso-tags">
							<el-tag v-if="iamConfig.enableIAM" type="success" size="small" effect="light">IAM 已启用</el-tag>
							<el-tag v-else type="info" size="small" effect="plain">IAM 未配置</el-tag>
						</div>
						<div class="sso-actions">
							<el-button type="primary" size="small" :disabled="!iamConfig.iamHost" @click="openIamPortal">打开认证门户</el-button>
							<el-button v-if="iamConfig.iamHost" text type="primary" size="small" @click="copyIamHost">复制地址</el-button>
						</div>
					</div>
				</el-scrollbar>
			</el-card>

			<!-- 2 通知公告 -->
			<el-card class="column-card notice-column-card" shadow="hover">
				<template #header>
					<div class="card-header card-header--split">
						<span class="card-title">
							<el-icon class="title-icon"><Bell /></el-icon>
							通知公告
						</span>
						<div class="header-actions">
							<el-button text type="primary" size="small" @click="goPath(noticeInboxPath)">更多</el-button>
						</div>
					</div>
				</template>
				<div class="notice-card-body" v-loading="inboxLoading">
					<el-tabs v-model="noticeInboxTab" class="notice-home-tabs">
						<el-tab-pane name="urgent">
							<template #label>
								<span class="notice-tab-label">
									紧急未读
									<!-- <sup v-if="inboxUrgentRows.length" class="notice-tab-count">{{ inboxUrgentRows.length }}</sup> -->
								</span>
							</template>
							<div class="notice-tab-pane-body">
								<el-scrollbar class="notice-tab-scroll">
									<ul v-if="inboxUrgentRows.length" class="notice-list">
										<li
											v-for="(row, idx) in inboxUrgentRows"
											:key="'u-' + (row.id ?? idx)"
											class="notice-item"
											@click="openInboxDetail(row)"
										>
											<el-tag type="danger" size="small" effect="plain" class="notice-type-tag">紧急</el-tag>
											<div class="notice-item-main">
												<span class="notice-title" :title="row.notice_title">{{ row.notice_title }}</span>
												<span class="notice-time">{{ row.publish_at }}</span>
											</div>
										</li>
									</ul>
									<div v-else class="notice-tab-empty">
										<el-empty description="暂无紧急未读" :image-size="48" />
									</div>
								</el-scrollbar>
							</div>
						</el-tab-pane>
						<el-tab-pane name="normal_unread">
							<template #label>
								<span class="notice-tab-label">
									普通未读
									<!-- <sup v-if="inboxNormalUnreadRows.length" class="notice-tab-count">{{ inboxNormalUnreadRows.length }}</sup> -->
								</span>
							</template>
							<div class="notice-tab-pane-body">
								<el-scrollbar class="notice-tab-scroll">
									<ul v-if="inboxNormalUnreadRows.length" class="notice-list">
										<li
											v-for="(row, idx) in inboxNormalUnreadRows"
											:key="'n-' + (row.id ?? idx)"
											class="notice-item"
											@click="openInboxDetail(row)"
										>
											<el-tag type="info" size="small" effect="plain" class="notice-type-tag">普通</el-tag>
											<div class="notice-item-main">
												<span class="notice-title" :title="row.notice_title">{{ row.notice_title }}</span>
												<span class="notice-time">{{ row.publish_at }}</span>
											</div>
										</li>
									</ul>
									<div v-else class="notice-tab-empty">
										<el-empty description="暂无普通未读" :image-size="48" />
									</div>
								</el-scrollbar>
							</div>
						</el-tab-pane>
						<el-tab-pane name="read">
							<template #label>
								<span class="notice-tab-label">
									已读
									<!-- <sup v-if="inboxReadRows.length" class="notice-tab-count">{{ inboxReadRows.length }}</sup> -->
								</span>
							</template>
							<div class="notice-tab-pane-body">
								<el-scrollbar class="notice-tab-scroll">
									<ul v-if="inboxReadRows.length" class="notice-list">
										<li
											v-for="(row, idx) in inboxReadRows"
											:key="'r-' + (row.id ?? idx)"
											class="notice-item notice-item--read"
											@click="openInboxDetail(row)"
										>
											<el-tag type="success" size="small" effect="plain" class="notice-type-tag">已读</el-tag>
											<div class="notice-item-main">
												<span class="notice-title" :title="row.notice_title">{{ row.notice_title }}</span>
												<span class="notice-time">{{ row.publish_at }}</span>
											</div>
										</li>
									</ul>
									<div v-else class="notice-tab-empty">
										<el-empty description="暂无已读记录" :image-size="48" />
									</div>
								</el-scrollbar>
							</div>
						</el-tab-pane>
					</el-tabs>
				</div>
			</el-card>

			<!-- 3 快捷导航 -->
			<el-card class="column-card" shadow="hover">
				<template #header>
					<div class="card-header">
						<span class="card-title">
							<el-icon class="title-icon"><Grid /></el-icon>
							{{ $t('message.home.quickNavigationTool') }}
						</span>
					</div>
				</template>
				<el-scrollbar class="column-scroll">
					<div class="quick-nav quick-nav--stack">
						<div v-for="(v, k) in homeThree" :key="k" class="quick-nav-item" @click="onNavClick(v.url)">
							<div class="quick-nav-icon-wrap" :style="{ color: v.iconColor }">
								<i :class="['quick-nav-icon', v.icon]"></i>
							</div>
							<span class="quick-nav-label">{{ $t(v.label) }}</span>
						</div>
					</div>
				</el-scrollbar>
			</el-card>

    			<!-- 4–9 演示分栏（同样式平铺） -->
			<el-card v-for="col in extraColumns" :key="col.id" class="column-card" shadow="hover">
				<template #header>
					<div class="card-header">
						<span class="card-title">
							<el-icon v-if="col.icon" class="title-icon"><component :is="col.icon" /></el-icon>
							{{ col.title }}
						</span>
					</div>
				</template>
				<el-scrollbar class="column-scroll">
					<div class="placeholder-body">
						<el-text type="info" size="small">{{ col.hint }}</el-text>
						<ul v-if="col.lines?.length" class="placeholder-list">
							<li v-for="(line, i) in col.lines" :key="i">{{ line }}</li>
						</ul>
					</div>
				</el-scrollbar>
			</el-card>



		</div>
	</div>
</template>

<script lang="ts">
import type { Component } from 'vue';
import { toRefs, reactive, defineComponent, onMounted, onActivated } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import { Key, Bell, Grid, Document, Share, Calendar, DataAnalysis, Reading, QuestionFilled } from '@element-plus/icons-vue';
import * as loginApi from '/@/views/system/login/api';
import * as noticeApi from '/@/views/inform_notic/api';
import { NOTICE_INBOX_PATH, NOTICE_INBOX_DETAIL_NAME } from '/@/views/inform_notic/routes';

/** 首页通知栏每类固定条数与列表可视行数 */
const NOTICE_HOME_PREVIEW_LIMIT = 8;

interface ExtraColumn {
	id: string;
	title: string;
	hint: string;
	icon?: Component;
	lines?: string[];
}

const EXTRA_COLUMNS: ExtraColumn[] = [
	{
		id: 'c4',
		title: '待办事项',
		icon: Document,
		hint: '演示分栏，可对接待办任务接口。',
		lines: ['审批单 #1024', '用印申请', '请假单（2）'],
	},
	{
		id: 'c5',
		title: '流程中心',
		icon: Share,
		hint: '流程发起、抄送与已办。',
		lines: ['我的发起 3', '抄送我的 1', '办结归档'],
	},
	{
		id: 'c6',
		title: '会议预定',
		icon: Calendar,
		hint: '会议室与日程安排。',
		lines: ['今日 0 场', '本周已订 2'],
	},
	{
		id: 'c7',
		title: '数据看板',
		icon: DataAnalysis,
		hint: '指标与统计入口。',
		lines: ['访问量', '业务量', '待对接图表'],
	},
	{
		id: 'c8',
		title: '知识库',
		icon: Reading,
		hint: '制度、规范与模板。',
		lines: ['行政制度', 'IT 手册', '安全规范'],
	},
	{
		id: 'c9',
		title: '帮助中心',
		icon: QuestionFilled,
		hint: '常见问题与工单指引。',
		lines: ['快速上手', '权限说明', '联系管理员'],
	},
];

export default defineComponent({
	name: 'home',
	components: {
		Key,
		Bell,
		Grid,
		Document,
		Share,
		Calendar,
		DataAnalysis,
		Reading,
		QuestionFilled,
	},
	setup() {
		const router = useRouter();
		const route = useRoute();

		const state = reactive({
			iamConfig: {
				enableIAM: false,
				iamHost: '',
				appId: '',
			} as { enableIAM: boolean; iamHost: string; appId?: string },
			inboxUrgentRows: [] as any[],
			inboxNormalUnreadRows: [] as any[],
			inboxReadRows: [] as any[],
			inboxLoading: false,
			noticeInboxTab: 'urgent' as 'urgent' | 'normal_unread' | 'read',
			noticeInboxPath: NOTICE_INBOX_PATH,
			homeThree: [
				{ icon: 'fa fa-user-o', label: 'message.router.systemRole', iconColor: 'var(--el-color-primary)', url: '/role' },
				{ icon: 'fa fa-sitemap', label: 'message.router.systemDept', iconColor: 'var(--el-color-success)', url: '/dept' },
				{ icon: 'iconfont icon-system', label: 'message.router.configSystem', iconColor: 'var(--el-color-warning)', url: '/config' },
				{ icon: 'iconfont icon-xiaoxizhongxin', label: 'message.router.systemNotice1', iconColor: 'var(--el-color-danger)', url: '/messageCenter' },
				{ icon: 'iconfont icon-dict', label: 'message.router.configDict', iconColor: '#909399', url: '/dictionary' },
				{ icon: 'iconfont icon-Area', label: 'message.router.configArea', iconColor: '#409eff', url: '/areas' },
			],
		});

		const loadIAMConfig = async () => {
			try {
				const res: any = await loginApi.getIAMConfig();
				if (res?.code === 2000 && res.data) {
					state.iamConfig = {
						enableIAM: !!res.data.enableIAM,
						iamHost: String(res.data.iamHost || ''),
						appId: res.data.appId,
					};
				}
			} catch {
				/* 首页不阻断 */
			}
		};

		const byPublishDesc = (a: any, b: any) =>
			String(b?.publish_at ?? '').localeCompare(String(a?.publish_at ?? ''));

		const fetchInboxPreview = async () => {
			state.inboxLoading = true;
			try {
				const lim = NOTICE_HOME_PREVIEW_LIMIT;
				const [urgentRes, normalUnreadRes, readRes] = await Promise.all([
					noticeApi.inboxGetList({
						page: 1,
						limit: lim,
						notice_type: 'urgent',
						read_status: 'unread',
					} as Record<string, unknown>),
					noticeApi.inboxGetList({ page: 1, limit: lim, read_status: 'unread', notice_type: 'normal' } as Record<string, unknown>),
					noticeApi.inboxGetList({ page: 1, limit: lim, read_status: 'read' } as Record<string, unknown>),
				]);
				state.inboxUrgentRows = Array.isArray(urgentRes?.data) ? urgentRes.data : [];
				state.inboxNormalUnreadRows = Array.isArray(normalUnreadRes?.data) ? normalUnreadRes.data : [];
				const readArr = Array.isArray(readRes?.data) ? readRes.data : [];
				state.inboxReadRows = readArr.sort(byPublishDesc).slice(0, lim);
			} catch {
				state.inboxUrgentRows = [];
				state.inboxNormalUnreadRows = [];
				state.inboxReadRows = [];
			} finally {
				state.inboxLoading = false;
			}
		};

		const openIamPortal = () => {
			if (state.iamConfig.iamHost) {
				window.open(state.iamConfig.iamHost, '_blank', 'noopener,noreferrer');
			}
		};

		const copyIamHost = async () => {
			if (!state.iamConfig.iamHost) return;
			try {
				await navigator.clipboard.writeText(state.iamConfig.iamHost);
				ElMessage.success('已复制到剪贴板');
			} catch {
				ElMessage.info(state.iamConfig.iamHost);
			}
		};

		const goPath = (path: string) => {
			router.push({ path }).catch(() => {});
		};

		const onNavClick = (url: string) => {
			router.push({ path: url }).catch(() => {});
		};

		const openInboxDetail = (row: any) => {
			if (row?.notice == null) return;
			router
				.push({
					name: NOTICE_INBOX_DETAIL_NAME,
					params: { noticeId: String(row.notice) },
					query: { from: encodeURIComponent(route.fullPath) },
				})
				.catch(() => {});
		};

		onMounted(() => {
			loadIAMConfig();
			fetchInboxPreview();
		});

		onActivated(() => {
			fetchInboxPreview();
		});

		return {
			...toRefs(state),
			extraColumns: EXTRA_COLUMNS,
			openIamPortal,
			copyIamHost,
			goPath,
			onNavClick,
			openInboxDetail,
		};
	},
});
</script>

<style scoped lang="scss">
.home-container {
	box-sizing: border-box;
	min-height: 100%;
	padding: 10px 12px 16px;
	background: var(--el-bg-color-page);
}

/* 3×3 分栏铺满主区域 */
.home-columns-grid {
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	grid-template-rows: repeat(3, minmax(220px, 1fr));
	gap: 12px;
	align-items: stretch;
	min-height: calc(100vh - 88px);
}

.column-card {
	height: 100%;
	min-height: 0;
	border-radius: 10px;
	display: flex;
	flex-direction: column;
	border: 1px solid var(--el-border-color-lighter);

	:deep(.el-card__header) {
		padding: 10px 12px;
		border-bottom: 1px solid var(--el-border-color-lighter);
	}

	:deep(.el-card__body) {
		flex: 1;
		min-height: 0;
		padding: 10px 12px 12px;
		overflow: hidden;
		display: flex;
		flex-direction: column;
	}
}

/* 通知栏：内容高度按 8 行固定，不随数据撑开整卡 */
.notice-column-card :deep(.el-card__body) {
	justify-content: flex-start;
}

.card-header {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 6px;

	&--split {
		width: 100%;
	}
}

.card-title {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	font-size: 13px;
	font-weight: 600;
	color: var(--el-text-color-primary);
	line-height: 1.25;
}

.title-icon {
	font-size: 16px;
	color: var(--el-color-primary);
	flex-shrink: 0;
}

.header-actions {
	display: flex;
	align-items: center;
	gap: 2px;
	flex-shrink: 0;
}

.column-scroll {
	flex: 1;
	min-height: 0;
	height: 100%;
}

.column-scroll :deep(.el-scrollbar__wrap) {
	overflow-x: hidden;
}

.card-body-flex {
	display: flex;
	flex-direction: column;
	gap: 10px;
	padding-bottom: 4px;
}

.sso-desc {
	line-height: 1.5;
	font-size: 12px;
}

.sso-tags {
	display: flex;
	flex-wrap: wrap;
	gap: 6px;
}

.sso-actions {
	display: flex;
	flex-direction: row;
	flex-wrap: wrap;
	align-items: center;
	gap: 8px;
}

.notice-card-body {
	--notice-row-h: 56px;
	--notice-list-8-h: calc(8 * var(--notice-row-h));
	flex: 0 0 auto;
	position: relative;
	display: flex;
	flex-direction: column;
	width: 100%;
}

.notice-home-tabs {
	flex: 0 0 auto;
	display: flex;
	flex-direction: column;
	width: 100%;

	:deep(.el-tabs__header) {
		margin: 0 0 6px;
		flex-shrink: 0;
	}

	:deep(.el-tabs__nav-wrap)::after {
		height: 1px;
	}

	:deep(.el-tabs__item) {
		font-size: 12px;
		padding: 0 10px;
		height: 32px;
		line-height: 32px;
	}

	:deep(.el-tabs__content) {
		flex: 0 0 auto;
		height: var(--notice-list-8-h);
		overflow: hidden;
	}

	:deep(.el-tab-pane) {
		height: var(--notice-list-8-h);
		overflow: hidden;
	}
}

.notice-tab-label {
	position: relative;
	display: inline-block;
	padding-right: 2px;
}

.notice-tab-count {
	margin-left: 2px;
	font-size: 10px;
	font-weight: 600;
	color: var(--el-color-primary);
	line-height: 1;
	vertical-align: super;
}

.notice-tab-pane-body {
	height: var(--notice-list-8-h);
	flex: 0 0 auto;
	display: flex;
	flex-direction: column;
	overflow: hidden;
}

.notice-tab-scroll {
	height: 100%;
	flex: 0 0 auto;
}

.notice-tab-scroll :deep(.el-scrollbar__wrap) {
	overflow-x: hidden;
	max-height: var(--notice-list-8-h);
}

.notice-tab-empty {
	min-height: var(--notice-list-8-h);
	display: flex;
	align-items: center;
	justify-content: center;
	padding: 8px 0;
	box-sizing: border-box;
}

.notice-item--read .notice-title {
	color: var(--el-text-color-secondary);
}

.notice-card-body .notice-list {
	list-style: none;
	margin: 0;
	padding: 0;
	min-height: var(--notice-list-8-h);
	box-sizing: border-box;
}

.notice-card-body .notice-item {
	display: flex;
	flex-direction: row;
	align-items: center;
	gap: 8px;
	min-height: var(--notice-row-h);
	box-sizing: border-box;
	padding: 8px 6px;
	border-radius: 6px;
	cursor: pointer;
	transition: background 0.2s ease;

	&:hover {
		background: var(--el-fill-color-light);
	}

	& + & {
		border-top: 1px solid var(--el-border-color-extra-light);
	}
}

.notice-item-main {
	display: flex;
	flex-direction: column;
	gap: 4px;
	width: 100%;
	min-width: 0;
}

.notice-type-tag {
	flex-shrink: 0;
}

.notice-card-body .notice-title {
	font-size: 12px;
	color: var(--el-text-color-primary);
	line-height: 1.35;
	display: -webkit-box;
	line-clamp: 1;
	-webkit-line-clamp: 1;
	-webkit-box-orient: vertical;
	overflow: hidden;
	word-break: break-all;
}

.notice-time {
	font-size: 11px;
	color: var(--el-text-color-secondary);
}

.quick-nav {
	display: grid;
	gap: 8px;
	align-content: start;
	padding-bottom: 4px;
}

.quick-nav--stack {
	grid-template-columns: repeat(2, minmax(0, 1fr));
}

.quick-nav-item {
	display: flex;
	flex-direction: row;
	align-items: center;
	justify-content: flex-start;
	gap: 8px;
	padding: 8px 6px;
	border-radius: 8px;
	background: var(--el-fill-color-blank);
	border: 1px solid var(--el-border-color-lighter);
	cursor: pointer;
	transition: all 0.2s ease;

	&:hover {
		border-color: var(--el-color-primary-light-5);
		background: var(--el-color-primary-light-9);
	}
}

.quick-nav-icon-wrap {
	width: 32px;
	height: 32px;
	min-width: 32px;
	border-radius: 8px;
	display: flex;
	align-items: center;
	justify-content: center;
	background: var(--el-bg-color);
	margin-bottom: 0;
}

.quick-nav-icon {
	font-size: 16px;
}

.quick-nav-label {
	font-size: 11px;
	text-align: left;
	color: var(--el-text-color-regular);
	line-height: 1.3;
	word-break: break-all;
	flex: 1;
	min-width: 0;
}

.placeholder-body {
	display: flex;
	flex-direction: column;
	gap: 10px;
	padding-bottom: 4px;
}

.placeholder-list {
	margin: 0;
	padding-left: 1.1em;
	font-size: 12px;
	color: var(--el-text-color-regular);
	line-height: 1.55;
}

@media (max-width: 900px) {
	.home-columns-grid {
		grid-template-columns: repeat(2, minmax(0, 1fr));
		grid-template-rows: none;
		grid-auto-rows: minmax(200px, auto);
		min-height: auto;
	}

	.quick-nav--stack {
		grid-template-columns: 1fr;
	}

	/* 通知栏保持单行布局，保证 8 行固定高度 */
	.notice-card-body .notice-item {
		flex-direction: row;
	}
}

@media (max-width: 560px) {
	.home-columns-grid {
		grid-template-columns: 1fr;
		grid-auto-rows: minmax(180px, auto);
	}
}
</style>
