<template>
	<div class="wea-demo">
		<div id="wea-header" class="wea-demo-header">
			<h3>泛微组件 → element-plus 替代 Demo</h3>
			<el-button type="primary" @click="startTour">▶ 页面引导演示（el-tour）</el-button>
			<el-button @click="toggleWatermark">{{ watermarkOn ? '关闭水印' : '开启水印' }}</el-button>
			<el-input v-model="watermarkText" placeholder="水印文字（如：王柏景-2026）" style="width: 220px" />
		</div>

		<el-tabs id="wea-tabs" v-model="activeTab">
			<!-- ① WeaRightMenu 右键菜单 -->
			<el-tab-pane label="右键菜单" name="menu">
				<p class="tip">WeaRightMenu → el-table @row-contextmenu + 自定义菜单（零依赖）</p>
				<el-table :data="rows" border style="width: 100%" @row-contextmenu="onRowContextMenu">
					<el-table-column prop="name" label="名称" />
					<el-table-column prop="owner" label="负责人" />
					<el-table-column prop="status" label="状态">
						<template #default="{ row }">
							<el-tag :type="row.status === '启用' ? 'success' : 'info'">{{ row.status }}</el-tag>
						</template>
					</el-table-column>
				</el-table>
			</el-tab-pane>

			<!-- ② WeaCron Cron 生成器（基础版） -->
			<el-tab-pane label="Cron 表达式" name="cron">
				<p class="tip">WeaCron → 5 个下拉实时拼出表达式（完整版可引 vue-cron 轮子）</p>
				<div class="cron-row">
					<el-select v-model="cron.min" style="width: 100px"><el-option v-for="v in cronOpts(0, 59)" :key="v" :label="v" :value="v" /></el-select>
					<el-select v-model="cron.hour" style="width: 100px"><el-option v-for="v in cronOpts(0, 23)" :key="v" :label="v" :value="v" /></el-select>
					<el-select v-model="cron.day" style="width: 100px"><el-option v-for="v in cronOpts(1, 31)" :key="v" :label="v" :value="v" /></el-select>
					<el-select v-model="cron.month" style="width: 100px"><el-option v-for="v in cronOpts(1, 12)" :key="v" :label="v" :value="v" /></el-select>
					<el-select v-model="cron.week" style="width: 100px"><el-option v-for="v in cronOpts(0, 6)" :key="v" :label="v" :value="v" /></el-select>
					<span class="cron-label">分 时 日 月 周</span>
				</div>
				<el-input :model-value="cronExpr" readonly style="width: 420px; margin-top: 12px">
					<template #prepend>表达式</template>
				</el-input>
			</el-tab-pane>

			<!-- ③ WeaImageCropper 图片裁剪（vue-cropper，已在依赖中） -->
			<el-tab-pane label="图片裁剪" name="cropper">
				<p class="tip">WeaImageCropper → vue-cropper（你们 package.json 已装 v1.0.8）</p>
				<div class="cropper-row">
					<input ref="fileRef" type="file" accept="image/*" style="display: none" @change="onPickImage" />
					<el-button @click="fileRef?.click()">选择图片</el-button>
					<div v-if="cropImg" class="cropper-box">
						<VueCropper ref="cropperRef" :img="cropImg" :auto-crop="true" :fixed-box="false" output-type="png" />
					</div>
					<div v-if="cropResult" class="cropper-result">
						<img :src="cropResult" alt="裁剪结果" />
						<p>裁剪结果（base64 已生成）</p>
					</div>
				</div>
				<el-button v-if="cropImg" type="primary" style="margin-top: 12px" @click="doCrop">裁剪并预览</el-button>
			</el-tab-pane>

			<!-- ④ WeaNewScrollPagination 滚动分页 -->
			<el-tab-pane label="滚动分页" name="scroll">
				<p class="tip">WeaNewScrollPagination → v-infinite-scroll（element-plus 内置指令）</p>
				<div v-infinite-scroll="loadMore" class="scroll-box" :infinite-scroll-distance="20">
					<div v-for="item in scrollList" :key="item" class="scroll-item">第 {{ item }} 条数据</div>
					<p v-if="scrollLoading" class="tip">加载中…</p>
					<p v-else-if="scrollDone" class="tip">—— 到底了，共 {{ scrollList.length }} 条 ——</p>
				</div>
			</el-tab-pane>

			<!-- ⑤ WeaTableEditable 可编辑表格 -->
			<el-tab-pane label="可编辑表格" name="editable">
				<p class="tip">WeaTableEditable → 行内 el-input/el-select 编辑 + 保存/取消</p>
				<el-table :data="editRows" border style="width: 100%">
					<el-table-column prop="name" label="名称">
						<template #default="{ row }">
							<el-input v-if="row.editing" v-model="row.name" size="small" />
							<span v-else>{{ row.name }}</span>
						</template>
					</el-table-column>
					<el-table-column prop="status" label="状态" width="160">
						<template #default="{ row }">
							<el-select v-if="row.editing" v-model="row.status" size="small">
								<el-option label="启用" value="启用" /><el-option label="停用" value="停用" />
							</el-select>
							<span v-else>{{ row.status }}</span>
						</template>
					</el-table-column>
					<el-table-column label="操作" width="180">
						<template #default="{ row }">
							<template v-if="row.editing">
								<el-button size="small" type="primary" @click="saveRow(row)">保存</el-button>
								<el-button size="small" @click="cancelRow(row)">取消</el-button>
							</template>
							<el-button v-else size="small" @click="row.editing = true">编辑</el-button>
						</template>
					</el-table-column>
				</el-table>
			</el-tab-pane>

			<!-- ⑥ WeaSortable 列表拖拽排序（原生 HTML5） -->
			<el-tab-pane label="拖拽排序" name="drag">
				<p class="tip">WeaSortable → HTML5 drag 事件（零依赖；生产可换 vue-draggable-plus）</p>
				<div class="drag-list">
					<div v-for="(item, i) in dragList" :key="item" class="drag-item" draggable="true"
						@dragstart="onDragStart(i)" @dragover.prevent @drop="onDrop(i)">
						<el-icon><ele-Rank /></el-icon> {{ item }}
					</div>
				</div>
			</el-tab-pane>

			<!-- ⑦ WeaTools.viewer 图片预览（el-image 内置） -->
			<el-tab-pane label="图片预览" name="viewer">
				<p class="tip">WeaTools.viewer → el-image preview-src-list（点开可放大/左右切换，等价 viewer）</p>
				<el-image v-for="(u, i) in demoImgs" :key="i" :src="u" :preview-src-list="demoImgs" :initial-index="i" fit="cover" style="width: 100px; height: 100px; margin-right: 8px" />
				<p class="tip">上方图片为 element-plus 官网示例图（外网可达时显示）。</p>
			</el-tab-pane>
		</el-tabs>

		<!-- 右键菜单浮层 -->
		<div v-if="ctx.visible" class="ctx-mask" @click="ctx.visible = false" @contextmenu.prevent="ctx.visible = false">
			<ul class="ctx-menu" :style="{ left: ctx.x + 'px', top: ctx.y + 'px' }">
				<li @click="ctxAction('查看')">查看「{{ ctx.row?.name }}」</li>
				<li @click="ctxAction('编辑')">编辑</li>
				<li @click="ctxAction('复制')">复制名称</li>
				<li class="danger" @click="ctxAction('删除')">删除</li>
			</ul>
		</div>

		<!-- 水印层 -->
		<div v-if="watermarkOn" class="watermark-layer" :style="{ backgroundImage: `url(${watermarkData})` }" />

		<!-- 页面引导 -->
		<el-tour v-model="tourOpen">
			<el-tour-step target="#wea-header" title="页面头部" description="这里控制引导与水印开关。" />
			<el-tour-step target="#wea-tabs" title="组件演示区" description="每个页签对应一个泛微组件的替代方案。" />
		</el-tour>
	</div>
