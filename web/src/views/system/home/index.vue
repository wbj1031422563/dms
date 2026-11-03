<template>
<div class="home-container">
		<div class="home-columns-grid">
			<div class="home-col-stack home-col-stack--side">
						<!-- 左1 个人信息 -->
			<el-card class="column-card home-grid-profile home-embed-home-card" shadow="hover">
				<div class="profile-card-body">
					<div class="profile-avatar">
						<img v-if="userInfos.avatar" :src="userInfos.avatar" alt="" />
						<img v-else src="/@/assets/img/默认头像.png" alt="" class="profile-avatar-default" />
					</div>
					<div class="profile-name">{{ userInfos.name || userInfos.username || '—' }}</div>
					<div class="profile-dept">{{ userInfos.dept_info?.dept_name || '—' }}</div>
					<el-button type="primary" class="profile-btn" @click="goPersonalCenter">个人中心</el-button>
				</div>
			</el-card>
    		<!-- 左2 单点登录 -->

        <el-card class="column-card home-grid-bi home-embed-home-card" shadow="hover">
    			<template #header>
    				<div class="card-header card-header--split">
    					<span class="card-title">
    						<el-icon class="title-icon"><DataAnalysis /></el-icon>
    						智析看板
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
									<img v-if="row.icon_image" :src="iconImageSrc(row.icon_image)" class="sso-app-tile-custom-icon" alt="" />
									<el-icon v-else><component :is="row.icon || 'DataAnalysis'" /></el-icon>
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
    				<div class="sso-apps-wrap">
    					<el-scrollbar class="sso-apps-scrollbar">
    						<div v-for="group in ssoAppGroups" :key="group.key" class="sso-group">
    							<div v-if="showSsoGroupLabel" class="sso-group-name">{{ group.label }}</div>
    							<ul class="sso-app-grid" :aria-label="group.label">
    								<li v-for="app in group.apps" :key="app.id">
    									<a
    										v-if="app.release_state !== 'building'"
    										:href="ssoAppHref(app)"
    										class="sso-app-tile"
    										target="_blank"
    										rel="noopener noreferrer"
    										:title="ssoAppTitle(app)"
    										:style="{ '--tile-accent': app.color || '#409EFF' }"
    									>
    										<span class="sso-app-tile-icon" aria-hidden="true">
    											<img v-if="app.icon_image" :src="iconImageSrc(app.icon_image)" class="sso-app-tile-custom-icon" alt="" />
    											<el-icon v-else><component :is="app.icon || 'Link'" /></el-icon>
    										</span>
    										<span class="sso-app-tile-name">{{ app.name }}</span>
    										<span class="sso-app-tile-badge" aria-hidden="true">
    											<el-icon><TopRight /></el-icon>
    										</span>
    									</a>
    									<span
    										v-else
    										class="sso-app-tile sso-app-tile--building"
    										:title="app.name + '（建设中）'"
    										:style="{ '--tile-accent': app.color || '#409EFF' }"
    									>
    										<span class="sso-app-tile-icon" aria-hidden="true">
    											<img v-if="app.icon_image" :src="iconImageSrc(app.icon_image)" class="sso-app-tile-custom-icon" alt="" />
    											<el-icon v-else><component :is="app.icon || 'Link'" /></el-icon>
    										</span>
    										<span class="sso-app-tile-name">{{ app.name }}</span>
    										<span class="sso-app-tile-state">建设中</span>
    									</span>
    								</li>
    							</ul>
    						</div>
    					</el-scrollbar>
    				</div>
    			</div>
    		</el-scrollbar>
    	</el-card>

    	<!-- 左3 工具软件 -->

    		<!-- <el-card class="column-card tool-sw-home-card home-grid-tool" shadow="hover">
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
    		</el-card> -->
    		</div>

    		<div class="home-col-stack home-col-stack--middle">
    		<!-- 中1 党委 -->
    		<el-card class="column-card bulletin-column-card party-column-card home-grid-party" shadow="hover">
    			<template #header>
    				<div class="card-header card-header--split">
    					<span class="card-title">
    						<el-icon class="title-icon title-icon--party"><Reading /></el-icon>
    						党建园地
    					</span>
    					<div class="header-actions">
    						<el-button text type="primary" size="small" @click="goPartyBulletinMore">更多</el-button>
    					</div>
    				</div>
    			</template>
    			<div class="bulletin-card-body" v-if="showPartyCarousel" v-loading="partyBulletinHomeLoading">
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
    										<div v-else class="bulletin-cover-slide-placeholder party-cover-slide-placeholder"></div>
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
    										<div v-else class="bulletin-cover-slide-placeholder party-cover-slide-placeholder"></div>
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
    			<!-- 列表模式 -->
    			<div v-else class="bulletin-list-body" v-loading="partyBulletinHomeLoading">
    				<el-scrollbar v-if="partyBulletinHomeRows.length" class="bulletin-list-scroll">
    					<ul class="bulletin-compact-list">
    						<li v-for="(row, idx) in partyBulletinHomeRows" :key="'pcl-' + (row.id ?? idx)" class="bulletin-compact-item" role="button" tabindex="0" :title="row.summary || row.title" @click="openPartyDetail(row)" @keyup.enter="openPartyDetail(row)">
    							<div class="bulletin-compact-thumb-wrap" @mouseenter="hoverPreview.row = row; hoverPreview.visible = true" @mouseleave="hoverPreview.visible = false">
    								<el-image v-if="row.cover" :src="partyCoverSrc(row)" fit="cover" class="bulletin-compact-thumb" />
    								<div v-else class="bulletin-compact-thumb bulletin-compact-thumb--empty"></div>
    							</div>
    							<div class="bulletin-compact-main">
    								<span class="bulletin-compact-title">{{ row.title }}</span>
    								<span v-if="partyListMeta(row)" class="bulletin-compact-meta">{{ partyListMeta(row) }}</span>
    							</div>
    							<el-icon class="bulletin-compact-arrow"><ArrowRight /></el-icon>
    						</li>
    					</ul>
    				</el-scrollbar>
    				<div v-else-if="!partyBulletinHomeLoading" class="bulletin-empty bulletin-empty--compact">
    					<el-text type="info" size="small">暂无党委宣传内容</el-text>
    					<el-button text type="primary" size="small" @click="goPartyBulletinMore">查看更多</el-button>
    				</div>
    			</div>
    		</el-card>

    		<!-- 中2 资讯快报（条目列表，党委信息保留封面轮播） -->
    		<el-card class="column-card bulletin-column-card bulletin-column-card--compact home-grid-bulletin" shadow="hover">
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
    			<!-- 轮播模式 -->
    			<div v-if="showBulletinCarousel" class="bulletin-card-body" v-loading="bulletinHomeLoading">
    				<div v-if="bulletinHomeRows.length" ref="bulletinMarqueeOuterRef" class="bulletin-cover-marquee-outer" @mouseenter="bulletinMarqueePaused = true" @mouseleave="bulletinMarqueePaused = false">
    					<template v-if="bulletinHomeRows.length > 1">
    						<el-button class="bulletin-cover-nav bulletin-cover-nav--prev" circle type="primary" aria-label="上一张" @click.stop="bulletinMarqueePrev"><el-icon><ArrowLeft /></el-icon></el-button>
    						<el-button class="bulletin-cover-nav bulletin-cover-nav--next" circle type="primary" aria-label="下一张" @click.stop="bulletinMarqueeNext"><el-icon><ArrowRight /></el-icon></el-button>
    					</template>
    					<div class="bulletin-cover-viewport">
    						<div ref="bulletinMarqueeTrackRef" class="bulletin-cover-marquee-track" :style="bulletinMarqueeTrackStyle">
    							<ul class="bulletin-cover-marquee-segment">
    								<li v-for="(row, idx) in bulletinHomeRows" :key="'bc1-' + (row.id ?? idx)" class="bulletin-cover-slide" :style="bulletinSlideItemStyle" role="button" tabindex="0" :title="row.summary || row.title" @click="openBulletinDetail(row)" @keyup.enter="openBulletinDetail(row)">
    									<div class="bulletin-cover-slide-media">
    										<el-image v-if="row.cover" :src="bulletinCoverSrc(row)" fit="cover" class="bulletin-cover-slide-img" />
    										<div v-else class="bulletin-cover-slide-placeholder"></div>
    										<el-tag v-if="row.category_name" type="warning" size="small" effect="dark" class="bulletin-cover-slide-cat">{{ row.category_name }}</el-tag>
    									</div>
    									<div class="bulletin-cover-slide-cap">
    										<span class="bulletin-cover-slide-title">{{ row.title }}</span>
    										<span v-if="row.summary" class="bulletin-cover-slide-sum">{{ row.summary }}</span>
    									</div>
    								</li>
    							</ul>
    							<ul v-if="bulletinHomeRows.length > 1" class="bulletin-cover-marquee-segment" aria-hidden="true">
    								<li v-for="(row, idx) in bulletinHomeRows" :key="'bc2-' + (row.id ?? idx)" class="bulletin-cover-slide" :style="bulletinSlideItemStyle" role="button" tabindex="-1" :title="row.summary || row.title" @click="openBulletinDetail(row)">
    									<div class="bulletin-cover-slide-media">
    										<el-image v-if="row.cover" :src="bulletinCoverSrc(row)" fit="cover" class="bulletin-cover-slide-img" />
    										<div v-else class="bulletin-cover-slide-placeholder"></div>
    										<el-tag v-if="row.category_name" type="warning" size="small" effect="dark" class="bulletin-cover-slide-cat">{{ row.category_name }}</el-tag>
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
    			<!-- 列表模式 -->
    			<div v-else class="bulletin-list-body" v-loading="bulletinHomeLoading">
    				<el-scrollbar v-if="bulletinHomeListPreview.length" class="bulletin-list-scroll">
    					<ul class="bulletin-compact-list">
    						<li v-for="(row, idx) in bulletinHomeListPreview" :key="'bl-' + (row.id ?? idx)" class="bulletin-compact-item" role="button" tabindex="0" :title="row.summary || row.title" @click="openBulletinDetail(row)" @keyup.enter="openBulletinDetail(row)">
    							<div class="bulletin-compact-thumb-wrap" @mouseenter="hoverPreview.row = row; hoverPreview.visible = true" @mouseleave="hoverPreview.visible = false">
    								<el-image v-if="row.cover" :src="bulletinCoverSrc(row)" fit="cover" class="bulletin-compact-thumb" />
    								<div v-else class="bulletin-compact-thumb bulletin-compact-thumb--empty"></div>
    							</div>
    							<div class="bulletin-compact-main">
    								<span class="bulletin-compact-title">{{ row.title }}</span>
    								<span v-if="bulletinCompactMeta(row)" class="bulletin-compact-meta">{{ bulletinCompactMeta(row) }}</span>
    							</div>
    							<el-icon class="bulletin-compact-arrow"><ArrowRight /></el-icon>
    						</li>
    					</ul>
    				</el-scrollbar>
    				<div v-else-if="!bulletinHomeLoading" class="bulletin-empty bulletin-empty--compact">
    					<el-text type="info" size="small">暂无展示中的宣传内容</el-text>
    					<el-button text type="primary" size="small" @click="goPath(bulletinPublicPath)">进入宣传栏</el-button>
    				</div>
    			</div>
    		</el-card>

    	<!-- 悬浮预览浮层 -->
    	<div v-show="hoverPreview.visible && hoverPreview.row?.cover" class="cover-hover-preview" @mouseenter="hoverPreview.visible = true" @mouseleave="hoverPreview.visible = false">
    		<el-image :src="bulletinCoverSrc(hoverPreview.row) || partyCoverSrc(hoverPreview.row)" fit="contain" class="cover-hover-preview-img" />
    		<span v-if="hoverPreview.row?.title" class="cover-hover-preview-title">{{ hoverPreview.row.title }}</span>
    	</div>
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
    				<div class="card-header card-header--split">
    					<span class="card-title">
    						<el-icon class="title-icon"><Sunny /></el-icon>
    						日常贴士
    					</span>
    					<div class="header-actions">
    						<el-button text type="primary" size="small" @click="goDailyTipsMore">查看全部</el-button>
    					</div>
    				</div>
    			</template>
    		<!-- 我的值班 -->
		<div v-if="dutyUpcoming && dutyUpcoming.duty_date" class="duty-banner" @click="openMyDutyDialog">
			<div class="duty-banner-left">
				<el-icon :size="18"><Calendar /></el-icon>
				<span class="duty-banner-label">下次值班</span>
				<strong>{{ dutyUpcoming.duty_date }}</strong>
				<el-tag size="small" type="primary" style="margin-left:4px">{{ dutyUpcoming.duty_type_label || dutyUpcoming.duty_type }}</el-tag>
			</div>
			<el-button text type="primary" size="small">我的排班</el-button>
		</div>
			<!-- 我的排班弹窗 -->
	<el-dialog v-model="myDutyVisible" title="我的值班排班" width="480px">
		<div v-if="myDutyList.length" class="my-duty-list">
			<div v-for="s in myDutyList" :key="s.id" class="my-duty-item">
				<div class="my-duty-date">{{ s.duty_date }}</div>
				<div class="my-duty-info">
					<el-tag size="small" :type="s.duty_type === 'holiday' ? 'warning' : 'primary'">{{ s.duty_type_label || s.duty_type }}</el-tag>
					<el-tag size="small" type="info">{{ s.time_slot_label || s.time_slot }}</el-tag>
					<span v-if="s.remark" class="my-duty-remark">{{ s.remark }}</span>
				</div>
			</div>
		</div>
		<el-empty v-else description="暂无未来值班安排" />
		<template #footer>
			<el-button text type="primary" @click="goDutySchedule">查看完整排班日历</el-button>
			<el-button @click="myDutyVisible = false">关闭</el-button>
		</template>
	</el-dialog>

