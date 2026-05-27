<template>
	<div class="home-container">
		<div class="home-columns-grid">
			<div class="home-col-stack home-col-stack--side">
			<!-- 左1 AI助手 -->
			<el-card class="column-card home-grid-ai home-embed-home-card" shadow="hover">
				<template #header>
					<div class="card-header card-header--split">
						<span class="card-title">
							<el-icon class="title-icon"><ChatDotRound /></el-icon>
							AI助手
						</span>
						<div class="header-actions">
							<el-button text type="primary" size="small" @click="goAiChatMore">更多</el-button>
						</div>
					</div>
				</template>
				<el-scrollbar class="column-scroll sso-apps-scrollbar" v-loading="aiAssistantHomeLoading">
					<ul v-if="aiAssistantHomeRows.length" class="sso-app-grid" aria-label="AI 助手">
						<li v-for="(row, idx) in aiAssistantHomeRows" :key="'ai-' + (row.id ?? idx)">
							<a
								class="sso-app-tile"
								href="#"
								:title="row.name"
								@click.prevent="openAiAssistantItem(row)"
							>
								<span class="sso-app-tile-icon" aria-hidden="true">
									<el-icon><ChatDotRound /></el-icon>
								</span>
								<span class="sso-app-tile-name">{{ row.name || '—' }}</span>
							</a>
						</li>
					</ul>
					<div v-else-if="!aiAssistantHomeLoading" class="home-tile-empty">
						<el-text type="info" size="small">暂无已授权的助手</el-text>
					</div>
				</el-scrollbar>
			</el-card>

			<!-- 左2 单点登录 -->
			<el-card class="column-card column-card--sso home-grid-sso" shadow="hover">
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
						<div class="sso-apps-wrap">
							<el-text type="info" size="small" class="sso-apps-label">常用业务系统</el-text>
							<el-scrollbar class="sso-apps-scrollbar">
								<ul class="sso-app-grid" aria-label="业务系统快捷入口">
									<li v-for="(app, idx) in ssoAppLinks" :key="idx">
										<a
											:href="app.url"
											class="sso-app-tile"
											target="_blank"
											rel="noopener noreferrer"
											:title="app.name"
										>
											<span class="sso-app-tile-icon" aria-hidden="true">
												<el-icon><Link /></el-icon>
											</span>
											<span class="sso-app-tile-name">{{ app.name }}</span>
										</a>
									</li>
								</ul>
							</el-scrollbar>
						</div>
					</div>
				</el-scrollbar>
			</el-card>

			<!-- 左3 工具软件 -->
			<el-card class="column-card tool-sw-home-card home-grid-tool" shadow="hover">
				<template #header>
					<div class="card-header card-header--split">
						<span class="card-title">
							<el-icon class="title-icon"><Download /></el-icon>
							工具软件
						</span>
						<div class="header-actions">
							<el-button text type="primary" size="small" @click="goToolSoftwareManage">更多</el-button>
						</div>
					</div>
				</template>
				<div class="tool-sw-home-pane tool-sw-home-pane--card" v-loading="toolSoftwareHomeLoading">
					<el-scrollbar class="tool-sw-home-scroll">
						<ul v-if="toolSoftwareHomeRows.length" class="tool-sw-home-list">
							<li
								v-for="(row, idx) in toolSoftwareHomeRows"
								:key="'ts-' + (row.id ?? idx)"
								class="tool-sw-home-item"
							>
								<div class="tool-sw-home-main">
									<span class="tool-sw-home-name" :title="row.name">{{ row.name || '—' }}</span>
									<span v-if="row.version" class="tool-sw-home-meta">版本 {{ row.version }}</span>
								</div>
								<el-button
									type="primary"
									link
									size="small"
									:disabled="!toolRowDownloadable(row)"
									@click.stop="onToolSoftwareDownload(row)"
								>
									下载
								</el-button>
							</li>
						</ul>
						<div v-else-if="!toolSoftwareHomeLoading" class="tool-sw-home-empty">
							<el-text type="info" size="small">暂无可下载的工具软件</el-text>
						</div>
					</el-scrollbar>
				</div>
			</el-card>
			</div>

			<div class="home-col-stack home-col-stack--middle">
			<!-- 中1 党委 -->
			<el-card class="column-card bulletin-column-card party-column-card home-grid-party" shadow="hover">
				<template #header>
					<div class="card-header card-header--split">
						<span class="card-title">
							<el-icon class="title-icon title-icon--party"><Reading /></el-icon>
							党委
						</span>
						<div class="header-actions">
							<el-button text type="primary" size="small" @click="goPartyBulletinMore">更多</el-button>
						</div>
					</div>
				</template>
				<div class="bulletin-card-body" v-loading="partyBulletinHomeLoading">
					<div
						v-if="partyBulletinHomeRows.length"
						ref="partyMarqueeOuterRef"
						class="bulletin-cover-marquee-outer"
						@mouseenter="partyMarqueePaused = true"
						@mouseleave="partyMarqueePaused = false"
					>
						<template v-if="partyBulletinHomeRows.length > 1">
							<el-button
								class="bulletin-cover-nav bulletin-cover-nav--prev"
								circle
								type="primary"
								aria-label="上一张"
								@click.stop="partyMarqueePrev"
							>
								<el-icon><ArrowLeft /></el-icon>
							</el-button>
							<el-button
								class="bulletin-cover-nav bulletin-cover-nav--next"
								circle
								type="primary"
								aria-label="下一张"
								@click.stop="partyMarqueeNext"
							>
								<el-icon><ArrowRight /></el-icon>
							</el-button>
						</template>
						<div class="bulletin-cover-viewport">
							<div ref="partyMarqueeTrackRef" class="bulletin-cover-marquee-track" :style="partyMarqueeTrackStyle">
								<ul class="bulletin-cover-marquee-segment">
									<li
										v-for="(row, idx) in partyBulletinHomeRows"
										:key="'pb1-' + (row.id ?? idx)"
										class="bulletin-cover-slide"
										:style="partySlideItemStyle"
										role="button"
										tabindex="0"
										:title="row.summary || row.title"
										@click="openPartyDetail(row)"
										@keyup.enter="openPartyDetail(row)"
									>
										<div class="bulletin-cover-slide-media">
											<el-image
												v-if="row.cover"
												:src="partyCoverSrc(row)"
												fit="cover"
												class="bulletin-cover-slide-img"
											/>
											<div v-else class="bulletin-cover-slide-placeholder party-cover-slide-placeholder" />
											<el-tag
												v-if="row.category_name"
												type="warning"
												size="small"
												effect="dark"
												class="bulletin-cover-slide-cat"
											>
												{{ row.category_name }}
											</el-tag>
										</div>
										<div class="bulletin-cover-slide-cap party-cover-slide-cap">
											<span class="bulletin-cover-slide-title">{{ row.title }}</span>
											<span v-if="row.summary" class="bulletin-cover-slide-sum">{{ row.summary }}</span>
										</div>
									</li>
								</ul>
								<ul v-if="partyBulletinHomeRows.length > 1" class="bulletin-cover-marquee-segment" aria-hidden="true">
									<li
										v-for="(row, idx) in partyBulletinHomeRows"
										:key="'pb2-' + (row.id ?? idx)"
										class="bulletin-cover-slide"
										:style="partySlideItemStyle"
										role="button"
										tabindex="-1"
										:title="row.summary || row.title"
										@click="openPartyDetail(row)"
									>
										<div class="bulletin-cover-slide-media">
											<el-image
												v-if="row.cover"
												:src="partyCoverSrc(row)"
												fit="cover"
												class="bulletin-cover-slide-img"
											/>
											<div v-else class="bulletin-cover-slide-placeholder party-cover-slide-placeholder" />
											<el-tag
												v-if="row.category_name"
												type="warning"
												size="small"
												effect="dark"
												class="bulletin-cover-slide-cat"
											>
												{{ row.category_name }}
											</el-tag>
										</div>
										<div class="bulletin-cover-slide-cap party-cover-slide-cap">
											<span class="bulletin-cover-slide-title">{{ row.title }}</span>
											<span v-if="row.summary" class="bulletin-cover-slide-sum">{{ row.summary }}</span>
										</div>
									</li>
								</ul>
							</div>
						</div>
					</div>
					<div v-else-if="!partyBulletinHomeLoading" class="bulletin-empty">
						<el-text type="info" size="small">暂无党委宣传内容</el-text>
						<el-button text type="primary" size="small" @click="goPartyBulletinMore">查看更多</el-button>
					</div>
				</div>
			</el-card>

			<!-- 中2 资讯快报 -->
			<el-card class="column-card bulletin-column-card home-grid-bulletin" shadow="hover">
				<template #header>
					<div class="card-header card-header--split">
						<span class="card-title">
							<el-icon class="title-icon"><Flag /></el-icon>
							资讯快报
						</span>
						<div class="header-actions">
							<el-button text type="primary" size="small" @click="goPath(bulletinPublicPath)">更多</el-button>
						</div>
					</div>
				</template>
				<div class="bulletin-card-body" v-loading="bulletinHomeLoading">
					<div
						v-if="bulletinHomeRows.length"
						ref="bulletinMarqueeOuterRef"
						class="bulletin-cover-marquee-outer"
						@mouseenter="bulletinMarqueePaused = true"
						@mouseleave="bulletinMarqueePaused = false"
					>
						<template v-if="bulletinHomeRows.length > 1">
							<el-button
								class="bulletin-cover-nav bulletin-cover-nav--prev"
								circle
								type="primary"
								aria-label="上一张"
								@click.stop="bulletinMarqueePrev"
							>
								<el-icon><ArrowLeft /></el-icon>
							</el-button>
							<el-button
								class="bulletin-cover-nav bulletin-cover-nav--next"
								circle
								type="primary"
								aria-label="下一张"
								@click.stop="bulletinMarqueeNext"
							>
								<el-icon><ArrowRight /></el-icon>
							</el-button>
						</template>
						<div class="bulletin-cover-viewport">
							<div ref="bulletinMarqueeTrackRef" class="bulletin-cover-marquee-track" :style="bulletinMarqueeTrackStyle">
								<ul class="bulletin-cover-marquee-segment">
									<li
										v-for="(row, idx) in bulletinHomeRows"
										:key="'b1-' + (row.id ?? idx)"
										class="bulletin-cover-slide"
										:style="bulletinSlideItemStyle"
										role="button"
										tabindex="0"
										:title="row.summary || row.title"
										@click="openBulletinDetail(row)"
										@keyup.enter="openBulletinDetail(row)"
									>
										<div class="bulletin-cover-slide-media">
											<el-image
												v-if="row.cover"
												:src="bulletinCoverSrc(row)"
												fit="cover"
												class="bulletin-cover-slide-img"
											/>
											<div v-else class="bulletin-cover-slide-placeholder" />
											<el-tag
												v-if="row.category_name"
												type="warning"
												size="small"
												effect="dark"
												class="bulletin-cover-slide-cat"
											>
												{{ row.category_name }}
											</el-tag>
										</div>
										<div class="bulletin-cover-slide-cap">
											<span class="bulletin-cover-slide-title">{{ row.title }}</span>
											<span v-if="row.summary" class="bulletin-cover-slide-sum">{{ row.summary }}</span>
										</div>
									</li>
								</ul>
								<ul v-if="bulletinHomeRows.length > 1" class="bulletin-cover-marquee-segment" aria-hidden="true">
									<li
										v-for="(row, idx) in bulletinHomeRows"
										:key="'b2-' + (row.id ?? idx)"
										class="bulletin-cover-slide"
										:style="bulletinSlideItemStyle"
										role="button"
										tabindex="-1"
										:title="row.summary || row.title"
										@click="openBulletinDetail(row)"
									>
										<div class="bulletin-cover-slide-media">
											<el-image
												v-if="row.cover"
												:src="bulletinCoverSrc(row)"
												fit="cover"
												class="bulletin-cover-slide-img"
											/>
											<div v-else class="bulletin-cover-slide-placeholder" />
											<el-tag
												v-if="row.category_name"
												type="warning"
												size="small"
												effect="dark"
												class="bulletin-cover-slide-cat"
											>
												{{ row.category_name }}
											</el-tag>
										</div>
										<div class="bulletin-cover-slide-cap">
											<span class="bulletin-cover-slide-title">{{ row.title }}</span>
											<span v-if="row.summary" class="bulletin-cover-slide-sum">{{ row.summary }}</span>
										</div>
									</li>
								</ul>
							</div>
						</div>
					</div>
					<div v-else-if="!bulletinHomeLoading" class="bulletin-empty">
						<el-text type="info" size="small">暂无展示中的宣传内容</el-text>
						<el-button text type="primary" size="small" @click="goPath(bulletinPublicPath)">进入宣传栏</el-button>
					</div>
				</div>
			</el-card>
			</div>

			<div class="home-col-stack home-col-stack--side">
			<!-- 右1 通知公告 -->
			<el-card class="column-card notice-column-card home-grid-notice" shadow="hover">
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
												<div class="notice-meta">
													<span v-if="row.notice_creator_name" class="notice-meta-line">
														<span class="notice-meta-label">创建人</span>
														<span class="notice-meta-value" :title="row.notice_creator_name">{{ row.notice_creator_name }}</span>
													</span>
													<span v-if="row.publish_at" class="notice-meta-line">
														<span class="notice-meta-label">发布时间</span>
														<span class="notice-meta-value">{{ row.publish_at }}</span>
													</span>
												</div>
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
												<div class="notice-meta">
													<span v-if="row.notice_creator_name" class="notice-meta-line">
														<span class="notice-meta-label">创建人</span>
														<span class="notice-meta-value" :title="row.notice_creator_name">{{ row.notice_creator_name }}</span>
													</span>
													<span v-if="row.publish_at" class="notice-meta-line">
														<span class="notice-meta-label">发布时间</span>
														<span class="notice-meta-value">{{ row.publish_at }}</span>
													</span>
												</div>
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
											<div class="notice-item-tags">
												<el-tag type="success" size="small" effect="plain" class="notice-type-tag">已读</el-tag>
												<el-tag
													v-if="row.notice_type === 'urgent'"
													type="warning"
													size="small"
													effect="plain"
													class="notice-type-tag"
												>
													紧急
												</el-tag>
											</div>
											<div class="notice-item-main">
												<span class="notice-title" :title="row.notice_title">{{ row.notice_title }}</span>
												<div class="notice-meta">
													<span v-if="row.notice_creator_name" class="notice-meta-line">
														<span class="notice-meta-label">创建人</span>
														<span class="notice-meta-value" :title="row.notice_creator_name">{{ row.notice_creator_name }}</span>
													</span>
													<span v-if="row.publish_at" class="notice-meta-line">
														<span class="notice-meta-label">发布时间</span>
														<span class="notice-meta-value">{{ row.publish_at }}</span>
													</span>
												</div>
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

			<!-- 右2 日常贴士 -->
			<el-card class="column-card daily-tips-home-card home-grid-tips" shadow="hover">
				<template #header>
					<div class="card-header">
						<span class="card-title">
							<el-icon class="title-icon"><Sunny /></el-icon>
							日常贴士
							<el-tag class="daily-tips-demo-tag" type="info" size="small" effect="plain">Demo</el-tag>
						</span>
					</div>
				</template>
				<div class="daily-tips-home-pane daily-tips-home-pane--card">
					<el-scrollbar class="daily-tips-home-scroll">
						<ul class="daily-tips-demo-list">
							<li
								v-for="tip in dailyTipsDemo"
								:key="tip.id"
								class="daily-tips-demo-item"
							>
								<span class="daily-tips-demo-title">{{ tip.title }}</span>
								<span class="daily-tips-demo-text">{{ tip.content }}</span>
							</li>
						</ul>
						<p class="daily-tips-demo-hint">
							<el-text type="info" size="small">以上为演示数据，正式功能待规划后接入。</el-text>
						</p>
					</el-scrollbar>
				</div>
			</el-card>

			<!-- 右3 BI报表 -->
			<el-card class="column-card home-grid-bi home-embed-home-card" shadow="hover">
				<template #header>
					<div class="card-header card-header--split">
						<span class="card-title">
							<el-icon class="title-icon"><DataAnalysis /></el-icon>
							BI报表
						</span>
						<div class="header-actions">
							<el-button text type="primary" size="small" @click="goBiReportMore">更多</el-button>
						</div>
					</div>
				</template>
				<el-scrollbar class="column-scroll sso-apps-scrollbar" v-loading="biReportHomeLoading">
					<ul v-if="biReportHomeRows.length" class="sso-app-grid" aria-label="BI 报表">
						<li v-for="(row, idx) in biReportHomeRows" :key="'bi-' + (row.id ?? idx)">
							<a
								class="sso-app-tile"
								href="#"
								:title="row.name"
								@click.prevent="openBiReportItem(row)"
							>
								<span class="sso-app-tile-icon" aria-hidden="true">
									<el-icon><DataAnalysis /></el-icon>
								</span>
								<span class="sso-app-tile-name">{{ row.name || '—' }}</span>
							</a>
						</li>
					</ul>
					<div v-else-if="!biReportHomeLoading" class="home-tile-empty">
						<el-text type="info" size="small">暂无已授权的报表</el-text>
					</div>
				</el-scrollbar>
			</el-card>
			</div>

		</div>
	</div>
