<template>
	<div v-loading="loading" class="app-shortcuts">
		<!-- 浏览态：图标格（手机桌面式） -->
		<template v-if="!editing">
			<PortalWidgetScroll v-if="chosenApps.length" class="app-shortcuts__scroll" aria-label="我的应用">
				<div class="app-shortcuts__grid">
					<div v-for="app in chosenApps" :key="app.id" :class="['app-shortcuts__item', { 'is-disabled': isPortalAppUnavailable(app) }]" @click="onOpen(app)">
						<div class="app-shortcuts__icon" :style="{ background: app.color || 'var(--dms-color-primary)' }">
							<img v-if="app.icon_image" :src="app.icon_image" class="app-shortcuts__icon-img" alt="" />
							<span v-else>{{ (app.name || '?').slice(0, 1) }}</span>
						</div>
						<span class="app-shortcuts__name" :title="app.name">{{ app.name }}</span>
					</div>
					<!-- 尾部管理入口（铅笔） -->
					<div v-if="isUserWidget" class="app-shortcuts__item app-shortcuts__item--ghost" title="管理我的应用" @click="startEdit">
						<div class="app-shortcuts__icon app-shortcuts__icon--ghost">
							<el-icon><Setting /></el-icon>
						</div>
						<span class="app-shortcuts__name">管理</span>
					</div>
				</div>
			</PortalWidgetScroll>
			<div v-else class="app-shortcuts__empty">
				<p class="app-shortcuts__empty-tip">还没有添加入口</p>
				<el-button v-if="isUserWidget" size="small" type="primary" plain :icon="Plus" @click="startEdit">添加应用</el-button>
				<p v-else class="app-shortcuts__empty-sub">暂无可用的子系统入口</p>
			</div>
		</template>

		<!-- 编辑态：拖动排序 / 点×移除 / 点+添加 -->
		<template v-else>
			<PortalWidgetScroll class="app-shortcuts__scroll" aria-label="编辑我的应用">
				<VueDraggable v-model="editList" :animation="160" class="app-shortcuts__grid" ghost-class="app-shortcuts__ghost">
					<div v-for="app in editList" :key="app.id" class="app-shortcuts__item app-shortcuts__item--edit">
						<div class="app-shortcuts__icon" :style="{ background: app.color || 'var(--dms-color-primary)' }">
							<img v-if="app.icon_image" :src="app.icon_image" class="app-shortcuts__icon-img" alt="" />
							<span v-else>{{ (app.name || '?').slice(0, 1) }}</span>
						</div>
						<span class="app-shortcuts__name" :title="app.name">{{ app.name }}</span>
						<el-icon class="app-shortcuts__remove" @click.stop="removeApp(app)"><Close /></el-icon>
					</div>
					<div key="__add__" class="app-shortcuts__item app-shortcuts__item--ghost" @click="pickerVisible = true">
						<div class="app-shortcuts__icon app-shortcuts__icon--ghost">
							<el-icon><Plus /></el-icon>
						</div>
						<span class="app-shortcuts__name">添加</span>
					</div>
				</VueDraggable>
			</PortalWidgetScroll>
			<div class="app-shortcuts__edit-bar">
				<span class="app-shortcuts__edit-tip">拖动排序，点 × 移除</span>
				<el-button size="small" type="primary" :loading="saving" @click="saveEdit">完成</el-button>
			</div>
		</template>

		<!-- 添加弹窗：只列出当前用户有权限且尚未选的应用（权限跟 sso_apps 可见性走） -->
		<el-dialog v-model="pickerVisible" title="添加应用入口" width="420px" append-to-body>
			<div v-if="candidates.length" class="app-shortcuts__picker">
				<div v-for="app in candidates" :key="app.id" class="app-shortcuts__item" @click="addApp(app)">
					<div class="app-shortcuts__icon" :style="{ background: app.color || 'var(--dms-color-primary)' }">
						<img v-if="app.icon_image" :src="app.icon_image" class="app-shortcuts__icon-img" alt="" />
						<span v-else>{{ (app.name || '?').slice(0, 1) }}</span>
					</div>
					<span class="app-shortcuts__name" :title="app.name">{{ app.name }}</span>
				</div>
			</div>
			<el-empty v-else description="没有更多可添加的应用（仅显示你有权限的子系统）" :image-size="56" />
		</el-dialog>
	</div>
</template>

<script setup lang="ts">
/**
 * app-shortcuts：我的应用（APP 图标式子系统入口，2026-11-04 用户拍板）。
 *
 * - 数据源：sso_apps 公开接口，后端已按角色/部门过滤 —— 权限一致是天然的；
 *   渲染时再按 permitted ∩ config.appIds 过滤，权限被收回的入口自动消失。
 * - 个人编辑：config.appIds 为有序 id 列表；排序/增删后 PATCH 个人组件 config。
 * - 本组件只服务个人自助组件（user-widgets，id 前缀 u）；管理端实例不给编辑入口。
 */
import { computed, onMounted, ref } from 'vue';
import { ElMessage } from 'element-plus';
import { useRouter } from 'vue-router';
import { Close, Plus, Setting } from '@element-plus/icons-vue';
import { VueDraggable } from 'vue-draggable-plus';
import { request } from '/@/utils/service';
import { getSsoAppLinksPublic } from '/@/views/sso_apps/api';
import type { PortalWidgetProps } from '/@/types/portalWidget';
import { isPortalAppUnavailable, launchPortalApp } from './appLaunch';
import PortalWidgetScroll from './PortalWidgetScroll.vue';
import { loadHomeData } from '../homeRequestCache';