</template>

<script setup lang="ts" name="weaDemo">
import { computed, onMounted, reactive, ref, watch } from 'vue';
import { ElMessage } from 'element-plus';
import { VueCropper } from 'vue-cropper';
import 'vue-cropper/dist/index.css';

/**
 * 泛微云商店组件 → element-plus 替代 Demo（零新依赖）。
 * 对应关系见 docs/统一认证框架设计/ 之外的口径：
 *   WeaRightMenu 右键菜单 · WeaCron Cron · WeaImageCropper 裁剪(vue-cropper已装)
 *   WeaNewScrollPagination 滚动分页 · WeaTableEditable 可编辑表格
 *   WeaSortable 拖拽 · WeaTools.viewer 图片预览 · WeaIntro 引导(el-tour) · WeaTools.watermark 水印
 */
const activeTab = ref('menu');

// ── ① 右键菜单 ──────────────────────────────
const rows = reactive([
	{ name: 'DMS 数据管理系统', owner: '王柏景', status: '启用' },
	{ name: '内部系统 A', owner: '张三', status: '停用' },
	{ name: '内部系统 B', owner: '李四', status: '启用' },
]);
const ctx = reactive<{ visible: boolean; x: number; y: number; row: any }>({ visible: false, x: 0, y: 0, row: null });
const onRowContextMenu = (row: any, _col: any, ev: MouseEvent) => {
	ctx.row = row;
	ctx.x = Math.min(ev.clientX, window.innerWidth - 140);
	ctx.y = Math.min(ev.clientY, window.innerHeight - 180);
	ctx.visible = true;
};
const ctxAction = (action: string) => {
	ElMessage.info(`${action}：${ctx.row?.name}`);
	ctx.visible = false;
};