</template>

<script lang="ts">
import { toRefs, reactive, defineComponent, ref, computed, watch, nextTick, onMounted, onActivated, onBeforeUnmount } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import type { RouteRecordName, RouteRecordNormalized } from 'vue-router';
import { ElMessage } from 'element-plus';
import {
	Key,
	Bell,
	Download,
	Sunny,
	Flag,
	Reading,
	ArrowLeft,
	ArrowRight,
	Link,
	ChatDotRound,
	DataAnalysis,
} from '@element-plus/icons-vue';
import * as loginApi from '/@/views/system/login/api';
import * as noticeApi from '/@/views/inform_notic/api';
import * as bulletinApi from '/@/views/inform_bulletin/api';
import * as partyCommitteeApi from '/@/views/party_committee/api';
import { NOTICE_INBOX_PATH, NOTICE_INBOX_DETAIL_NAME } from '/@/views/inform_notic/routes';
import { BULLETIN_PUBLIC_PATH, BULLETIN_PUBLIC_DETAIL_NAME } from '/@/views/inform_bulletin/routes';
import {
	PARTY_COMMITTEE_PUBLIC_PATH,
	PARTY_COMMITTEE_PUBLIC_DETAIL_NAME,
} from '/@/views/party_committee/routes';
import { getBaseURL } from '/@/utils/baseUrl';
import { GetList as toolSoftwareGetList, DownloadToolAllBundle } from '/@/views/tool_software/api';
import { GetAuthorizedList as getAiAssistantAuthorizedList } from '/@/views/aiKnowledge/aiChat/api';
import { GetAuthorizedList as getBiReportAuthorizedList } from '/@/views/bi_report/biReportViewer/api';

