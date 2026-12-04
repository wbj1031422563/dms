<template>
	<div v-loading="loading" class="sso-app-grid-widget">
		<PortalWidgetScroll class="sso-app-grid__scroll" aria-label="单点登录应用列表">
			<div v-if="apps.length" class="sso-app-grid">
				<div
					v-for="app in apps"
					:key="app.id"
					:class="['sso-app-grid__item', { 'is-disabled': isPortalAppUnavailable(app) }]"
					@click="onOpen(app)"
				>
					<div class="sso-app-grid__icon" :style="{ background: app.color || 'var(--dms-color-primary)' }">
						<img v-if="app.icon_image" :src="app.icon_image" class="sso-app-grid__icon-img" alt="" />
						<span v-else>{{ (app.name || '?').slice(0, 1) }}</span>
					</div>
					<span class="sso-app-grid__name" :title="app.name">{{ app.name }}</span>
				</div>
			</div>
			<el-empty v-else-if="!loading" description="暂无应用" :image-size="48" />
		</PortalWidgetScroll>
	</div>
</template>

<script setup lang="ts">
/** sso-app-grid：单点登录应用格（数据：sso_apps 公开接口，可见性已在后端过滤）。 */
import { onMounted, ref } from 'vue';
import { useRouter } from 'vue-router';
import { getSsoAppLinksPublic } from '/@/views/sso_apps/api';
import type { PortalWidgetProps } from '/@/types/portalWidget';
import { isPortalAppUnavailable, launchPortalApp } from './appLaunch';
import PortalWidgetScroll from './PortalWidgetScroll.vue';
import { loadHomeData } from '../homeRequestCache';

defineProps<PortalWidgetProps>();

const loading = ref(false);
const apps = ref<any[]>([]);
const router = useRouter();

async function load() {
	loading.value = true;
	try {
		const res: any = await loadHomeData('portal-home:sso-apps', () => getSsoAppLinksPublic());
		const d = res?.data ?? res;
		apps.value = Array.isArray(d) ? d : d?.records || [];
	} catch {
		apps.value = [];
	} finally {
		loading.value = false;
	}
}

function onOpen(app: any) {
	launchPortalApp(app, router);
}

onMounted(load);
defineExpose({ reload: load });
</script>

<style scoped>
.sso-app-grid {
	display: grid;
	grid-template-columns: repeat(auto-fill, minmax(var(--dms-widget-tile-min-width), 1fr));
	gap: var(--dms-space-3);
}
.sso-app-grid-widget {
	min-width: 0;
}
.sso-app-grid__scroll {
	max-height: 320px;
}
.sso-app-grid__item {
	display: flex;
	flex-direction: column;
	align-items: center;
	gap: var(--dms-space-1);
	cursor: pointer;
	padding: var(--dms-space-2) 0;
	border-radius: var(--dms-radius-sm);
}
.sso-app-grid__item:hover {
	background: var(--dms-page-bg);
}
.sso-app-grid__item.is-disabled {
	opacity: 0.55;
	cursor: not-allowed;
}
.sso-app-grid__icon {
	width: var(--dms-widget-icon-size);
	height: var(--dms-widget-icon-size);
	border-radius: var(--dms-radius-md);
	display: flex;
	align-items: center;
	justify-content: center;
	color: var(--dms-on-primary);
	font-size: var(--dms-font-lg);
	overflow: hidden;
}
.sso-app-grid__icon-img {
	width: 100%;
	height: 100%;
	object-fit: cover;
}
.sso-app-grid__name {
	font-size: var(--dms-font-xs);
	color: var(--dms-text-regular);
	max-width: 100%;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
</style>