<div class="daily-tips-home-pane" v-loading="dailyTipsHomeLoading">
    			<el-scrollbar v-if="dailyTipsHomeRows.length" class="daily-tips-home-scroll">
    			<div class="tip-grid-wrap">
    				<div class="tip-grid">
    					<article
    						v-for="row in dailyTipsHomeRows"
    						:key="row.id"
    						class="tip-card"
    						:class="{ 'tip-card--important': row.importance === 'important' }"
    						:style="{ '--tip-accent': row.category_color || '#409EFF' }"
    						role="button"
    						tabindex="0"
    						@click="openDailyTipDetail(row)"
    						@keyup.enter="openDailyTipDetail(row)"
    					>
    						<header class="tip-card__header">
    							<div class="tip-card__tags">
    								<span class="tip-card__category">{{ row.category_name || '贴士' }}</span>
    								<el-tag v-if="row.importance === 'important'" size="small" type="danger" effect="dark" round>重要</el-tag>
    							<span v-if="row.publish_start || row.create_datetime" class="tip-card__time">{{ (row.publish_start || row.create_datetime || "").slice(0, 10) }}</span>
    								<span class="tip-card__link">详情 <el-icon><ArrowRight /></el-icon></span>
    							</div>
    						</header>
    						<h3 class="tip-card__title">{{ row.title }}</h3>
    						<p v-if="row.summary" class="tip-card__summary">{{ row.summary }}</p>
    						<p v-else class="tip-card__summary tip-card__summary--empty">点击查看详情</p>
    					</article>
    				</div>
    			</div>
    			</el-scrollbar>
    			<div v-else-if="!dailyTipsHomeLoading" class="home-tile-empty">
    				<el-text type="info" size="small">暂无今日贴士</el-text>
    			</div>
    		</div>

