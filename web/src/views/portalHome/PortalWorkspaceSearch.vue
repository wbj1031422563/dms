<template>
	<el-button :icon="Search" @click="open">工作台搜索</el-button>
	<PageDialog v-model="visible" title="工作台搜索" width="620px" @opened="queryInput?.focus()">
		<el-input ref="queryInput" v-model="query" :prefix-icon="Search" clearable maxlength="80"
			aria-label="搜索应用与资讯" placeholder="输入应用名称、系统编码或资讯标题" />
		<div class="portal-workspace-search__results" :aria-busy="loading">
			<PageState v-if="loading" kind="loading" :title="keyword ? '正在搜索' : '正在加载应用'" />
			<PageState v-else-if="failed" kind="error" :title="keyword ? '搜索失败' : '应用目录加载失败'" action-label="重试" @action="retry++" />
			<PageState v-else-if="!apps.length && !bulletins.length" :title="keyword ? '没有匹配的应用或资讯' : '暂无可用应用'" />
			<template v-else>
				<section v-if="apps.length" aria-label="应用">
					<h3 class="portal-workspace-search__heading">应用</h3>
					<ul class="portal-workspace-search__list">
						<li v-for="app in apps" :key="app.id">
							<button type="button" class="portal-workspace-search__row" :disabled="isPortalAppUnavailable(app)" @click="selectApp(app)">
								<span class="portal-workspace-search__initial" aria-hidden="true">{{ app.name?.slice(0, 1) }}</span>
								<span class="portal-workspace-search__name">{{ app.name }}</span>
								<span v-if="isPortalAppUnavailable(app)" class="portal-workspace-search__status">暂不可用</span>
								<el-icon v-else aria-hidden="true"><ArrowRight /></el-icon>
							</button>
						</li>
					</ul>
				</section>
				<section v-if="bulletins.length" aria-label="资讯">
					<h3 class="portal-workspace-search__heading">资讯</h3>
					<ul class="portal-workspace-search__list">
						<li v-for="item in bulletins" :key="item.id">
							<button type="button" class="portal-workspace-search__row" @click="selectBulletin(item)">
								<span class="portal-workspace-search__initial" aria-hidden="true"><el-icon><Document /></el-icon></span>
								<span class="portal-workspace-search__name">{{ item.title }}</span>
								<time v-if="item.publish_at" class="portal-workspace-search__status" :datetime="item.publish_at">{{ item.publish_at.slice(0, 10) }}</time>
								<el-icon aria-hidden="true"><ArrowRight /></el-icon>
							</button>
						</li>
					</ul>
				</section>
			</template>
		</div>
	</PageDialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import { ArrowRight, Document, Search } from '@element-plus/icons-vue';
import PageDialog from '/@/components/page/PageDialog.vue';
import PageState from '/@/components/page/PageState.vue';
import type { PortalAppLink } from '/@/types/portalWidget';
import { searchPortalWorkspace, type PortalBulletinHit } from '/@/api/portal';
import { ensureDynamicRoutes } from '/@/router';
import { BULLETIN_PUBLIC_DETAIL_NAME } from '/@/views/inform_bulletin/routes';
import { getSsoAppLinksPublic } from '/@/views/sso_apps/api';
import { isPortalAppUnavailable, launchPortalApp } from './widgets/appLaunch';

const router = useRouter();
const route = useRoute();
const visible = ref(false);
const loading = ref(false);
const failed = ref(false);
const query = ref('');
const keyword = computed(() => query.value.trim());
const retry = ref(0);
const queryInput = ref<{ focus: () => void }>();
const apps = ref<PortalAppLink[]>([]);
const bulletins = ref<PortalBulletinHit[]>([]);

watch([visible, keyword, retry], ([isOpen, term], _, cleanup) => {
	if (!isOpen) return;
	loading.value = true;
	failed.value = false;
	const controller = new AbortController();
	const timer = window.setTimeout(() => void load(term, controller.signal), term ? 220 : 0);
	cleanup(() => {
		window.clearTimeout(timer);
		controller.abort();
	});
});

async function load(term: string, signal: AbortSignal) {
	try {
		const data = term ? (await searchPortalWorkspace(term, signal)).data : await loadAppDirectory();
		if (signal.aborted) return;
		apps.value = data.apps;
		bulletins.value = data.bulletins;
	} catch {
		if (!signal.aborted) failed.value = true;
	} finally {
		if (!signal.aborted) loading.value = false;
	}
}

async function loadAppDirectory() {
	const response = await getSsoAppLinksPublic();
	const data = response?.data ?? response;
	return { apps: Array.isArray(data) ? data : data?.records ?? [], bulletins: [] };
}

function open() {
	query.value = '';
	visible.value = true;
}

function selectApp(app: PortalAppLink) {
	if (launchPortalApp(app, router)) visible.value = false;
	else ElMessage.warning('当前应用没有可用的访问入口');
}

async function selectBulletin(item: PortalBulletinHit) {
	try {
		await ensureDynamicRoutes(false);
		await router.push({
			name: BULLETIN_PUBLIC_DETAIL_NAME,
			params: { bulletinId: String(item.id) },
			query: { from: encodeURIComponent(route.fullPath) },
		});
		visible.value = false;
	} catch {
		ElMessage.warning('资讯暂时无法打开，请重试');
	}
}
</script>

<style scoped>
.portal-workspace-search__results {
	margin-top: var(--dms-space-3);
}
.portal-workspace-search__heading {
	margin: var(--dms-space-3) 0 var(--dms-space-2);
	color: var(--dms-text-regular);
	font-size: var(--dms-font-sm);
}
.portal-workspace-search__list {
	list-style: none;
	padding: 0;
	margin: 0;
}
.portal-workspace-search__row {
	font: inherit;
	display: flex;
	align-items: center;
	gap: var(--dms-space-3);
	width: 100%;
	text-align: left;
	padding: var(--dms-space-2);
	border: 0;
	border-bottom: 1px solid var(--dms-line-lighter);
	border-radius: var(--dms-radius-sm);
	background: var(--dms-card-bg);
	color: var(--dms-text-primary);
	cursor: pointer;
}
.portal-workspace-search__row:hover:not(:disabled),
.portal-workspace-search__row:focus-visible {
	background: var(--dms-page-bg);
}
.portal-workspace-search__row:focus-visible {
	outline: 2px solid var(--el-color-primary);
	outline-offset: -2px;
}
.portal-workspace-search__row:disabled {
	cursor: default;
}
.portal-workspace-search__initial {
	display: grid;
	place-items: center;
	flex: none;
	width: var(--dms-space-6);
	aspect-ratio: 1;
	background: var(--dms-page-bg-deep);
	color: var(--dms-text-primary);
	border-radius: var(--dms-radius-md);
	font-weight: 650;
}
.portal-workspace-search__name {
	flex: 1;
	min-width: 0;
	overflow-wrap: anywhere;
}
.portal-workspace-search__status {
	flex: none;
	color: var(--dms-text-regular);
	font-size: var(--dms-font-sm);
}
</style>
