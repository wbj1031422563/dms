<template>
	<div v-loading="loading" class="portal-engine" :style="{ background: page?.bgcolor || 'var(--dms-page-bg)' }">
		<template v-if="page">
			<!-- 顶栏：自定义入口 / 编辑态操作 -->
			<div class="portal-engine__bar">
				<span class="portal-engine__bar-title">{{ page.name }}</span>
				<div class="portal-engine__bar-actions">
					<template v-if="!editMode">
						<el-button size="small" :icon="EditPen" @click="enterEdit">自定义</el-button>
					</template>
					<template v-else>
						<span class="portal-engine__bar-tip">拖拽卡片调整位置，保存只影响你自己的首页</span>
						<el-button size="small" type="primary" :loading="saving" @click="onSave">保存</el-button>
						<el-button size="small" @click="onCancel">取消</el-button>
						<el-button size="small" type="danger" plain @click="onReset">恢复默认</el-button>
					</template>
				</div>
			</div>

			<!-- 浏览态：静态渲染 -->
			<div v-if="!editMode" class="portal-engine__columns">
				<div
					v-for="slotDef in slots"
					:key="slotDef.flag"
					class="portal-engine__column"
					:style="{ width: slotDef.size || 'auto', flex: slotDef.size ? 'none' : '1' }"
				>
					<PortalCard
						v-for="w in widgetsBySlot(slotDef.flag)"
						:key="w.id"
						:title="w.title"
						:chrome="w.chrome"
						:placeholder="w.placeholder"
						class="portal-engine__card"
						@refresh="onRefresh(w)"
						@more="onMore(w)"
					>
					<component
						:is="resolveWidget(w.type)"
						v-if="!w.placeholder"
						:type="w.type"
						:config="w.config"
						:chrome="w.chrome"
						:data-adapter="w.dataAdapter"
					/>
					</PortalCard>
					<el-empty v-if="!widgetsBySlot(slotDef.flag).length" description="该栏暂无组件" :image-size="48" />
				</div>
			</div>

			<!-- 编辑态：跨栏/栏内拖拽（vue-draggable-plus，轻量档；栅格档随阶段 2.5） -->
			<div v-else class="portal-engine__columns">
				<div
					v-for="col in editCols"
					:key="col.flag"
					class="portal-engine__column portal-engine__column--edit"
					:style="{ width: col.size || 'auto', flex: col.size ? 'none' : '1' }"
				>
					<VueDraggable
						v-model="col.items"
						:animation="160"
						group="portal-widgets"
						ghost-class="portal-ghost"
						class="portal-engine__drag-body"
					>
						<div v-for="w in col.items" :key="w.id" class="portal-engine__drag-item">
							<div class="portal-engine__drag-title">
								<el-icon class="portal-engine__drag-handle"><Rank /></el-icon>
								<span>{{ w.title }}</span>
								<el-tag v-if="w.placeholder" size="small" type="info">占位</el-tag>
							</div>
						</div>
					</VueDraggable>
					<div v-if="!col.items.length" class="portal-engine__drag-empty">拖到这里</div>
				</div>
			</div>
		</template>

		<!-- 降级（00 规划 §4.3）：引擎数据失败时保证门户可用 -->
		<el-result v-else-if="!loading" icon="warning" title="门户引擎数据加载失败" sub-title="可重试，或回到旧版首页">
			<template #extra>
				<el-button type="primary" @click="load">重试</el-button>
				<el-button @click="goLegacy">回旧版首页</el-button>
			</template>
		</el-result>
	</div>
</template>

<script setup lang="ts">
/**
 * 门户引擎渲染器（阶段 1 · 2026-11-04）。
 *
 * 数据：GET /api/portal/home/（后端已合并 模板→个人覆盖→个人组件 三段）。
 * 浏览态：slots 分栏 + PortalCard 外壳 + registry 组件；placeholder 实例渲染占位卡。
 * 编辑态（手机桌面式，阶段 2.5 提前到本阶段验证）：
 *   - 拖拽只产出布局字段（slot/sort），保存写个人层 POST /api/portal/user-layout/；
 *   - 个人自助组件（id 前缀 u）位置走 PUT /api/portal/user-widgets/{id}/；
 *   - 恢复默认 = POST user-layout {reset:true}（连清个人组件，后端已定义）。
 *   - 管理端统一排版走 batch_layout（阶段 2 门户管理中心），本页只动个人布局。
 * 降级：接口失败 → el-result + 回旧版首页。
 */
import { computed, onMounted, ref } from 'vue';
import { useRouter } from 'vue-router';
import { ElMessage, ElMessageBox } from 'element-plus';
import { EditPen, Rank } from '@element-plus/icons-vue';
import { VueDraggable } from 'vue-draggable-plus';
import { request } from '/@/utils/service';
import PortalCard from './widgets/PortalCard.vue';
import WidgetUnknown from './widgets/WidgetUnknown.vue';
import { widgetRegistry } from './widgets/registry';

const router = useRouter();
const loading = ref(false);
const saving = ref(false);
const page = ref<any>(null);
const widgets = ref<any[]>([]);
const editMode = ref(false);
const editCols = ref<{ flag: string; size?: string; items: any[] }[]>([]);

