<template>
	<div class="portal-drag-demo dms-standalone-scroll">
		<div class="demo-header">
			<div>
				<h3>门户引擎 · 可拖拽编辑态 Demo</h3>
				<p class="demo-sub">
					验证一件事：<b>拖动只改布局字段</b>（轻量档 = 栏位 + 排序；完整档 = x/y/w/h），组件数据不变。
					两种编辑态对应同一份 WidgetInstance 数据，权限配置仍走后台表单。
				</p>
			</div>
			<div class="demo-actions">
				<el-button @click="resetAll">重置布局</el-button>
				<el-button type="primary" @click="showPayload = true">查看保存报文</el-button>
			</div>
		</div>

		<el-tabs v-model="activeTab">
			<!-- ── 轻量档：三栏拖排序（vue-draggable-plus）────────────── -->
			<el-tab-pane label="轻量档 · 三栏拖排序" name="list">
				<p class="tip">与现首页三栏结构一致。按住卡片在栏内排序，或拖到别的栏（vue-draggable-plus，约 1 天工作量）。</p>
				<div class="cols">
					<div v-for="(col, ci) in columns" :key="col.name" class="col">
						<div class="col-title">{{ col.title }}<span class="col-count">{{ col.apps.length }}</span></div>
						<VueDraggable
							v-model="col.apps"
							:animation="160"
							group="portal-apps"
							ghost-class="tile-ghost"
							class="col-body"
						>
							<div v-for="app in col.apps" :key="app.id" class="app-tile" :style="{ '--accent': app.color }">
								<span class="app-icon">{{ app.name.slice(0, 1) }}</span>
								<span class="app-name">{{ app.name }}</span>
								<el-icon class="drag-handle"><ele-Rank /></el-icon>
							</div>
						</VueDraggable>
						<div v-if="!col.apps.length" class="col-empty">拖到这里</div>
					</div>
				</div>
			</el-tab-pane>

			<!-- ── 完整档：栅格拖拽 + 缩放（vue-grid-layout）──────────── -->
			<el-tab-pane label="完整档 · 栅格拖拽缩放" name="grid">
				<p class="tip">泛微门户式 dashboard：自由拖动 + 右下角缩放（vue-grid-layout，约 2~3 天工作量）。</p>
				<grid-layout
					:layout="gridLayout"
					:col-num="12"
					:row-height="52"
					:is-draggable="true"
					:is-resizable="true"
					:vertical-compact="true"
					:use-css-transforms="true"
					:margin="[12, 12]"
					class="grid-stage"
					@layout-updated="onGridUpdated"
				>
					<grid-item
						v-for="item in gridLayout"
						:key="item.i"
						:x="item.x"
						:y="item.y"
						:w="item.w"
						:h="item.h"
						:i="item.i"
						class="grid-tile"
						:style="{ '--accent': item.color }"
					>
						<span class="app-icon app-icon--lg">{{ item.name.slice(0, 1) }}</span>
						<span class="app-name">{{ item.name }}</span>
						<span class="grid-size">{{ item.w }}×{{ item.h }}</span>
					</grid-item>
				</grid-layout>
			</el-tab-pane>
		</el-tabs>

		<!-- 保存报文预览 -->
		<el-dialog v-model="showPayload" title="保存布局时提交给后端的报文（演示）" width="640px">
			<p class="tip">
				阶段 1 落地时，这段 JSON 就是 WidgetInstance 表的 layout 字段；应用名、图标、可见范围等业务字段都不动。
			</p>
			<el-radio-group v-model="payloadTab" size="small" style="margin-bottom: 8px">
				<el-radio-button value="list">轻量档报文</el-radio-button>
				<el-radio-button value="grid">完整档报文</el-radio-button>
			</el-radio-group>
			<pre class="payload">{{ payloadText }}</pre>
			<template #footer>
				<el-button type="primary" @click="copyPayload">复制</el-button>
			</template>
		</el-dialog>
	</div>
</template>

<script setup lang="ts" name="portalDragDemo">
import { computed, ref } from 'vue';
import { ElMessage } from 'element-plus';
import { VueDraggable } from 'vue-draggable-plus';
// 注意：vue-grid-layout@3.0.0-beta1 不附带 CSS 文件（已核实包内文件清单），
// 占位块 / 缩放手柄样式见下方 :deep() 规则，参照官方 styling 指南。