/** 首页通知栏每类固定条数与列表可视行数 */
const NOTICE_HOME_PREVIEW_LIMIT = 8;

/** 首页工具软件下载预览条数（列表区域随栏高滚动展示） */
const TOOL_SOFTWARE_HOME_LIMIT = 20;

/** 日常贴士 Demo 静态数据（占位，待正式功能开发后替换） */
const DAILY_TIPS_DEMO = [
	{ id: 1, title: '就餐信息', content: '今日就餐时间为11:30-12:30，请按时就餐。' },
	{ id: 2, title: '办公节能', content: '离开工位请关闭显示器；下班后检查空调与照明。' },
	{ id: 3, title: '文件安全', content: '涉密材料勿通过个人网盘或即时通讯外传。' },
	{ id: 4, title: '健康提醒', content: '久坐每小时起身活动 3～5 分钟，注意用眼休息。' },
] as const;

/** 首页党委宣传预览条数（与资讯快报一致，供封面轮播使用） */
const PARTY_COMMITTEE_HOME_LIMIT = 18;

/** 首页宣传跑马灯条数(与后端home接口一致量级) */
const BULLETIN_HOME_LIMIT = 18;

/** 静默刷新宣传数据间隔（毫秒），非实时推送 */
const BULLETIN_HOME_POLL_MS = 10 * 60 * 1000;

/** 封面轮播：每张静止展示时长（毫秒），再滑到下一张 */
const BULLETIN_MARQUEE_DWELL_MS = 2000;

/** 封面轮播：横向切换动画时长（毫秒） */
const BULLETIN_MARQUEE_MOVE_MS = 480;

type HomeCoverMarqueeConfig = {
	getRows: () => unknown[];
	getLoading: () => boolean;
	getPaused: () => boolean;
};

/** 首页封面轮播（资讯快报 / 党委等复用） */
function createHomeCoverMarquee(config: HomeCoverMarqueeConfig) {
	let dwellTimer: ReturnType<typeof setTimeout> | null = null;
	let transitionCleanup: (() => void) | null = null;
	let resizeObserver: ResizeObserver | null = null;

	const outerRef = ref<HTMLElement | null>(null);
	const trackRef = ref<HTMLElement | null>(null);
	const translate = ref(0);
	const noTransition = ref(false);
	const stepPx = ref(0);
	const loopWidth = ref(0);

	const trackStyle = computed(() => ({
		transform: `translate3d(${translate.value}px,0,0)`,
		transition: noTransition.value ? 'none' : `transform ${BULLETIN_MARQUEE_MOVE_MS}ms ease`,
	}));

	const slideItemStyle = computed(() => {
		const w = stepPx.value;
		if (w <= 0) return {};
		return {
			flex: `0 0 ${w}px`,
			width: `${w}px`,
			minWidth: `${w}px`,
		};
	});

	const clearDwell = () => {
		if (dwellTimer != null) {
			clearTimeout(dwellTimer);
			dwellTimer = null;
		}
	};

	const clearTransition = () => {
		if (transitionCleanup) {
			transitionCleanup();
			transitionCleanup = null;
		}
	};

	const measureStep = () => {
		const outer = outerRef.value;
		if (!outer) {
			stepPx.value = 0;
			loopWidth.value = 0;
			return;
		}
		const w = Math.max(0, Math.round(outer.clientWidth));
		const n = config.getRows().length;
		stepPx.value = w;
		loopWidth.value = n > 0 ? n * w : 0;
	};

	const scheduleDwell = () => {
		clearDwell();
		if (config.getRows().length <= 1 || config.getPaused() || config.getLoading()) return;
		dwellTimer = setTimeout(() => {
			dwellTimer = null;
			if (config.getRows().length <= 1 || config.getPaused()) return;
			moveByDirection(1);
		}, BULLETIN_MARQUEE_DWELL_MS);
	};

	const runAnimatedMove = (target: number, willSnapLoop: boolean) => {
		const track = trackRef.value;
		if (!track) return;

		clearTransition();

		let settled = false;
		let moveFallbackTimer: ReturnType<typeof setTimeout> | null = null;

		const finish = () => {
			if (settled) return;
			settled = true;
			if (moveFallbackTimer != null) {
				clearTimeout(moveFallbackTimer);
				moveFallbackTimer = null;
			}
			track.removeEventListener('transitionend', onEnd);
			transitionCleanup = null;
			if (willSnapLoop) {
				noTransition.value = true;
				translate.value = 0;
				requestAnimationFrame(() => {
					noTransition.value = false;
					scheduleDwell();
				});
			} else {
				scheduleDwell();
			}
		};

		const onEnd = (e: TransitionEvent) => {
			if (e.propertyName !== 'transform' || e.target !== track) return;
			finish();
		};

		track.addEventListener('transitionend', onEnd);
		transitionCleanup = () => {
			track.removeEventListener('transitionend', onEnd);
			if (moveFallbackTimer != null) {
				clearTimeout(moveFallbackTimer);
				moveFallbackTimer = null;
			}
		};

		moveFallbackTimer = setTimeout(() => {
			moveFallbackTimer = null;
			finish();
		}, BULLETIN_MARQUEE_MOVE_MS + 80);

		translate.value = target;
	};

	/** dir 1 = 下一张（向左），-1 = 上一张（向右） */
	const moveByDirection = (dir: 1 | -1) => {
		if (config.getRows().length <= 1) return;
		const step = stepPx.value;
		const loopW = loopWidth.value;
		if (step <= 0 || loopW <= 0) {
			measureStep();
			scheduleDwell();
			return;
		}

		clearTransition();

		let target = translate.value - dir * step;

		if (dir === -1 && target > 0) {
			noTransition.value = true;
			translate.value = -loopW + step;
			requestAnimationFrame(() => {
				noTransition.value = false;
				scheduleDwell();
			});
			return;
		}

		if (dir === 1 && Math.abs(target) >= loopW) {
			target = -loopW;
		}

		const willSnapLoop = dir === 1 && Math.abs(target) >= loopW - 1;
		runAnimatedMove(target, willSnapLoop);
	};

	const next = () => {
		clearDwell();
		clearTransition();
		moveByDirection(1);
	};

	const prev = () => {
		clearDwell();
		clearTransition();
		moveByDirection(-1);
	};

	watch(
		() => [config.getLoading(), config.getRows().length] as const,
		([loading, len], prevState) => {
			if (loading) return;
			const prevLen = prevState?.[1];
			if (prevLen != null && len !== prevLen) {
				translate.value = 0;
				noTransition.value = true;
			}
			nextTick(() => {
				measureStep();
				if (prevLen != null && len !== prevLen) {
					requestAnimationFrame(() => {
						noTransition.value = false;
					});
				}
				clearDwell();
				clearTransition();
				if (len > 1 && !config.getPaused()) {
					scheduleDwell();
				}
			});
		},
		{ flush: 'post' },
	);

	watch(
		() => config.getPaused(),
		(paused) => {
			if (paused) {
				clearDwell();
				clearTransition();
			} else if (config.getRows().length > 1 && !config.getLoading()) {
				scheduleDwell();
			}
		},
	);

	const setupResizeObserver = () => {
		nextTick(() => {
			const el = outerRef.value;
			if (!el || typeof ResizeObserver === 'undefined') return;
			resizeObserver = new ResizeObserver(() => {
				measureStep();
				const loopW = loopWidth.value;
				if (loopW > 0 && Math.abs(translate.value) >= loopW) {
					noTransition.value = true;
					translate.value = 0;
					requestAnimationFrame(() => {
						noTransition.value = false;
					});
				}
			});
			resizeObserver.observe(el);
		});
	};

	const cleanup = () => {
		clearDwell();
		clearTransition();
		if (resizeObserver != null) {
			resizeObserver.disconnect();
			resizeObserver = null;
		}
	};

	return {
		outerRef,
		trackRef,
		trackStyle,
		slideItemStyle,
		next,
		prev,
		setupResizeObserver,
		cleanup,
	};
}