</el-card>

    		<!-- 右3 BI报表 -->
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
    								<div class="tool-sw-home-title-row">
    									<el-icon class="tool-sw-home-file-icon"><Files /></el-icon>
    									<span class="tool-sw-home-name" :title="row.name">{{ row.name || '—' }}</span>
    								</div>
    								<span v-if="row.version" class="tool-sw-home-meta">版本 {{ row.version }}</span>
    							</div>
    							<el-button
    								type="primary"
    								size="small"
    								round
    								class="tool-sw-home-dl-btn"
    								:disabled="!toolRowDownloadable(row)"
    								@click.stop="onToolSoftwareDownload(row)"
    							>
    								<el-icon style="margin-right:3px"><Download /></el-icon>下载
    							</el-button>
    						</li>
    					</ul>
    					<div v-else-if="!toolSoftwareHomeLoading" class="tool-sw-home-empty">
    						<el-icon class="tool-sw-home-empty-icon"><Download /></el-icon>
    						<el-text type="info" size="small">暂无可下载的工具软件</el-text>
    					</div>
    				</el-scrollbar>
    			</div>
    		</el-card>





    		<!-- <el-card class="column-card column-card--sso home-grid-sso" shadow="hover">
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
    				<div class="sso-apps-wrap">
    					<el-scrollbar class="sso-apps-scrollbar">
    						<div v-for="group in ssoAppGroups" :key="group.key" class="sso-group">
    							<div v-if="showSsoGroupLabel" class="sso-group-name">{{ group.label }}</div>
    							<ul class="sso-app-grid" :aria-label="group.label">
    								<li v-for="app in group.apps" :key="app.id">
    									<a
    										v-if="app.release_state !== 'building'"
    										:href="ssoAppHref(app)"
    										class="sso-app-tile"
    										target="_blank"
    										rel="noopener noreferrer"
    										:title="ssoAppTitle(app)"
    										:style="{ '--tile-accent': app.color || '#409EFF' }"
    									>
    										<span class="sso-app-tile-icon" aria-hidden="true">
    											<img v-if="app.icon_image" :src="iconImageSrc(app.icon_image)" class="sso-app-tile-custom-icon" alt="" />
    											<el-icon v-else><component :is="app.icon || 'Link'" /></el-icon>
    										</span>
    										<span class="sso-app-tile-name">{{ app.name }}</span>
    										<span class="sso-app-tile-badge" aria-hidden="true">
    											<el-icon><TopRight /></el-icon>
    										</span>
    									</a>
    									<span
    										v-else
    										class="sso-app-tile sso-app-tile--building"
    										:title="app.name + '（建设中）'"
    										:style="{ '--tile-accent': app.color || '#409EFF' }"
    									>
    										<span class="sso-app-tile-icon" aria-hidden="true">
    											<img v-if="app.icon_image" :src="iconImageSrc(app.icon_image)" class="sso-app-tile-custom-icon" alt="" />
    											<el-icon v-else><component :is="app.icon || 'Link'" /></el-icon>
    										</span>
    										<span class="sso-app-tile-name">{{ app.name }}</span>
    										<span class="sso-app-tile-state">建设中</span>
    									</span>
    								</li>
    							</ul>
    						</div>
    					</el-scrollbar>
    				</div>
    			</div>
    		</el-scrollbar>
    	</el-card> -->


            <!-- <el-card class="column-card home-grid-bi home-embed-home-card" shadow="hover">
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
    		</el-card> -->
    		</div>

    	</div>
    </div>