const slots = computed(() => page.value?.layoutConfig?.slots || []);

function widgetsBySlot(flag: string) {
	return widgets.value
		.filter((w) => (w.layout?.slot || '') === flag)
		.sort((a, b) => (a.layout?.sort ?? 99) - (b.layout?.sort ?? 99));
}

function resolveWidget(type: string) {
	return widgetRegistry[type] || WidgetUnknown;
}

async function load() {
	loading.value = true;
	try {
		const res: any = await request({ url: '/api/portal/home/', method: 'get', params: { code: 'home' } });
		const data = res?.data;
		if (data?.page) {
			page.value = data.page;
			widgets.value = data.widgets || [];
		} else {
			page.value = null;
		}
	} catch (e) {
		page.value = null;
	} finally {
		loading.value = false;
	}
}

function enterEdit() {
	editCols.value = slots.value.map((s: any) => ({
		flag: s.flag,
		size: s.size,
		items: widgetsBySlot(s.flag),
	}));
	editMode.value = true;
}

function onCancel() {
	editMode.value = false;
	editCols.value = [];
}

async function onSave() {
	saving.value = true;
	try {
		const overrides: any[] = [];
		const userWidgetPos: any[] = [];
		editCols.value.forEach((col) => {
			col.items.forEach((w, idx) => {
				const sort = idx + 1;
				if (w.source === 'user') {
					userWidgetPos.push({ id: Number(String(w.id).replace(/^u/, '')), slot: col.flag, sort });
				} else {
					overrides.push({ instance: w.id, slot: col.flag, sort });
				}
			});
		});
		await request({ url: '/api/portal/user-layout/', method: 'post', data: { overrides } });
		for (const pos of userWidgetPos) {
			await request({ url: `/api/portal/user-widgets/${pos.id}/`, method: 'put', data: pos });
		}
		ElMessage.success('布局已保存');
		editMode.value = false;
		await load();
	} catch (e) {
		ElMessage.error('保存失败，请重试');
	} finally {
		saving.value = false;
	}
}

async function onReset() {
	try {
		await ElMessageBox.confirm('将清空你的全部自定义（位置调整 + 自助添加的组件），恢复管理员默认布局。确定？', '恢复默认', {
			type: 'warning',
			confirmButtonText: '恢复默认',
			cancelButtonText: '取消',
		});
	} catch (e) {
		return;
	}
	await request({ url: '/api/portal/user-layout/', method: 'post', data: { reset: true } });
	ElMessage.success('已恢复默认布局');
	editMode.value = false;
	await load();
}

function onRefresh(_w: any) {
	load();
}

function onMore(w: any) {
	const href = w.config?.moreHref;
	if (href) router.push(href);
}

function goLegacy() {
	router.push('/');
}

onMounted(load);
</script>

<style scoped>
.portal-engine {
	min-height: 100%;
	padding: var(--dms-space-4);
	box-sizing: border-box;
}
.portal-engine__bar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	margin-bottom: var(--dms-space-3);
}
.portal-engine__bar-title {
	font-size: var(--dms-font-lg);
	font-weight: 600;
	color: var(--dms-text-primary);
}
.portal-engine__bar-actions {
	display: flex;
	align-items: center;
	gap: var(--dms-space-2);
}
.portal-engine__bar-tip {
	font-size: var(--dms-font-sm);
	color: var(--dms-text-secondary);
}
.portal-engine__columns {
	display: flex;
	gap: var(--dms-card-gap);
	align-items: flex-start;
}
.portal-engine__column {
	display: flex;
	flex-direction: column;
	gap: var(--dms-card-gap);
	min-width: 0;
}
.portal-engine__card {
	width: 100%;
}
/* ---- 编辑态 ---- */
.portal-engine__column--edit {
	background: var(--dms-page-bg-deep);
	border-radius: var(--dms-radius-md);
	padding: var(--dms-space-2);
	min-height: 200px;
}
.portal-engine__drag-body {
	display: flex;
	flex-direction: column;
	gap: var(--dms-space-2);
	min-height: 120px;
}
.portal-engine__drag-item {
	background: var(--dms-card-bg);
	border: 1px dashed var(--dms-line);
	border-radius: var(--dms-radius-md);
	padding: var(--dms-space-3);
	cursor: move;
	box-shadow: var(--dms-shadow-card);
}
.portal-engine__drag-title {
	display: flex;
	align-items: center;
	gap: var(--dms-space-2);
	font-size: var(--dms-font-md);
	color: var(--dms-text-primary);
}
.portal-engine__drag-handle {
	color: var(--dms-text-secondary);
}
.portal-engine__drag-empty {
	text-align: center;
	color: var(--dms-text-placeholder);
	font-size: var(--dms-font-sm);
	padding: var(--dms-space-5) 0;
}
:deep(.portal-ghost) {
	opacity: 0.5;
	background: var(--dms-drag-placeholder-bg);
	border: 1px dashed var(--dms-drag-placeholder-border);
}
</style>