// ── ② Cron 生成器（基础版）────────────────────
const cron = reactive({ min: '0', hour: '*/1', day: '*', month: '*', week: '*' });
const cronOpts = (start: number, end: number) => ['*', ...Array.from({ length: end - start + 1 }, (_, i) => String(start + i))];
const cronExpr = computed(() => `${cron.min} ${cron.hour} ${cron.day} ${cron.month} ${cron.week}`);

// ── ③ 图片裁剪（vue-cropper，依赖已装）─────────
const fileRef = ref<HTMLInputElement>();
const cropperRef = ref();
const cropImg = ref('');
const cropResult = ref('');
const onPickImage = (ev: Event) => {
	const file = (ev.target as HTMLInputElement).files?.[0];
	if (!file) return;
	const reader = new FileReader();
	reader.onload = () => {
		cropImg.value = String(reader.result);
		cropResult.value = '';
	};
	reader.readAsDataURL(file);
};
const doCrop = () => {
	cropperRef.value?.getCropData((data: string) => {
		cropResult.value = data;
		ElMessage.success('裁剪完成');
	});
};

// ── ④ 滚动分页 ──────────────────────────────
const scrollList = ref<number[]>([]);
const scrollLoading = ref(false);
const scrollDone = ref(false);
const loadMore = () => {
	if (scrollLoading.value || scrollDone.value) return;
	scrollLoading.value = true;
	setTimeout(() => {
		const base = scrollList.value.length;
		for (let i = base + 1; i <= base + 20; i++) scrollList.value.push(i);
		scrollLoading.value = false;
		if (scrollList.value.length >= 100) scrollDone.value = true;
	}, 300);
};
onMounted(loadMore);

// ── ⑤ 可编辑表格 ──────────────────────────────
const editRows = reactive([
	{ name: '系统 A', status: '启用', editing: false, bak: {} as Record<string, any> },
	{ name: '系统 B', status: '停用', editing: false, bak: {} as Record<string, any> },
]);
const saveRow = (row: any) => {
	row.editing = false;
	ElMessage.success('已保存');
};
const cancelRow = (row: any) => {
	Object.assign(row, row.bak);
	row.editing = false;
};
// 进入编辑前自动备份，取消时还原
watch(editRows, (rowsNow) => {
	for (const r of rowsNow) {
		if (r.editing && Object.keys(r.bak).length === 0) r.bak = { name: r.name, status: r.status };
		if (!r.editing) r.bak = {};
	}
}, { deep: true });