/** 单点登录卡片：外部业务系统快捷入口（新窗口打开） */
const SSO_APP_LINKS: { url: string; name: string }[] = [
	{ url: 'http://10.4.1.28/', name: '标准全文信息检索' },
	{ url: 'http://oa.lovol.com/', name: 'OA系统' },
	{ url: 'https://auth.lovol.com/', name: '车联网平台' },
	{ url: 'http://172.16.100.197:8080/oauth/login', name: 'PMS系统' },
	{ url: 'https://lcrm.lovol.com/#/login', name: 'CRM系统' },
	{ url: 'http://172.16.60.13/#/', name: 'FMEA系统' },
	{ url: 'http://172.16.70.85/', name: '电子报账系统' },
	{ url: 'https://erp.lovol.com/', name: 'ERP系统' },
	{ url: 'https://bi.lovol.com/webroot/decision/', name: '数据决策平台' },
	{ url: 'https://qms.lovol.com:8443/a/login', name: 'PRTS系统' },
	{ url: 'https://weilearning.weichai.com', name: 'WeiLearning系统' },
];

export default defineComponent({
	name: 'home',
	components: {
		Key,
		Bell,
		Download,
		Sunny,
		Flag,
		Reading,
		ArrowLeft,
		ArrowRight,
		Link,
		ChatDotRound,
		DataAnalysis,
	},
	setup() {
		const router = useRouter();
		const route = useRoute();

		let bulletinPollTimer: ReturnType<typeof setInterval> | null = null;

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
			toolSoftwareHomeRows: [] as any[],
			toolSoftwareHomeLoading: false,
			bulletinHomeRows: [] as any[],
			bulletinHomeLoading: false,
			bulletinMarqueePaused: false,
			bulletinPublicPath: BULLETIN_PUBLIC_PATH,
			partyBulletinHomeRows: [] as any[],
			partyBulletinHomeLoading: false,
			partyMarqueePaused: false,
			aiAssistantHomeRows: [] as { id: number; name: string; iframe_url: string }[],
			aiAssistantHomeLoading: false,
			biReportHomeRows: [] as { id: number; name: string; iframe_url: string }[],
			biReportHomeLoading: false,
		});

		const bulletinMarquee = createHomeCoverMarquee({
			getRows: () => state.bulletinHomeRows,
			getLoading: () => state.bulletinHomeLoading,
			getPaused: () => state.bulletinMarqueePaused,
		});

		const partyMarquee = createHomeCoverMarquee({
			getRows: () => state.partyBulletinHomeRows,
			getLoading: () => state.partyBulletinHomeLoading,
			getPaused: () => state.partyMarqueePaused,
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

		const fetchAiAssistantHome = async () => {
			state.aiAssistantHomeLoading = true;
			try {
				const res: any = await getAiAssistantAuthorizedList();
				const list = (res?.data ?? []) as { id: number; name: string; iframe_url: string }[];
				state.aiAssistantHomeRows = Array.isArray(list) ? list : [];
			} catch {
				state.aiAssistantHomeRows = [];
			} finally {
				state.aiAssistantHomeLoading = false;
			}
		};

		const openHomeEmbedItem = (row: { name?: string; iframe_url?: string }, label: string) => {
			const url = row?.iframe_url?.trim();
			if (!url) {
				ElMessage.warning(`「${row?.name || label}」暂无访问地址`);
				return;
			}
			window.open(url, '_blank', 'noopener,noreferrer');
		};

		const openAiAssistantItem = (row: { id: number; name: string; iframe_url: string }) => {
			openHomeEmbedItem(row, '助手');
		};

		const fetchBiReportHome = async () => {
			state.biReportHomeLoading = true;
			try {
				const res: any = await getBiReportAuthorizedList();
				const list = (res?.data ?? []) as { id: number; name: string; iframe_url: string }[];
				state.biReportHomeRows = Array.isArray(list) ? list : [];
			} catch {
				state.biReportHomeRows = [];
			} finally {
				state.biReportHomeLoading = false;
			}
		};

		const openBiReportItem = (row: { id: number; name: string; iframe_url: string }) => {
			openHomeEmbedItem(row, '报表');
		};

		const findMenuTarget = (scoreFn: (hay: string) => number): { name?: RouteRecordName; path: string } | null => {
			let best: { r: RouteRecordNormalized; score: number } | null = null;
			for (const r of router.getRoutes()) {
				const name = String(r.name ?? '');
				let fullPath = '';
				try {
					if (r.name != null && String(r.name) !== '') {
						fullPath = router.resolve({ name: r.name as RouteRecordName }).path;
					}
				} catch {
					fullPath = '';
				}
				if (!fullPath) {
					const p = r.path || '';
					fullPath = p.startsWith('/') ? p : p ? `/${p}` : '';
				}
				const title = String((r.meta as { title?: string })?.title ?? '');
				const hay = `${name}\n${fullPath}\n${title}`;
				let sc = scoreFn(hay);
				if (sc <= 0) continue;
				if (r.redirect != null) sc -= 12;
				if (!best || sc > best.score) best = { r, score: sc };
			}
			if (!best) return null;
			const r = best.r;
			let path = '';
			try {
				if (r.name != null && String(r.name) !== '') {
					path = router.resolve({ name: r.name as RouteRecordName }).path;
				}
			} catch {
				path = '';
			}
			if (!path) {
				const p = r.path || '';
				path = p.startsWith('/') ? p : p ? `/${p}` : '';
			}
			return { name: r.name, path };
		};

		const goAiChatMore = () => {
			const t = findMenuTarget((hay) => {
				if (/aiChat|ai_chat|aiKnowledge\/aiChat/i.test(hay)) return 100;
				if (/AI助手|ai助手|智能助手/i.test(hay)) return 72;
				return 0;
			});
			if (!t || (!t.name && !pathNonEmpty(t.path))) {
				ElMessage.warning('未找到 AI 助手菜单，请在后台配置菜单与权限');
				return;
			}
			if (t.name != null && String(t.name) !== '') {
				router.push({ name: t.name as RouteRecordName }).catch(() => {});
				return;
			}
			goPath(t.path);
		};

		const goBiReportMore = () => {
			const t = findMenuTarget((hay) => {
				if (/biReportViewer|bi_report\/biReportViewer/i.test(hay)) return 100;
				if (/BI报表|bi报表|报表查看/i.test(hay)) return 72;
				return 0;
			});
			if (!t || (!t.name && !pathNonEmpty(t.path))) {
				ElMessage.warning('未找到 BI 报表菜单，请在后台配置菜单与权限');
				return;
			}
			if (t.name != null && String(t.name) !== '') {
				router.push({ name: t.name as RouteRecordName }).catch(() => {});
				return;
			}
			goPath(t.path);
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

		const pathNonEmpty = (p: string) => !!p && p !== '/';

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

		const fetchBulletinHome = async () => {
			state.bulletinHomeLoading = true;
			try {
				const res: any = await bulletinApi.bulletinPublicHome({ limit: BULLETIN_HOME_LIMIT });
				state.bulletinHomeRows = Array.isArray(res?.data) ? res.data : [];
			} catch {
				state.bulletinHomeRows = [];
			} finally {
				state.bulletinHomeLoading = false;
			}
		};

		const fetchPartyBulletinHome = async () => {
			state.partyBulletinHomeLoading = true;
			try {
				const res: any = await partyCommitteeApi.partyCommitteePublicHome({
					limit: PARTY_COMMITTEE_HOME_LIMIT,
				});
				state.partyBulletinHomeRows = Array.isArray(res?.data) ? res.data : [];
			} catch {
				state.partyBulletinHomeRows = [];
			} finally {
				state.partyBulletinHomeLoading = false;
			}
		};

		const goPartyBulletinMore = () => {
			router.push({ path: PARTY_COMMITTEE_PUBLIC_PATH }).catch(() => {});
		};

		const openPartyDetail = (row: any) => {
			if (row?.id == null) return;
			router
				.push({
					name: PARTY_COMMITTEE_PUBLIC_DETAIL_NAME,
					params: { itemId: String(row.id) },
					query: { from: encodeURIComponent(route.fullPath) },
				})
				.catch(() => {});
		};

		const partyCoverSrc = (row: any) => {
			const u = (row?.cover || '').trim();
			if (!u) return '';
			return getBaseURL(u);
		};

		const fetchToolSoftwareHome = async () => {
			state.toolSoftwareHomeLoading = true;
			try {
				const res: any = await toolSoftwareGetList({
					page: 1,
					limit: TOOL_SOFTWARE_HOME_LIMIT,
					status: 1,
				} as Record<string, unknown>);
				state.toolSoftwareHomeRows = Array.isArray(res?.data) ? res.data : [];
			} catch {
				state.toolSoftwareHomeRows = [];
			} finally {
				state.toolSoftwareHomeLoading = false;
			}
		};

		const findToolSoftwareManageTarget = (): { name?: RouteRecordName; path: string } | null => {
			let best: { r: RouteRecordNormalized; score: number } | null = null;
			for (const r of router.getRoutes()) {
				const name = String(r.name ?? '');
				let fullPath = '';
				try {
					if (r.name != null && String(r.name) !== '') {
						fullPath = router.resolve({ name: r.name as RouteRecordName }).path;
					}
				} catch {
					fullPath = '';
				}
				if (!fullPath) {
					const p = r.path || '';
					fullPath = p.startsWith('/') ? p : p ? `/${p}` : '';
				}
				const title = String((r.meta as { title?: string })?.title ?? '');
				const hay = `${name}\n${fullPath}\n${title}`;
				let sc = 0;
				if (/toolSoftwareManage/i.test(hay) || /tool_software\/index/i.test(hay)) sc = 100;
				else if (/toolSoftware|工具软件/i.test(hay)) sc = 72;
				if (sc === 0) continue;
				if (r.redirect != null) sc -= 12;
				if (!best || sc > best.score) best = { r, score: sc };
			}
			if (!best) return null;
			const r = best.r;
			let path = '';
			try {
				if (r.name != null && String(r.name) !== '') {
					path = router.resolve({ name: r.name as RouteRecordName }).path;
				}
			} catch {
				path = '';
			}
			if (!path) {
				const p = r.path || '';
				path = p.startsWith('/') ? p : p ? `/${p}` : '';
			}
			return { name: r.name, path };
		};

		const goToolSoftwareManage = () => {
			const t = findToolSoftwareManageTarget();
			if (!t || (!t.name && !pathNonEmpty(t.path))) {
				ElMessage.warning('未找到工具软件管理菜单，请在后台配置菜单与权限');
				return;
			}
			if (t.name != null && String(t.name) !== '') {
				router.push({ name: t.name as RouteRecordName }).catch(() => {});
				return;
			}
			goPath(t.path);
		};

		const toolRowDownloadable = (row: any): boolean =>
			!!(row?.download_url || (Array.isArray(row?.files) && row.files.length > 0));

		const onToolSoftwareDownload = async (row: any) => {
			const files = row?.files || [];
			if (files.length <= 1) {
				const u = row?.download_url || files[0]?.file_url || files[0]?.download_url;
				if (u) {
					window.open(u, '_blank', 'noopener,noreferrer');
					return;
				}
				ElMessage.warning('暂无可下载文件');
				return;
			}
			try {
				const res = await DownloadToolAllBundle(row.id);
				const ct = (res.headers['content-type'] || '').toLowerCase();
				if (ct.includes('application/json')) {
					const text = await (res.data as Blob).text();
					let msg = '下载失败';
					try {
						const j = JSON.parse(text);
						msg = j.msg || msg;
					} catch {
						/* ignore */
					}
					ElMessage.error(msg);
					return;
				}
				let fileName = `${row.name || 'tool'}_${row.version || ''}_all.zip`.replace(/\s+/g, '_');
				const cd = res.headers['content-disposition'];
				if (cd) {
					const m = cd.match(/filename\*=UTF-8''([^;\s]+)|filename="?([^";]+)"?/i);
					if (m) {
						try {
							fileName = decodeURIComponent((m[1] || m[2] || fileName).replace(/['"]/g, ''));
						} catch {
							fileName = (m[2] || fileName).replace(/['"]/g, '');
						}
					}
				}
				const blob = new Blob([res.data]);
				const elink = document.createElement('a');
				elink.download = fileName;
				elink.style.display = 'none';
				elink.href = URL.createObjectURL(blob);
				document.body.appendChild(elink);
				elink.click();
				URL.revokeObjectURL(elink.href);
				document.body.removeChild(elink);
			} catch (e: any) {
				const resp = e?.response;
				if (resp?.data instanceof Blob) {
					try {
						const text = await resp.data.text();
						const j = JSON.parse(text);
						ElMessage.error(j.msg || '下载失败');
						return;
					} catch {
						/* ignore */
					}
				}
				ElMessage.error(e?.message || '下载失败');
			}
		};

		const openBulletinDetail = (row: any) => {
			if (row?.id == null) return;
			router
				.push({
					name: BULLETIN_PUBLIC_DETAIL_NAME,
					params: { bulletinId: String(row.id) },
					query: { from: encodeURIComponent(route.fullPath) },
				})
				.catch(() => {});
		};

		const bulletinCoverSrc = (row: any) => {
			const u = (row?.cover || '').trim();
			if (!u) return '';
			return getBaseURL(u);
		};

		onMounted(() => {
			loadIAMConfig();
			fetchInboxPreview();
			fetchAiAssistantHome();
			fetchBiReportHome();
			fetchBulletinHome();
			fetchPartyBulletinHome();
			fetchToolSoftwareHome();
			bulletinPollTimer = setInterval(() => {
				fetchBulletinHome();
				fetchPartyBulletinHome();
			}, BULLETIN_HOME_POLL_MS);
			bulletinMarquee.setupResizeObserver();
			partyMarquee.setupResizeObserver();
		});

		onActivated(() => {
			fetchInboxPreview();
			fetchAiAssistantHome();
			fetchBiReportHome();
			fetchBulletinHome();
			fetchPartyBulletinHome();
			fetchToolSoftwareHome();
		});

		onBeforeUnmount(() => {
			if (bulletinPollTimer != null) {
				clearInterval(bulletinPollTimer);
				bulletinPollTimer = null;
			}
			bulletinMarquee.cleanup();
			partyMarquee.cleanup();
		});

		return {
			...toRefs(state),
			bulletinMarqueeOuterRef: bulletinMarquee.outerRef,
			bulletinMarqueeTrackRef: bulletinMarquee.trackRef,
			bulletinMarqueeTrackStyle: bulletinMarquee.trackStyle,
			bulletinSlideItemStyle: bulletinMarquee.slideItemStyle,
			bulletinMarqueeNext: bulletinMarquee.next,
			bulletinMarqueePrev: bulletinMarquee.prev,
			partyMarqueeOuterRef: partyMarquee.outerRef,
			partyMarqueeTrackRef: partyMarquee.trackRef,
			partyMarqueeTrackStyle: partyMarquee.trackStyle,
			partySlideItemStyle: partyMarquee.slideItemStyle,
			partyMarqueeNext: partyMarquee.next,
			partyMarqueePrev: partyMarquee.prev,
			openIamPortal,
			copyIamHost,
			goPath,
			goToolSoftwareManage,
			toolRowDownloadable,
			onToolSoftwareDownload,
			openInboxDetail,
			openBulletinDetail,
			bulletinCoverSrc,
			goPartyBulletinMore,
			openPartyDetail,
			partyCoverSrc,
			openAiAssistantItem,
			goAiChatMore,
			openBiReportItem,
			goBiReportMore,
			ssoAppLinks: SSO_APP_LINKS,
			dailyTipsDemo: DAILY_TIPS_DEMO,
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

/* 左3 + 中2 + 右3 八栏；三列等高；左右各 3 卡均分，中间 2 卡均分 */
.home-columns-grid {
	display: grid;
	grid-template-columns: minmax(0, 1fr) minmax(0, 2fr) minmax(0, 1fr);
	gap: 12px;
	align-items: stretch;
	height: calc(100vh - 88px);
	min-height: calc(100vh - 88px);
}

.home-col-stack--side,
.home-col-stack--middle {
	height: 100%;
	min-height: 0;
	min-width: 0;
}

.home-col-stack--side {
	display: flex;
	flex-direction: column;
	gap: 12px;

	> .column-card {
		flex: 1 1 0;
		width: 100%;
		min-height: 0;
	}
}

/* 通知栏在均分卡片内随高度伸缩，列表区域滚动 */
.home-col-stack--side .notice-card-body {
	flex: 1;
	min-height: 0;
}

.home-col-stack--side .notice-home-tabs {
	flex: 1;
	min-height: 0;
	display: flex;

	:deep(.el-tabs__content) {
		flex: 1;
		min-height: 0;
		height: auto;
		overflow: hidden;
	}

	:deep(.el-tab-pane) {
		height: 100%;
		overflow: hidden;
	}
}

.home-col-stack--side .notice-tab-pane-body {
	flex: 1;
	min-height: 0;
	height: auto;
}

.home-col-stack--side .notice-tab-scroll :deep(.el-scrollbar__wrap) {
	max-height: none;
}

.home-col-stack--middle {
	display: grid;
	grid-template-rows: 1fr 1fr;
	gap: 12px;

	> .column-card {
		height: 100%;
		min-height: 0;
	}
}

.home-columns-grid > .column-card,
.home-col-stack > .column-card {
	min-width: 0;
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

.tool-sw-home-card :deep(.el-card__body),
.daily-tips-home-card :deep(.el-card__body) {
	flex: 1;
	min-height: 0;
	padding: 10px 12px 12px;
	display: flex;
	flex-direction: column;
	overflow: hidden;
}

.tool-sw-home-pane--card,
.daily-tips-home-pane--card {
	flex: 1;
	min-height: 0;
}

/* AI助手 / BI报表：复用单点登录磁贴网格 */
.home-embed-home-card :deep(.el-card__body) {
	flex: 1;
	min-height: 0;
	padding: 10px 12px 12px;
	display: flex;
	flex-direction: column;
	overflow: hidden;
}

.home-embed-home-card .column-scroll {
	flex: 1 1 auto;
	min-height: 0;
}

.home-tile-empty {
	padding: 12px 4px 16px;
	text-align: center;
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

/* 单点登录：正文占满卡片，下方应用区单独滚动，不把网格行撑开 */
.column-card--sso :deep(.el-card__body) {
	min-height: 0;
}

.column-card--sso .column-scroll {
	flex: 1 1 auto;
	min-height: 0;
}

.column-card--sso .card-body-flex {
	flex: 1 1 auto;
	min-height: 0;
	overflow: hidden;
	gap: 6px;
}

.column-card--sso .card-body-flex > .sso-desc,
.column-card--sso .card-body-flex > .sso-tags,
.column-card--sso .card-body-flex > .sso-actions {
	flex-shrink: 0;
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

.sso-apps-wrap {
	display: flex;
	flex-direction: column;
	flex: 1 1 auto;
	min-height: 0;
	gap: 4px;
	padding-top: 4px;
	border-top: 1px dashed var(--el-border-color-lighter);
	margin-top: 2px;
}

.sso-apps-label {
	display: block;
	font-size: 13px;
	line-height: 1.35;
	flex-shrink: 0;
}

.sso-apps-scrollbar {
	flex: 1 1 auto;
	min-height: 0;
	height: auto;
	width: 100%;
	align-self: stretch;
}

.sso-apps-scrollbar :deep(.el-scrollbar__wrap) {
	max-height: 100%;
	overflow-x: hidden;
}

.sso-apps-scrollbar :deep(.el-scrollbar__view) {
	min-height: min-content;
}

.sso-app-grid {
	list-style: none;
	margin: 0;
	padding: 0 2px 4px 0;
	display: grid;
	grid-template-columns: repeat(4, minmax(0, 1fr));
	gap: 10px;
}

.sso-app-grid li {
	margin: 0;
	padding: 0;
	min-width: 0;
	display: flex;
	justify-content: center;
	/* 浅色底与边框，支持深色主题略透明叠底 */
	--sso-tile-bg: rgba(144, 147, 153, 0.1);
	--sso-tile-border: rgba(144, 147, 153, 0.22);
	--sso-tile-hover-bg: rgba(144, 147, 153, 0.16);
	--sso-icon-bg: rgba(255, 255, 255, 0.55);
	--sso-icon-color: var(--el-color-primary);

	&:nth-child(8n + 1) {
		--sso-tile-bg: rgba(64, 158, 255, 0.13);
		--sso-tile-border: rgba(64, 158, 255, 0.28);
		--sso-tile-hover-bg: rgba(64, 158, 255, 0.22);
		--sso-icon-color: var(--el-color-primary);
	}
	&:nth-child(8n + 2) {
		--sso-tile-bg: rgba(103, 194, 58, 0.13);
		--sso-tile-border: rgba(103, 194, 58, 0.28);
		--sso-tile-hover-bg: rgba(103, 194, 58, 0.22);
		--sso-icon-color: var(--el-color-success);
	}
	&:nth-child(8n + 3) {
		--sso-tile-bg: rgba(230, 162, 60, 0.14);
		--sso-tile-border: rgba(230, 162, 60, 0.3);
		--sso-tile-hover-bg: rgba(230, 162, 60, 0.24);
		--sso-icon-color: var(--el-color-warning);
	}
	&:nth-child(8n + 4) {
		--sso-tile-bg: rgba(245, 108, 108, 0.12);
		--sso-tile-border: rgba(245, 108, 108, 0.26);
		--sso-tile-hover-bg: rgba(245, 108, 108, 0.2);
		--sso-icon-color: var(--el-color-danger);
	}
	&:nth-child(8n + 5) {
		--sso-tile-bg: rgba(144, 147, 153, 0.12);
		--sso-tile-border: rgba(144, 147, 153, 0.26);
		--sso-tile-hover-bg: rgba(144, 147, 153, 0.18);
		--sso-icon-color: var(--el-color-info);
	}
	&:nth-child(8n + 6) {
		--sso-tile-bg: rgba(121, 187, 255, 0.14);
		--sso-tile-border: rgba(83, 155, 245, 0.28);
		--sso-tile-hover-bg: rgba(121, 187, 255, 0.24);
		--sso-icon-color: #409eff;
	}
	&:nth-child(8n + 7) {
		--sso-tile-bg: rgba(132, 211, 186, 0.14);
		--sso-tile-border: rgba(82, 183, 152, 0.28);
		--sso-tile-hover-bg: rgba(132, 211, 186, 0.24);
		--sso-icon-color: var(--el-color-success);
	}
	&:nth-child(8n + 8) {
		--sso-tile-bg: rgba(194, 164, 252, 0.14);
		--sso-tile-border: rgba(159, 122, 234, 0.28);
		--sso-tile-hover-bg: rgba(194, 164, 252, 0.26);
		--sso-icon-color: #8b5cf6;
	}
}

.sso-app-tile {
	display: flex;
	flex-direction: column;
	align-items: center;
	justify-content: center;
	gap: 6px;
	width: 100%;
	max-width: 102px;
	height: 102px;
	box-sizing: border-box;
	padding: 10px 6px;
	border-radius: 12px;
	background: var(--sso-tile-bg);
	border: 1px solid var(--sso-tile-border);
	text-decoration: none;
	color: var(--el-text-color-primary);
	transition: border-color 0.2s ease, background 0.2s ease, box-shadow 0.2s ease;
	cursor: pointer;

	&:hover {
		border-color: var(--sso-tile-border);
		background: var(--sso-tile-hover-bg);
		box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
	}

	&:focus-visible {
		outline: 2px solid var(--el-color-primary);
		outline-offset: 2px;
	}
}

.sso-app-tile-icon {
	display: flex;
	align-items: center;
	justify-content: center;
	width: 34px;
	height: 34px;
	border-radius: 8px;
	background: var(--sso-icon-bg);
	color: var(--sso-icon-color);
	flex-shrink: 0;

	.el-icon {
		font-size: 18px;
	}
}

.sso-app-tile-name {
	font-size: 12px;
	font-weight: 500;
	line-height: 1.2;
	text-align: center;
	display: -webkit-box;
	line-clamp: 3;
	-webkit-line-clamp: 3;
	-webkit-box-orient: vertical;
	overflow: hidden;
	word-break: break-all;
}

@media (max-width: 900px) {
	.sso-app-grid {
		grid-template-columns: repeat(3, minmax(0, 1fr));
	}
}

.notice-card-body {
	--notice-row-h: 72px;
	--notice-list-8-h: calc(8 * var(--notice-row-h));
	flex: 0 0 auto;
	position: relative;
	display: flex;
	flex-direction: column;
	width: 100%;
}

.notice-home-tabs {
	flex: 0 0 auto;
	width: 100%;
	/* Element Plus 2.x top tabs：DOM 为 content → header，靠 column-reverse 把标签栏置顶；勿用 column 覆盖 */
	flex-direction: column-reverse;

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
	align-items: flex-start;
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

.notice-item-tags {
	display: flex;
	flex-direction: column;
	gap: 4px;
	flex-shrink: 0;
}

.notice-type-tag {
	flex-shrink: 0;
	margin-top: 2px;
}

.notice-item-tags .notice-type-tag {
	margin-top: 0;
}

.notice-item-tags .notice-type-tag:first-child {
	margin-top: 2px;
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

.notice-meta {
	display: flex;
	flex-direction: column;
	gap: 2px;
	margin-top: 2px;
}

.notice-meta-line {
	display: flex;
	align-items: baseline;
	gap: 4px;
	font-size: 11px;
	line-height: 1.35;
	min-width: 0;
}

.notice-meta-label {
	flex-shrink: 0;
	color: var(--el-text-color-placeholder);
}

.notice-meta-value {
	color: var(--el-text-color-secondary);
	min-width: 0;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}

/* ---------- 工具软件 + 日常贴士（圆角区块隔断） ---------- */
.tool-daily-home-body {
	flex: 1;
	min-height: 0;
	display: flex;
	flex-direction: column;
	gap: 10px;
}

.home-split-panel {
	flex: 1;
	min-height: 0;
	display: flex;
	flex-direction: column;
	overflow: hidden;
	padding: 10px;
	border-radius: 10px;
	box-sizing: border-box;
	box-shadow: 0 1px 4px rgba(15, 23, 42, 0.06);
}

.home-split-panel--tool {
	background: linear-gradient(
		165deg,
		var(--el-color-primary-light-9) 0%,
		var(--el-bg-color) 55%
	);
	border: 1px solid var(--el-color-primary-light-7);
}

.home-split-panel--tips {
	background: linear-gradient(165deg, var(--el-fill-color-light) 0%, var(--el-bg-color) 55%);
	border: 1px solid var(--el-border-color-lighter);
}

.home-section-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 6px;
	flex-shrink: 0;
	margin-bottom: 6px;
}

.home-section-title {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	font-size: 13px;
	font-weight: 600;
	color: var(--el-text-color-primary);
	line-height: 1.3;
}

.daily-tips-demo-tag {
	margin-left: 2px;
	font-weight: 400;
}

.tool-sw-home-pane,
.daily-tips-home-pane {
	--home-split-row-h: 44px;
	flex: 1;
	min-height: 0;
	display: flex;
	flex-direction: column;
	position: relative;
}

.tool-sw-home-scroll,
.daily-tips-home-scroll {
	flex: 1;
	min-height: 0;
	height: 100%;
}

.tool-sw-home-scroll :deep(.el-scrollbar__wrap),
.daily-tips-home-scroll :deep(.el-scrollbar__wrap) {
	height: 100%;
	max-height: none;
}

.tool-sw-home-scroll :deep(.el-scrollbar__view),
.daily-tips-home-scroll :deep(.el-scrollbar__view) {
	min-height: 100%;
	display: flex;
	flex-direction: column;
}

.tool-sw-home-list,
.daily-tips-demo-list {
	list-style: none;
	margin: 0;
	padding: 0;
	flex: 1;
	min-height: 100%;
	box-sizing: border-box;
	display: flex;
	flex-direction: column;
	gap: 6px;
}

.tool-sw-home-item {
	display: flex;
	flex-direction: row;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	flex: 1 0 auto;
	min-height: var(--home-split-row-h);
	box-sizing: border-box;
	padding: 8px 10px;
	border-radius: 8px;
	background: var(--el-bg-color);
	border: 1px solid var(--el-border-color-extra-light);
	transition:
		background 0.2s ease,
		border-color 0.2s ease,
		box-shadow 0.2s ease;

	&:hover {
		background: var(--el-color-primary-light-9);
		border-color: var(--el-color-primary-light-5);
		box-shadow: 0 2px 8px rgba(64, 158, 255, 0.12);
	}
}

.daily-tips-demo-item {
	display: flex;
	flex-direction: column;
	gap: 2px;
	flex: 1 0 auto;
	min-height: var(--home-split-row-h);
	box-sizing: border-box;
	padding: 8px 10px;
	border-radius: 8px;
	background: var(--el-bg-color);
	border: 1px solid var(--el-border-color-extra-light);
	transition:
		background 0.2s ease,
		border-color 0.2s ease;

	&:hover {
		background: var(--el-fill-color-light);
		border-color: var(--el-border-color);
	}
}

.daily-tips-demo-title {
	font-size: 12px;
	font-weight: 600;
	color: var(--el-text-color-primary);
	line-height: 1.35;
}

.daily-tips-demo-text {
	font-size: 11px;
	color: var(--el-text-color-secondary);
	line-height: 1.4;
	display: -webkit-box;
	-webkit-line-clamp: 2;
	line-clamp: 2;
	-webkit-box-orient: vertical;
	overflow: hidden;
	word-break: break-all;
}

.daily-tips-demo-hint {
	flex-shrink: 0;
	margin: 6px 0 0;
	padding: 0 2px;
	line-height: 1.4;
}

.tool-sw-home-main {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
	flex: 1;
}

.tool-sw-home-name {
	font-size: 12px;
	color: var(--el-text-color-primary);
	line-height: 1.35;
	overflow: hidden;
	text-overflow: ellipsis;
	display: -webkit-box;
	-webkit-line-clamp: 2;
	line-clamp: 2;
	-webkit-box-orient: vertical;
	word-break: break-all;
}

.tool-sw-home-meta {
	font-size: 11px;
	color: var(--el-text-color-secondary);
	line-height: 1.3;
}

.tool-sw-home-empty {
	flex: 1;
	min-height: 100%;
	display: flex;
	align-items: center;
	justify-content: center;
	padding: 8px 0;
	box-sizing: border-box;
}

/* ---------- 党委（封面轮播，样式与资讯快报一致，主题色微调） ---------- */
.title-icon--party {
	color: var(--el-color-danger);
}

.party-cover-slide-placeholder {
	background: linear-gradient(
		145deg,
		var(--el-color-danger-light-5) 0%,
		var(--el-color-danger-light-7) 45%,
		var(--el-fill-color-dark) 100%
	);
}

.party-cover-slide-cap {
	background: linear-gradient(
		180deg,
		var(--el-color-danger-light-9) 0%,
		var(--el-fill-color-blank) 38%,
		var(--el-bg-color) 100%
	);
	border-top-color: var(--el-color-danger-light-7);
}

/* ---------- 内部宣传栏（单屏全幅封面 + 左右切换，悬停暂停自动播） ---------- */
.bulletin-column-card :deep(.el-card__body) {
	flex: 1;
	display: flex;
	flex-direction: column;
	min-height: 0;
	padding: 8px;
}

.bulletin-card-body {
	flex: 1;
	min-height: 0;
	display: flex;
	flex-direction: column;
	gap: 0;
	position: relative;
}

.bulletin-cover-marquee-outer {
	position: relative;
	flex: 1;
	min-height: 100px;
	overflow: hidden;
	border-radius: 10px;
	background: var(--el-fill-color-blank);
	border: 1px solid var(--el-border-color-lighter);
}

.bulletin-cover-viewport {
	position: absolute;
	inset: 0;
	overflow: hidden;
}

.bulletin-cover-nav {
	position: absolute;
	top: 50%;
	z-index: 4;
	transform: translateY(-50%);
	opacity: 0.92;
	box-shadow: 0 2px 10px rgba(0, 0, 0, 0.18);
}

.bulletin-cover-nav--prev {
	left: 8px;
}

.bulletin-cover-nav--next {
	right: 8px;
}

.bulletin-cover-marquee-track {
	display: flex;
	flex-direction: row;
	flex-wrap: nowrap;
	width: max-content;
	height: 100%;
	align-items: stretch;
	align-self: stretch;
	will-change: transform;
}

.bulletin-cover-marquee-segment {
	display: flex;
	flex-direction: row;
	flex-wrap: nowrap;
	align-items: stretch;
	height: 100%;
	gap: 0;
	padding: 0;
	margin: 0;
	list-style: none;
	flex-shrink: 0;
	box-sizing: border-box;
}

.bulletin-cover-slide {
	position: relative;
	display: flex;
	flex-direction: column;
	flex-shrink: 0;
	box-sizing: border-box;
	min-width: 0;
	height: 100%;
	border-radius: 0;
	overflow: hidden;
	cursor: pointer;
	box-shadow: none;
	border: none;
	transition: opacity 0.2s ease;

	&:hover {
		opacity: 0.97;
	}

	&:focus-visible {
		outline: 2px solid var(--el-color-primary);
		outline-offset: -2px;
		z-index: 1;
	}
}

.bulletin-cover-slide-media {
	position: relative;
	flex: 1;
	min-height: 0;
	display: flex;
	align-items: center;
	justify-content: center;
	/* 留白区：浅底微渐变，避免整块死灰 */
	background: radial-gradient(ellipse 120% 100% at 50% 20%, var(--el-fill-color-lighter) 0%, var(--el-fill-color-blank) 52%, var(--el-bg-color-page) 100%);
}

.bulletin-cover-slide-img {
	width: 100%;
	height: 100%;
	display: flex;
	align-items: center;
	justify-content: center;
}

.bulletin-cover-slide-img :deep(.el-image__wrapper) {
	width: 100% !important;
	height: 100% !important;
	display: flex !important;
	align-items: center;
	justify-content: center;
}

.bulletin-cover-slide-img :deep(.el-image__inner) {
	width: 100% !important;
	height: 100% !important;
	object-fit: cover;
	object-position: center;
}

.bulletin-cover-slide-placeholder {
	width: 100%;
	height: 100%;
	background: linear-gradient(
		145deg,
		var(--el-color-primary-light-5) 0%,
		var(--el-color-primary-light-7) 45%,
		var(--el-fill-color-dark) 100%
	);
}

.bulletin-cover-slide-cat {
	position: absolute;
	top: 6px;
	left: 6px;
	z-index: 1;
	max-width: calc(100% - 12px);
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}

.bulletin-cover-slide-cap {
	position: relative;
	flex-shrink: 0;
	z-index: 1;
	padding: 8px 10px 9px;
	/* 底栏：浅底 + 极淡主色条，与页面卡片风格统一 */
	background: linear-gradient(
		180deg,
		var(--el-color-primary-light-9) 0%,
		var(--el-fill-color-blank) 38%,
		var(--el-bg-color) 100%
	);
	border-top: 1px solid var(--el-color-primary-light-7);
	box-shadow: 0 -1px 0 rgba(0, 0, 0, 0.04);
	display: flex;
	flex-direction: column;
	gap: 2px;
	pointer-events: none;
}

.bulletin-cover-slide-title {
	font-size: 12px;
	font-weight: 600;
	color: var(--el-text-color-primary);
	line-height: 1.25;
	display: -webkit-box;
	line-clamp: 1;
	-webkit-line-clamp: 1;
	-webkit-box-orient: vertical;
	overflow: hidden;
	word-break: break-all;
}

.bulletin-cover-slide-sum {
	font-size: 11px;
	line-height: 1.35;
	color: var(--el-text-color-secondary);
	display: -webkit-box;
	line-clamp: 2;
	-webkit-line-clamp: 2;
	-webkit-box-orient: vertical;
	overflow: hidden;
	word-break: break-word;
}

.bulletin-empty {
	flex: 1;
	min-height: 0;
	display: flex;
	flex-direction: column;
	align-items: center;
	justify-content: center;
	gap: 4px;
	padding: 12px;
	border-radius: 8px;
	background: var(--el-fill-color-blank);
	border: 1px dashed var(--el-border-color);
}

@media (max-width: 900px) {
	.home-columns-grid {
		grid-template-columns: repeat(2, minmax(0, 1fr));
		min-height: auto;
	}

	.home-col-stack--middle {
		grid-column: 1 / -1;
		grid-template-rows: minmax(220px, 1fr) minmax(220px, 1fr);
		min-height: min(70vh, 520px);
	}

	.home-columns-grid,
	.home-col-stack--side,
	.home-col-stack--middle {
		height: auto;
		min-height: auto;
	}

	.home-col-stack--side > .column-card {
		flex: 0 0 auto;
		min-height: min(200px, 28vh);
	}

	/* 通知栏保持单行布局，保证 8 行固定高度 */
	.notice-card-body .notice-item {
		flex-direction: row;
	}
}

@media (max-width: 560px) {
	.home-columns-grid {
		grid-template-columns: 1fr;
	}

	.home-col-stack--middle {
		grid-column: auto;
		min-height: auto;
	}
}
</style>