interface DemoApp {
	id: number;
	name: string;
	color: string;
}
interface GridTile extends DemoApp {
	i: string;
	x: number;
	y: number;
	w: number;
	h: number;
}

const activeTab = ref('list');
const showPayload = ref(false);
const payloadTab = ref<'list' | 'grid'>('list');

// ── 模拟应用目录数据（字段对齐 sso_apps：id/name/color）──────────
const APPS: DemoApp[] = [
	{ id: 1, name: 'OA 办公', color: '#A8642E' },
	{ id: 2, name: 'PLM 研发', color: '#12352C' },
	{ id: 3, name: 'QMS 质量', color: '#1B5E45' },
	{ id: 4, name: 'FMEA Master', color: '#5B7B6D' },
	{ id: 5, name: '知识库', color: '#409EFF' },
	{ id: 6, name: '图库', color: '#7C5C3E' },
	{ id: 7, name: '数据管理', color: '#3E6B8F' },
	{ id: 8, name: '报表中心', color: '#8F3E3E' },
	{ id: 9, name: '值班表', color: '#6B8F3E' },
];

// ── 轻量档：三栏（布局字段 = 栏位 + 排序）────────────────────────
const columns = ref([
	{ name: 'left', title: '左栏', apps: [APPS[0], APPS[1], APPS[2]] },
	{ name: 'middle', title: '中栏', apps: [APPS[3], APPS[4]] },
	{ name: 'right', title: '右栏', apps: [APPS[5], APPS[6], APPS[7], APPS[8]] },
]);

// ── 完整档：栅格（布局字段 = x/y/w/h）───────────────────────────
const makeGrid = (): GridTile[] => [
	{ ...APPS[0], i: '1', x: 0, y: 0, w: 3, h: 2 },
	{ ...APPS[1], i: '2', x: 3, y: 0, w: 3, h: 2 },
	{ ...APPS[2], i: '3', x: 6, y: 0, w: 6, h: 2 },
	{ ...APPS[4], i: '5', x: 0, y: 2, w: 4, h: 2 },
	{ ...APPS[6], i: '7', x: 4, y: 2, w: 4, h: 2 },
	{ ...APPS[7], i: '8', x: 8, y: 2, w: 4, h: 2 },
	{ ...APPS[3], i: '4', x: 0, y: 4, w: 6, h: 2 },
	{ ...APPS[5], i: '6', x: 6, y: 4, w: 6, h: 2 },
];
const gridLayout = ref<GridTile[]>(makeGrid());
const onGridUpdated = (l: GridTile[]) => {
	gridLayout.value = l;
};

// ── 保存报文（演示：拖动只产生这些布局字段）─────────────────────
const listPayload = computed(() =>
	columns.value.flatMap((col) =>
		col.apps.map((a, sort) => ({ widget_instance: a.id, slot: col.name, sort }))
	)
);
const gridPayload = computed(() =>
	gridLayout.value.map((t) => ({ widget_instance: Number(t.i), slot: 'grid', x: t.x, y: t.y, w: t.w, h: t.h }))
);
const payloadText = computed(() =>
	JSON.stringify(payloadTab.value === 'list' ? listPayload.value : gridPayload.value, null, 2)
);
const copyPayload = async () => {
	try {
		await navigator.clipboard.writeText(payloadText.value);
		ElMessage.success('已复制');
	} catch {
		ElMessage.warning('复制失败，请手动选择');
	}
};

const resetAll = () => {
	columns.value = [
		{ name: 'left', title: '左栏', apps: [APPS[0], APPS[1], APPS[2]] },
		{ name: 'middle', title: '中栏', apps: [APPS[3], APPS[4]] },
		{ name: 'right', title: '右栏', apps: [APPS[5], APPS[6], APPS[7], APPS[8]] },
	];
	gridLayout.value = makeGrid();
	ElMessage.success('布局已重置');
};
</script>

<style scoped>
.portal-drag-demo {
	padding: 16px 20px 32px;
}
.demo-header {
	display: flex;
	justify-content: space-between;
	align-items: flex-start;
	gap: 16px;
	margin-bottom: 12px;
}
.demo-sub {
	color: var(--el-text-color-secondary);
	font-size: 13px;
	margin: 6px 0 0;
	max-width: 760px;
}
.tip {
	color: var(--el-text-color-secondary);
	font-size: 12px;
	margin: 0 0 12px;
}