// ── ⑥ 拖拽排序（原生 HTML5）───────────────────
const dragList = ref(['数据管理', '知识库', '流程中心', '报表中心', '消息中心']);
const dragIndex = ref(-1);
const onDragStart = (i: number) => (dragIndex.value = i);
const onDrop = (i: number) => {
	if (dragIndex.value < 0 || dragIndex.value === i) return;
	const [item] = dragList.value.splice(dragIndex.value, 1);
	dragList.value.splice(i, 0, item);
	dragIndex.value = -1;
};

// ── ⑦ 图片预览 ────────────────────────────────
const demoImgs = [
	'https://element-plus.org/images/yuan.jpg',
	'https://element-plus.org/images/tuya.jpg',
	'https://element-plus.org/images/mountain.jpg',
];

// ── ⑧ 水印 ────────────────────────────────────
const watermarkOn = ref(false);
const watermarkText = ref('王柏景-2026');
const watermarkData = computed(() => {
	const canvas = document.createElement('canvas');
	canvas.width = 320;
	canvas.height = 200;
	const g = canvas.getContext('2d')!;
	g.rotate((-18 * Math.PI) / 180);
	g.font = '16px sans-serif';
	g.fillStyle = 'rgba(0, 0, 0, 0.08)';
	g.fillText(watermarkText.value || '水印', 40, 120);
	return canvas.toDataURL();
});

// ── ⑨ 页面引导（el-tour）──────────────────────
const tourOpen = ref(false);
const startTour = () => (tourOpen.value = true);
</script>

<style scoped lang="scss">
.wea-demo {
	padding: 20px;
	.wea-demo-header {
		display: flex;
		align-items: center;
		gap: 12px;
		margin-bottom: 16px;
		h3 {
			margin: 0 24px 0 0;
			font-size: 18px;
		}
	}
	.tip {
		margin: 0 0 12px;
		font-size: 13px;
		color: #909399;
	}
}
.cron-row {
	display: flex;
	align-items: center;
	gap: 8px;
	.cron-label {
		font-size: 13px;
		color: #909399;
	}
}
.cropper-row {
	display: flex;
	gap: 24px;
	align-items: flex-start;
	.cropper-box {
		width: 320px;
		height: 240px;
	}
	.cropper-result {
		img {
			max-width: 200px;
			max-height: 200px;
			border: 1px dashed #dcdfe6;
		}
	}
}
.scroll-box {
	height: 320px;
	overflow: auto;
	border: 1px solid #ebeef5;
	border-radius: 4px;
	padding: 8px 16px;
	.scroll-item {
		padding: 8px 0;
		border-bottom: 1px solid #f2f3f5;
	}
}
.drag-list {
	width: 360px;
	.drag-item {
		display: flex;
		align-items: center;
		gap: 8px;
		padding: 10px 14px;
		margin-bottom: 8px;
		background: #f5f7fa;
		border: 1px solid #ebeef5;
		border-radius: 4px;
		cursor: grab;
		&:active {
			cursor: grabbing;
		}
	}
}
.ctx-mask {
	position: fixed;
	inset: 0;
	z-index: 2000;
}
.ctx-menu {
	position: fixed;
	z-index: 2001;
	margin: 0;
	padding: 6px 0;
	width: 140px;
	background: #fff;
	border-radius: 6px;
	box-shadow: 0 4px 16px rgba(0, 0, 0, 0.15);
	list-style: none;
	li {
		padding: 8px 16px;
		font-size: 13px;
		cursor: pointer;
		&:hover {
			background: #f5f7fa;
		}
		&.danger {
			color: #f56c6c;
		}
	}
}
.watermark-layer {
	position: fixed;
	inset: 0;
	z-index: 1999;
	pointer-events: none;
	background-repeat: repeat;
}
</style>