</template>

<script lang="ts">
import { toRefs, reactive, defineComponent, ref, computed, watch, nextTick, onMounted, onActivated, onBeforeUnmount } from 'vue';
import { storeToRefs } from 'pinia';
import { useUserInfo } from '/@/stores/userInfo';
import { useRoute, useRouter } from 'vue-router';
import type { RouteRecordName, RouteRecordNormalized } from 'vue-router';
import { ElMessage } from 'element-plus';
import {
	Key,
	Bell,
	Calendar,
	Download,
	Sunny,
	Flag,
	Reading,
	ArrowLeft,
	ArrowRight,
	Link,
	UserFilled,
	DataAnalysis,
	Collection,
	Platform,
	Monitor,
	Setting,
	User,
	Histogram,
	Postcard,
	Grid,
	TrendCharts,
	Files,
	Notebook,
	TopRight,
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
import { getBaseURL, getMediaURL } from '/@/utils/baseUrl';
import { GetList as toolSoftwareGetList, DownloadToolAllBundle } from '/@/views/tool_software/api';

import { GetAuthorizedList as getBiReportAuthorizedList } from '/@/views/bi_report/biReportViewer/api';
import { openBiReportEmbedInNewTab } from '/@/views/bi_report/routes';
import * as dailyTipsApi from '/@/views/daily_tips/api';
import * as dutyScheduleApi from '/@/views/daily_tips/duty_schedule/api';
import { getSsoAppLinksPublic } from '/@/views/sso_apps/api';
import {
	DAILY_TIPS_CENTER_PATH,
	DAILY_TIPS_CENTER_DETAIL_NAME,
	DUTY_SCHEDULE_PATH,
} from '/@/views/daily_tips/routes';

/** 首页通知栏每类固定条数与列表可视行数 */
const NOTICE_HOME_PREVIEW_LIMIT = 8;

/** 首页工具软件下载预览条数（列表区域随栏高滚动展示） */
const TOOL_SOFTWARE_HOME_LIMIT = 20;

/** 首页日常贴士条数 */
const DAILY_TIPS_HOME_LIMIT = 5;

/** 资讯快报首页列表预览条数 */
const BULLETIN_HOME_LIST_PREVIEW = 8;

/** 首页党委宣传预览条数（封面轮播使用） */
const PARTY_COMMITTEE_HOME_LIMIT = 50;

const HOME_CAROUSEL_THRESHOLD = 5;

/** 首页宣传跑马灯条数(与后端home接口一致量级) */
const BULLETIN_HOME_LIMIT = 50;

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

/** 首页封面轮播（党委信息等复用） */
function createHomeCoverMarquee(config: HomeCoverMarqueeConfig) {
	let dwellTimer: ReturnType<typeof setTimeout> | null = null;
	let transitionCleanup: (() => void) | null = null;
	let resizeObserver: ResizeObserver | null = null;
	let isAnimating = false;
	let pageHidden = false;
	const onVisibilityChange = () => {
		pageHidden = document.hidden;
		if (pageHidden) {
			clearDwell();
			clearTransition();
		} else if (config.getRows().length > 1 && !config.getPaused() && !config.getLoading()) {
			measureStep();
			scheduleDwell();
		}
	};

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

		isAnimating = true;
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
					requestAnimationFrame(() => {
						noTransition.value = false;
						isAnimating = false;
						scheduleDwell();
					});
				});
			} else {
				isAnimating = false;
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
				// 窗口变化后重排轮播计时，避免残留旧定时器导致卡顿
				clearDwell();
				clearTransition();
				if (config.getRows().length > 1 && !config.getPaused() && !config.getLoading() && !pageHidden) {
					scheduleDwell();
				}
			});
			resizeObserver.observe(el);
			document.addEventListener("visibilitychange", onVisibilityChange);
		});
	};

	const cleanup = () => {
		clearDwell();
		clearTransition();
		if (resizeObserver != null) {
			resizeObserver.disconnect();
			resizeObserver = null;
		}
		document.removeEventListener("visibilitychange", onVisibilityChange);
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

/** 单点登录卡片：从后端 API 动态获取（fallback 为空数组） */

export default defineComponent({
	name: 'home',
	components: {
		Key,
		Bell,
		Calendar,
		Download,
		Sunny,
		Flag,
		Reading,
		ArrowLeft,
		ArrowRight,
		Link,
		UserFilled,
		DataAnalysis,
		Collection,
		Platform,
		Monitor,
		Setting,
		User,
		Histogram,
		Postcard,
		Grid,
		TrendCharts,
		Files,
		Notebook,
		TopRight,
	},
	setup() {
		const router = useRouter();
		const route = useRoute();

		let bulletinPollTimer: ReturnType<typeof setInterval> | null = null;

			const { userInfos } = storeToRefs(useUserInfo());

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
			bulletinPublicPath: BULLETIN_PUBLIC_PATH,
			partyBulletinHomeRows: [] as any[],
			partyBulletinHomeLoading: false,
			partyMarqueePaused: false,
			bulletinMarqueePaused: false,
			aiAssistantHomeRows: [] as { id: number; name: string; iframe_url: string }[],
			aiAssistantHomeLoading: false,
			biReportHomeRows: [] as { id: number; name: string; iframe_url: string; icon?: string; icon_image?: string }[],
			biReportHomeLoading: false,
			dailyTipsHomeRows: [] as any[],
			dutyUpcoming: null as any,
			myDutyVisible: false,
			myDutyList: [] as any[],
			dailyTipsHomeLoading: false,
			dailyTipsCenterPath: DAILY_TIPS_CENTER_PATH,
			ssoAppLinks: [] as { name: string; url: string; icon: string; color: string }[],
		});

		const partyMarquee = createHomeCoverMarquee({
			getRows: () => state.partyBulletinHomeRows,
			getLoading: () => state.partyBulletinHomeLoading,
			getPaused: () => state.partyMarqueePaused,
		});

		const bulletinMarquee = createHomeCoverMarquee({
			getRows: () => state.bulletinHomeRows,
			getLoading: () => state.bulletinHomeLoading,
			getPaused: () => state.bulletinMarqueePaused,
		});
		// 修改轮播情况在这里
		// const showPartyCarousel = computed(() => state.partyBulletinHomeRows.length <= HOME_CAROUSEL_THRESHOLD);
		const showPartyCarousel = computed(() => true); // 党委信息始终轮播
		const showBulletinCarousel = computed(() => state.bulletinHomeRows.length <= HOME_CAROUSEL_THRESHOLD);

		const hoverPreview = reactive<{ row: any; visible: boolean }>({ row: null, visible: false });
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

		const openHomeEmbedItem = (row: { name?: string; iframe_url?: string }, label: string) => {
			const url = row?.iframe_url?.trim();
			if (!url) {
				ElMessage.warning(`「${row?.name || label}」暂无访问地址`);
				return;
			}
			window.open(url, '_blank', 'noopener,noreferrer');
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
			if (row?.id == null) {
				ElMessage.warning(`「${row?.name || '报表'}」暂无访问地址`);
				return;
			}
			openBiReportEmbedInNewTab(row.id);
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

		const fetchSsoAppLinks = async () => {
			try {
				const res: any = await getSsoAppLinksPublic();
				if (res?.code === 2000 && Array.isArray(res.data)) {
					state.ssoAppLinks = res.data;
				}
			} catch { /* 静默 */ }
		};

		const fetchDailyTipsHome = async () => {
			state.dailyTipsHomeLoading = true;
			try {
				const res: any = await dailyTipsApi.dailyTipsHome({ limit: DAILY_TIPS_HOME_LIMIT });
				state.dailyTipsHomeRows = Array.isArray(res?.data) ? res.data : [];
			} catch {
				state.dailyTipsHomeRows = [];
			} finally {
				state.dailyTipsHomeLoading = false;
			}
		};

		const goPersonalCenter = () => {
			router.push({ name: 'personal' as RouteRecordName }).catch(() => {});
		};

		const goDailyTipsMore = () => {
			goPath(state.dailyTipsCenterPath);
		};

		const openDailyTipDetail = (tip: any) => {
			if (tip?.id == null) return;
			router
				.push({
					name: DAILY_TIPS_CENTER_DETAIL_NAME,
					params: { tipId: String(tip.id) },
					query: { from: encodeURIComponent(route.fullPath) },
				})
				.catch(() => {});
		};

		const fetchMyDuty = async () => {
			try {
				const res: any = await dutyScheduleApi.getMySchedule();
				const data = res?.data ?? res;
				state.dutyUpcoming = data?.next_duty || null;
			} catch { state.dutyUpcoming = null; }
		};
		const openMyDutyDialog = async () => {
			state.myDutyVisible = true;
			try {
				const res: any = await dutyScheduleApi.getMySchedule();
				const data = res?.data ?? res;
				state.myDutyList = data?.upcoming || [];
			} catch { state.myDutyList = []; }
		};

		const goDutySchedule = () => {
			router.push(DUTY_SCHEDULE_PATH).catch(() => {});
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
			const u = ((row?.cover_url as string) || (row?.cover as string) || '').trim();
			if (!u) return '';
			return getMediaURL(u);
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
			const u = ((row?.cover_url as string) || (row?.cover as string) || '').trim();
			if (!u) return '';
			return getMediaURL(u);
		};

		const iconImageSrc = (url?: string) => {
			const u = (url || '').trim();
			if (!u) return '';
			return getMediaURL(u);
		};

		/**
		 * 出站 SSO 跳转地址。
		 *
		 * 出站免密由「IDP 域 Cookie」实现：跳转前先经过中转页 /sso-jump，用登录时
		 * 保存的票据把 SSO Cookie 刷新/种到 IAM 域，再进入目标系统 —— 由【目标系统
		 * 自己】调 getIDPToken 换票，本系统不拼接、不携带任何票据到目标地址。
		 * 机理详见 backend/sso_apps/views.py 的 iam_redirect 文档。
		 *
		 * iam_target_system_id 有值 = 该卡片启用 SSO 中转（在后台「SSO应用」管理中填写）。
		 */
		const ssoAppHref = (app: any) => {
			if (app?.release_state === 'building') return app?.url || '#';
			// 经 OA 的免密还不能对用户开放，oa 与普通链接都直接打开地址。
			if (app?.access_mode === 'iam' && app?.release_state === 'sso') {
				const target = encodeURIComponent(app?.url || '');
				const name = encodeURIComponent(app?.name || '目标系统');
				return `#/sso-jump?target=${target}&name=${name}`;
			}
			if (!app?.access_mode && app?.iam_target_system_id) {
				const target = encodeURIComponent(app?.url || '');
				const name = encodeURIComponent(app?.name || '目标系统');
				return `#/sso-jump?target=${target}&name=${name}`;
			}
			return app?.url || '#';
		};

		const ssoAppTitle = (app: any) => {
			if (app?.access_mode === 'iam' && app?.release_state === 'sso') return `${app.name}（竹云免密）`;
			if (app?.access_mode === 'oa') return `${app.name}（打开链接）`;
			return app?.name || '';
		};

		const SSO_GROUP_ORDER = ['project', 'test', 'data', 'quality', 'knowledge', 'office', 'other'];
		const ssoAppGroups = computed(() => {
			const buckets = new Map<string, any[]>();
			for (const app of state.ssoAppLinks) {
				const key = app.scene_group || 'other';
				if (!buckets.has(key)) buckets.set(key, []);
				buckets.get(key)!.push(app);
			}
			const keys = [
				...SSO_GROUP_ORDER.filter((key) => buckets.has(key)),
				...[...buckets.keys()].filter((key) => !SSO_GROUP_ORDER.includes(key)),
			];
			return keys.map((key) => ({
				key,
				label: buckets.get(key)?.[0]?.scene_group_label || '未分类',
				apps: buckets.get(key) || [],
			}));
		});
		const showSsoGroupLabel = computed(
			() => ssoAppGroups.value.length > 1 || (ssoAppGroups.value[0] && ssoAppGroups.value[0].key !== 'other')
		);

		onMounted(() => {
			loadIAMConfig();
			fetchInboxPreview();
			fetchBiReportHome();
			fetchBulletinHome();
			fetchPartyBulletinHome();
			fetchToolSoftwareHome();
			fetchDailyTipsHome();
			fetchMyDuty();
			fetchSsoAppLinks();
			bulletinPollTimer = setInterval(() => {
				fetchBulletinHome();
				fetchPartyBulletinHome();
				fetchDailyTipsHome();
				fetchMyDuty();
			}, BULLETIN_HOME_POLL_MS);
			partyMarquee.setupResizeObserver();
			bulletinMarquee.setupResizeObserver();
		});

		onActivated(() => {
			fetchInboxPreview();
			fetchBiReportHome();
			fetchBulletinHome();
			fetchPartyBulletinHome();
			fetchToolSoftwareHome();
			fetchDailyTipsHome();
			fetchMyDuty();
			fetchSsoAppLinks();
			partyMarquee.setupResizeObserver();
			bulletinMarquee.setupResizeObserver();
		});

		onBeforeUnmount(() => {
			if (bulletinPollTimer != null) {
				clearInterval(bulletinPollTimer);
				bulletinPollTimer = null;
			}
			partyMarquee.cleanup();
			bulletinMarquee.cleanup();
		});

		const bulletinHomeListPreview = computed(() => state.bulletinHomeRows.slice(0, BULLETIN_HOME_LIST_PREVIEW));

		const bulletinCompactMeta = (row: { category_name?: string; publish_at?: string }) => {
			const parts: string[] = [];
			if (row?.category_name) parts.push(String(row.category_name));
			if (row?.publish_at) parts.push(String(row.publish_at));
			return parts.join(' · ');
		};

	const partyListMeta = (row: { category_name?: string; publish_at?: string }) => {
		const parts: string[] = [];
		if (row?.category_name) parts.push(String(row.category_name));
		if (row?.publish_at) parts.push(String(row.publish_at));
		return parts.join(' · ');
	};

		return {
			...toRefs(state),
			partyMarqueeOuterRef: partyMarquee.outerRef,
			partyMarqueeTrackRef: partyMarquee.trackRef,
			partyMarqueeTrackStyle: partyMarquee.trackStyle,
			partySlideItemStyle: partyMarquee.slideItemStyle,
			bulletinMarqueeOuterRef: bulletinMarquee.outerRef,
			bulletinMarqueeTrackRef: bulletinMarquee.trackRef,
			bulletinMarqueeTrackStyle: bulletinMarquee.trackStyle,
			bulletinSlideItemStyle: bulletinMarquee.slideItemStyle,
			bulletinMarqueeNext: bulletinMarquee.next,
			bulletinMarqueePrev: bulletinMarquee.prev,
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
			iconImageSrc,
			ssoAppHref,
			ssoAppTitle,
			ssoAppGroups,
			showSsoGroupLabel,
			bulletinHomeListPreview,
			bulletinCompactMeta,
			goPartyBulletinMore,
			openPartyDetail,
			partyCoverSrc,
			showPartyCarousel,
			showBulletinCarousel,
			hoverPreview,
			partyListMeta,
			openBiReportItem,
			goBiReportMore,
			userInfos,
			// ssoAppLinks now from state (toRefs)
			goPersonalCenter,
			goDailyTipsMore,
				openMyDutyDialog,
			openDailyTipDetail,
			fetchDailyTipsHome,
			goDutySchedule,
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
	font-family: 'Microsoft YaHei', '微软雅黑', sans-serif;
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

/* 中间列：党委占上方弹性区；资讯快报贴底，顶缘比左右第三卡略高（非齐平、非撑满） */
.home-col-stack--middle {
	--home-side-card-height: calc((100% - 24px) / 3);
	--home-bulletin-height: calc(var(--home-side-card-height) * 1.3);

	display: flex;
	flex-direction: column;
	gap: 12px;

	> .column-card {
		min-height: 0;
	}

	> .home-grid-party {
		flex: 1 1 0;
		min-height: min(280px, 38vh);
	}

	> .home-grid-bulletin {
		flex: 0 0 auto;
		max-height: var(--home-bulletin-height);
		min-height: min(150px, 21vh);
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

.tool-sw-home-card :deep(.el-card__body) {
	flex: 1;
	min-height: 0;
	padding: 10px 12px 12px;
	display: flex;
	flex-direction: column;
	overflow: hidden;
}

.duty-banner {
	display: flex; align-items: center; justify-content: space-between;
	padding: 8px 12px; margin: 0 8px 4px;
	background: linear-gradient(135deg, rgba(64,158,255,.08), rgba(13,148,136,.06));
	border-radius: 8px; cursor: pointer;
	transition: background .2s;
}
.duty-banner:hover { background: linear-gradient(135deg, rgba(64,158,255,.14), rgba(13,148,136,.10)); }
.duty-banner-left { display: flex; align-items: center; gap: 6px; font-size: 13px; }
.duty-banner-label { color: #64748b; }
.my-duty-list { display: flex; flex-direction: column; gap: 8px; }
.my-duty-item { display: flex; align-items: center; gap: 12px; padding: 8px 0; border-bottom: 1px solid #e2e8f0; }
.my-duty-date { font-weight: 600; min-width: 100px; }
.my-duty-info { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.my-duty-remark { color: #94a3b8; font-size: 12px; }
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


	/* 个人信息卡片 */
	.home-grid-profile :deep(.el-card__body) {
		padding: 0;
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
	}

	.profile-card-body {
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		padding: 20px 12px 16px;
		height: 100%;
		width: 100%;
		box-sizing: border-box;
	}

	.profile-avatar {
		width: 100px;
		height: 100px;
		border-radius: 50%;
		overflow: hidden;
		background: var(--el-fill-color-light);
		display: flex;
		align-items: center;
		justify-content: center;
		flex-shrink: 0;
		margin-bottom: 12px;

		img {
			width: 100%;
			height: 100%;
			object-fit: cover;
		}

		.profile-avatar-default {
			width: 100%;
			height: 100%;
			object-fit: cover;
		}
	}

	.profile-name {
		font-size: 15px;
		font-weight: 600;
		color: var(--el-text-color-primary);
		line-height: 1.4;
		margin-bottom: 6px;
	}

	.profile-dept {
		font-size: 12px;
		color: var(--el-text-color-secondary);
		line-height: 1.4;
		margin-bottom: 18px;
	}

	.profile-btn {
		width: 140px;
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
	flex: 1;
	display: flex;
	flex-direction: column;
	min-height: 0;
	padding: 6px 8px 10px;
	overflow: hidden;
}

.column-card--sso .column-scroll {
	flex: 1;
	min-height: 0;
}

.column-card--sso .card-body-flex {
	display: flex;
	flex-direction: column;
	min-height: 0;
	flex: 1;
}

.column-card--sso .card-body-flex > .sso-desc,
.column-card--sso .card-body-flex > .sso-tags,
.column-card--sso .card-body-flex > .sso-actions {
	flex-shrink: 0;
}

/* ===== SSO 精美网格 ===== */
.sso-apps-wrap {
	flex: 1;
	min-height: 0;
	display: flex;
	flex-direction: column;
}

.sso-apps-scrollbar {
	flex: 1;
	min-height: 0;
}

.sso-app-grid {
	list-style: none;
	margin: 0;
	padding: 0 2px 4px 0;
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 8px;
	align-content: start;
}

.sso-group-name {
	margin: 2px 2px 6px;
	font-size: 12px;
	line-height: 1.4;
	color: #5c675f;
}

.sso-app-tile--building {
	opacity: 0.55;
	cursor: default;
}

.sso-app-tile-state {
	font-size: 11px;
	line-height: 1;
	color: #8a938e;
}

/* ===== 精美卡片 ===== */
.sso-app-tile {
	position: relative;
	display: flex;
	flex-direction: column;
	align-items: center;
	justify-content: center;
	gap: 7px;
	width: 100%;
	box-sizing: border-box;
	padding: 12px 6px 10px;
	border-radius: 14px;
	background: var(--el-bg-color);
	border: 1.5px solid transparent;
	text-decoration: none;
	color: var(--el-text-color-primary);
	transition: all .25s cubic-bezier(.4, 0, .2, 1);
	cursor: pointer;
	overflow: hidden;
	/* 底部渐变条 */
	&::after {
		content: '';
		position: absolute;
		bottom: 0;
		left: 15%;
		width: 70%;
		height: 3px;
		border-radius: 3px 3px 0 0;
		background: var(--tile-accent, #409EFF);
		opacity: .45;
		transition: all .25s ease;
	}
	&:hover {
		border-color: var(--tile-accent, #409EFF);
		box-shadow: 0 4px 18px rgba(var(--tile-accent-r, 64), var(--tile-accent-g, 158), var(--tile-accent-b, 255), .18);
		transform: translateY(-2px);
		&::after {
			opacity: .85;
			width: 85%;
			left: 7.5%;
		}
		.sso-app-tile-badge {
			opacity: 1;
			transform: translate(0, 0);
		}
		.sso-app-tile-icon {
	/* custom uploaded icon */
	.sso-app-tile-custom-icon {
		width: 100%;
		height: 100%;
		border-radius: 50%;
		object-fit: cover;
	}
			transform: scale(1.08);
		}
	}
	&:focus-visible {
		outline: 2px solid var(--el-color-primary);
		outline-offset: 2px;
	}
}

/* ===== 圆形图标容器 ===== */
.sso-app-tile-icon {
	display: flex;
	align-items: center;
	justify-content: center;
	width: 38px;
	height: 38px;
	border-radius: 50%;
	background: color-mix(in srgb, var(--tile-accent, #409EFF) 12%, transparent);
	color: var(--tile-accent, #409EFF);
	flex-shrink: 0;
	transition: transform .25s ease;
	.el-icon {
		font-size: 19px;
	}
}

/* ===== 名称文字 ===== */
.sso-app-tile-name {
	font-size: 12px;
	font-weight: 600;
	line-height: 1.3;
	text-align: center;
	display: -webkit-box;
	line-clamp: 2;
	-webkit-line-clamp: 2;
	-webkit-box-orient: vertical;
	overflow: hidden;
	max-width: 100%;
	color: var(--el-text-color-regular);
}

/* ===== 外链指示角标 ===== */
.sso-app-tile-badge {
	position: absolute;
	top: 4px;
	right: 4px;
	width: 18px;
	height: 18px;
	border-radius: 50%;
	background: color-mix(in srgb, var(--tile-accent, #409EFF) 16%, transparent);
	color: var(--tile-accent, #409EFF);
	display: flex;
	align-items: center;
	justify-content: center;
	opacity: 0;
	transform: translate(2px, -2px);
	transition: all .25s ease;
	.el-icon {
		font-size: 11px;
	}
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
.duty-banner {
	display: flex; align-items: center; justify-content: space-between;
	padding: 8px 12px; margin: 0 8px;
	background: linear-gradient(135deg, rgba(64,158,255,.08), rgba(13,148,136,.06));
	border-radius: 8px; cursor: pointer;
	transition: background .2s;
	&:hover { background: linear-gradient(135deg, rgba(64,158,255,.14), rgba(13,148,136,.10)); }
	.duty-banner-left { display: flex; align-items: center; gap: 6px; font-size: 13px; }
	.duty-banner-label { color: #64748b; }
}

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

.tool-sw-home-scroll :deep(.el-scrollbar__view) {
	min-height: 100%;
	display: flex;
	flex-direction: column;
}

.daily-tips-home-scroll :deep(.el-scrollbar__view) {
	display: block;
}

.tool-sw-home-list {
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

.daily-tips-demo-list {
	list-style: none;
	margin: 0;
	padding: 0;
	box-sizing: border-box;
	display: flex;
	flex-direction: column;
	gap: 4px;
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
	flex: 0 0 auto;
	box-sizing: border-box;
	padding: 6px 8px;
	border-radius: 6px;
	background: var(--el-bg-color);
	border: 1px solid var(--el-border-color-extra-light);
	cursor: pointer;
	transition:
		background 0.2s ease,
		border-color 0.2s ease;

	&:hover {
		background: var(--el-fill-color-light);
		border-color: var(--el-border-color);
	}
}

.daily-tips-demo-head {
	display: flex;
	flex-wrap: wrap;
	align-items: center;
	gap: 4px;
	line-height: 1.3;
}

.daily-tips-demo-title {
	font-size: 12px;
	font-weight: 600;
	color: var(--el-text-color-primary);
	line-height: 1.3;
	flex: 1;
	min-width: 0;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}

.daily-tips-demo-text {
	font-size: 11px;
	color: var(--el-text-color-secondary);
	line-height: 1.35;
	display: -webkit-box;
	-webkit-line-clamp: 1;
	line-clamp: 1;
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

.tool-sw-home-title-row {
	display: flex;
	align-items: center;
	gap: 6px;
	min-width: 0;
}
.tool-sw-home-file-icon {
	flex-shrink: 0;
	color: var(--el-color-primary);
	font-size: 15px;
}
.tool-sw-home-dl-btn {
	flex-shrink: 0;
	font-weight: 600;
	box-shadow: 0 2px 8px rgba(64, 158, 255, 0.25);
}
.tool-sw-home-empty {
	display: flex;
	flex-direction: column;
	align-items: center;
	justify-content: center;
	gap: 8px;
	min-height: 120px;
	color: var(--el-text-color-secondary);
}
.tool-sw-home-empty-icon {
	font-size: 28px;
	color: var(--el-border-color);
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

.party-column-card .bulletin-cover-slide-sum {
	display: none;
}

.party-column-card .bulletin-cover-slide-cap {
	padding: 10px 12px;
}

.party-column-card .bulletin-cover-slide-title {
	font-size: 14px;
}

/* ---------- 资讯快报紧凑列表 ---------- */
.bulletin-column-card--compact :deep(.el-card__body) {
	padding: 10px 14px 12px;
	flex: 1;
	min-height: 0;
}

.bulletin-list-body {
	flex: 1;
	min-height: 0;
	display: flex;
	flex-direction: column;
}

.bulletin-list-scroll {
	flex: 1;
	min-height: 0;
}

.bulletin-list-scroll :deep(.el-scrollbar__wrap) {
	max-height: none;
}

.bulletin-compact-list {
	list-style: none;
	margin: 0;
	padding: 0;
	display: flex;
	flex-direction: column;
	gap: 0;
}

.bulletin-compact-item {
	display: flex;
	align-items: center;
	gap: 10px;
	padding: 10px 4px;
	border-radius: 8px;
	cursor: pointer;
	transition: background 0.2s ease;
	border-bottom: 1px solid var(--el-border-color-extra-light);

	&:last-child {
		border-bottom: none;
	}

	&:hover {
		background: var(--el-fill-color-light);

		.bulletin-compact-arrow {
			color: var(--el-color-primary);
			transform: translateX(2px);
		}
	}

	&:focus-visible {
		outline: 2px solid var(--el-color-primary);
		outline-offset: 1px;
	}
}

.bulletin-compact-thumb-wrap {
	flex-shrink: 0;
	width: 56px;
	height: 42px;
	border-radius: 6px;
	overflow: hidden;
}

.bulletin-compact-thumb {
	width: 56px;
	height: 42px;
	display: block;
}

.bulletin-compact-thumb--empty {
	background: linear-gradient(
		135deg,
		var(--el-color-primary-light-7) 0%,
		var(--el-fill-color) 100%
	);
}

.bulletin-compact-main {
	flex: 1;
	min-width: 0;
	display: flex;
	flex-direction: column;
	gap: 3px;
}

.bulletin-compact-title {
	font-size: 13px;
	font-weight: 500;
	line-height: 1.4;
	color: var(--el-text-color-primary);
	display: -webkit-box;
	line-clamp: 2;
	-webkit-line-clamp: 2;
	-webkit-box-orient: vertical;
	overflow: hidden;
	word-break: break-all;
}

.bulletin-compact-meta {
	font-size: 11px;
	color: var(--el-text-color-secondary);
	line-height: 1.3;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}

.bulletin-compact-arrow {
	flex-shrink: 0;
	font-size: 14px;
	color: var(--el-text-color-placeholder);
	transition: color 0.2s ease, transform 0.2s ease;
}

.bulletin-empty--compact {
	flex: 1;
	min-height: 0;
}

/* ---------- 悬浮预览浮层 ---------- */
.cover-hover-preview {
	position: fixed;
	z-index: 999;
	top: 50%;
	right: max(18px, calc((100vw - 1440px) / 2 + 18px));
	transform: translateY(-50%);
	width: 280px;
	max-height: 70vh;
	background: rgba(0, 0, 0, .82);
	border-radius: 10px;
	box-shadow: 0 8px 32px rgba(0, 0, 0, .45);
	display: flex;
	flex-direction: column;
	align-items: center;
	padding: 10px;
	pointer-events: auto;
}

.cover-hover-preview-img {
	width: 100%;
	max-height: 55vh;
	border-radius: 6px;
	overflow: hidden;
}

.cover-hover-preview-title {
	margin-top: 8px;
	color: #fff;
	font-size: 13px;
	font-weight: 500;
	text-align: center;
	line-height: 1.4;
	display: -webkit-box;
	-webkit-line-clamp: 2;
	-webkit-box-orient: vertical;
	overflow: hidden;
}
/* ---------- 党委宣传栏（封面轮播 + 左右切换，悬停暂停自动播） ---------- */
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

/* ---------- 封面轮播卡片（每张占满视口宽）---------- */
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
	/* GPU 合成层提升，避免轮播重绘卡顿 */
	transform: translateZ(0);
	backface-visibility: hidden;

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
}</style>

<style>
.tip-grid-wrap { padding: 4px 2px; }
.tip-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 10px; }
.tip-card { position: relative; display: flex; flex-direction: column; min-height: 72px; padding: 10px 12px 8px; border-radius: 12px; border: 1px solid var(--el-border-color-lighter); background: var(--el-bg-color); box-shadow: 0 1px 2px rgba(15,23,42,.04), 0 4px 12px rgba(15,23,42,.03); cursor: pointer; overflow: hidden; transition: transform .22s ease, box-shadow .22s ease, border-color .22s ease; }
.tip-card::before { content: ''; position: absolute; left: 0; top: 0; bottom: 0; width: 4px; background: var(--tip-accent, var(--el-color-primary)); border-radius: 12px 0 0 12px; opacity: .9; }
.tip-card:hover { transform: translateY(-2px); border-color: var(--tip-accent); box-shadow: 0 6px 16px rgba(15,23,42,.07); }
.tip-card--important { border-color: color-mix(in srgb, var(--el-color-danger) 35%, var(--el-border-color-lighter)); }
.tip-card--important::before { background: var(--el-color-danger); }
.tip-card__header { position: relative; z-index: 1; margin-bottom: 4px; }
.tip-card__tags { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 6px; }
.tip-card__category { font-size: 11px; font-weight: 600; color: var(--tip-accent); }
.tip-card__title { font-size: 14px; font-weight: 600; margin: 0 0 2px; line-height: 1.3; color: var(--el-text-color-primary); }
.tip-card__summary { font-size: 12px; color: var(--el-text-color-secondary); line-height: 1.5; margin: 0; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.tip-card__summary--empty { font-style: italic; opacity: .6; }
.tip-card__time { font-size: 10px; color: var(--el-text-color-placeholder); margin-left: auto; flex-shrink: 0; }
.tip-card__link { font-size: 12px; color: var(--el-text-color-placeholder); display: flex; align-items: center; gap: 3px; margin-left: auto; flex-shrink: 0; transition: color .22s ease; }
</style>