/* ── 轻量档 ─────────────────────────────── */
.cols {
	display: grid;
	grid-template-columns: repeat(3, 1fr);
	gap: 14px;
}
.col {
	background: var(--el-fill-color-light);
	border-radius: 10px;
	padding: 10px;
	min-height: 300px;
}
.col-title {
	font-weight: 600;
	font-size: 14px;
	margin: 2px 4px 10px;
	display: flex;
	align-items: center;
	gap: 8px;
}
.col-count {
	font-size: 12px;
	color: var(--el-text-color-secondary);
	font-weight: 400;
}
.col-body {
	display: flex;
	flex-direction: column;
	gap: 10px;
	min-height: 240px;
}
.col-empty {
	text-align: center;
	color: var(--el-text-color-placeholder);
	font-size: 12px;
	padding: 24px 0;
	border: 1px dashed var(--el-border-color);
	border-radius: 8px;
	margin-top: 4px;
}
.app-tile {
	display: flex;
	align-items: center;
	gap: 10px;
	background: var(--el-bg-color);
	border: 1px solid var(--el-border-color-lighter);
	border-left: 4px solid var(--accent, #409eff);
	border-radius: 8px;
	padding: 10px 12px;
	cursor: grab;
	user-select: none;
	transition: box-shadow 0.15s ease;
}
.app-tile:hover {
	box-shadow: 0 4px 14px rgba(0, 0, 0, 0.08);
}
.app-tile:active {
	cursor: grabbing;
}
.tile-ghost {
	opacity: 0.4;
	border-style: dashed;
}
.app-icon {
	width: 30px;
	height: 30px;
	border-radius: 8px;
	background: var(--accent, #409eff);
	color: #fff;
	font-size: 14px;
	font-weight: 600;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
}
.app-icon--lg {
	width: 36px;
	height: 36px;
	font-size: 16px;
}
.app-name {
	font-size: 14px;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.drag-handle {
	margin-left: auto;
	color: var(--el-text-color-placeholder);
}

/* ── 完整档 ─────────────────────────────── */
.grid-stage {
	background: var(--el-fill-color-light);
	border-radius: 10px;
	min-height: 320px;
}
/* vue-grid-layout 运行时样式（官方 styling 指南要求项目自带） */
.grid-stage :deep(.vue-grid-item) {
	transition: all 200ms ease;
	transition-property: left, top, width, height;
	touch-action: none;
}
.grid-stage :deep(.vue-grid-item.vue-grid-placeholder) {
	background: rgba(64, 158, 255, 0.25);
	border: 1px dashed #409eff;
	border-radius: 8px;
	opacity: 0.6;
	z-index: 2;
}
.grid-stage :deep(.vue-grid-item.resizing) {
	opacity: 0.85;
}
.grid-stage :deep(.vue-resizable-handle) {
	position: absolute;
	width: 20px;
	height: 20px;
	bottom: 2px;
	right: 2px;
	cursor: se-resize;
	background: url('data:image/svg+xml;base64,PD94bWwgdmVyc2lvbj0iMS4wIiBzdGFuZGFsb25lPSJubyI/PjxzdmcgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIiB2aWV3Qm94PSIwIDAgNiA2IiB3aWR0aD0iMTIiIGhlaWdodD0iMTIiPjxwYXRoIGQ9Ik0wIDZINlYwTDQgMkg2TDYgNkw0IDRoMkwyIDJINnoiIGZpbGw9IiM5OTkiLz48L3N2Zz4=')
		no-repeat bottom right;
}
.grid-tile {
	background: var(--el-bg-color);
	border: 1px solid var(--el-border-color-lighter);
	border-top: 4px solid var(--accent, #409eff);
	border-radius: 8px;
	display: flex;
	flex-direction: column;
	align-items: center;
	justify-content: center;
	gap: 6px;
	cursor: grab;
}
.grid-tile:active {
	cursor: grabbing;
}
.grid-size {
	font-size: 11px;
	color: var(--el-text-color-placeholder);
}
.payload {
	background: var(--el-fill-color-darker, #1c2421);
	color: #d5e4dc;
	font-size: 12px;
	line-height: 1.6;
	border-radius: 8px;
	padding: 12px 14px;
	max-height: 320px;
	overflow: auto;
	margin: 0;
}
</style>