const props = defineProps<PortalWidgetProps>();

const loading = ref(false);
const router = useRouter();
const saving = ref(false);
const editing = ref(false);
const pickerVisible = ref(false);
const permitted = ref<any[]>([]);
const editList = ref<any[]>([]);

const isUserWidget = computed(() => String(props.widgetId).startsWith('u'));

/** 已选应用：按 config.appIds 顺序，过滤掉无权限/已删除的（权限一致的核心） */
const chosenApps = computed(() => {
	const ids: Array<string | number> = Array.isArray(props.config?.appIds) ? props.config.appIds : [];
	const byId = new Map(permitted.value.map((a) => [String(a.id), a]));
	// API/历史配置可能分别返回 number 和 string，统一比较字符串但保留用户原有顺序。
	return ids.map((id) => byId.get(String(id))).filter(Boolean);
});

/** 添加弹窗候选：有权限且未选 */
const candidates = computed(() => {
	const chosen = new Set(editList.value.map((a) => a.id));
	return permitted.value.filter((a) => !chosen.has(a.id) && !isPortalAppUnavailable(a));
});

async function load() {
	loading.value = true;
	try {
		const res: any = await loadHomeData('portal-home:sso-apps', () => getSsoAppLinksPublic());
		const d = res?.data ?? res;
		permitted.value = Array.isArray(d) ? d : d?.records || [];
	} catch {
		permitted.value = [];
	} finally {
		loading.value = false;
	}
}

function startEdit() {
	editList.value = [...chosenApps.value];
	editing.value = true;
}

function removeApp(app: any) {
	editList.value = editList.value.filter((a) => a.id !== app.id);
}

function addApp(app: any) {
	editList.value.push(app);
	pickerVisible.value = false;
}

async function saveEdit() {
	const id = String(props.widgetId).replace(/^u/, '');
	if (!id) return;
	saving.value = true;
	try {
		// 专用配置保存动作：dvadmin 数据权限过滤器不支持 PATCH，PUT 又需全量字段
		await request({
			url: `/api/portal/user-widgets/${id}/config/`,
			method: 'post',
			data: { config: { ...(props.config || {}), appIds: editList.value.map((a) => a.id) } },
		});
		ElMessage.success('已保存');
		editing.value = false;
		// config 是父级传入的，通知引擎整体刷新最稳妥
		emit('saved');
	} catch {
		ElMessage.error('保存失败，请重试');
	} finally {
		saving.value = false;
	}
}

function onOpen(app: any) {
	launchPortalApp(app, router);
}

const emit = defineEmits(['saved']);
onMounted(load);
defineExpose({ reload: load });
</script>

<style scoped>
.app-shortcuts__grid {
	display: grid;
	grid-template-columns: repeat(auto-fill, minmax(72px, 1fr));
	gap: var(--dms-space-3);
}
.app-shortcuts__scroll {
	max-height: 320px;
}
.app-shortcuts__item {
	position: relative;
	display: flex;
	flex-direction: column;
	align-items: center;
	gap: var(--dms-space-1);
	cursor: pointer;
	padding: var(--dms-space-2) 0;
	border-radius: var(--dms-radius-sm);
}
.app-shortcuts__item:hover {
	background: var(--dms-page-bg);
}
.app-shortcuts__item--edit {
	cursor: move;
}
.app-shortcuts__item.is-disabled {
	opacity: 0.55;
	cursor: not-allowed;
}
.app-shortcuts__item--ghost .app-shortcuts__name {
	color: var(--dms-text-secondary);
}
.app-shortcuts__icon {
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
.app-shortcuts__icon--ghost {
	background: var(--dms-page-bg);
	border: 1px dashed var(--dms-line);
	color: var(--dms-text-secondary);
}
.app-shortcuts__icon-img {
	width: 100%;
	height: 100%;
	object-fit: cover;
}
.app-shortcuts__name {
	font-size: var(--dms-font-xs);
	color: var(--dms-text-regular);
	max-width: 100%;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.app-shortcuts__remove {
	position: absolute;
	top: 0;
	right: 6px;
	width: 16px;
	height: 16px;
	border-radius: 50%;
	background: var(--dms-color-danger, #f56c6c);
	color: #fff;
	font-size: 10px;
	cursor: pointer;
	display: flex;
	align-items: center;
	justify-content: center;
}
.app-shortcuts__ghost {
	opacity: 0.5;
}
.app-shortcuts__empty {
	text-align: center;
	padding: var(--dms-space-4) 0;
}
.app-shortcuts__empty-tip {
	color: var(--dms-text-secondary);
	font-size: var(--dms-font-sm);
	margin-bottom: var(--dms-space-2);
}
.app-shortcuts__empty-sub {
	color: var(--dms-text-placeholder);
	font-size: var(--dms-font-xs);
}
.app-shortcuts__edit-bar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	margin-top: var(--dms-space-3);
	padding-top: var(--dms-space-2);
	border-top: 1px dashed var(--dms-line-lighter);
}
.app-shortcuts__edit-tip {
	font-size: var(--dms-font-xs);
	color: var(--dms-text-secondary);
}
.app-shortcuts__picker {
	display: grid;
	grid-template-columns: repeat(auto-fill, minmax(72px, 1fr));
	gap: var(--dms-space-3);
	max-height: 320px;
	overflow: auto;
}
</style>
