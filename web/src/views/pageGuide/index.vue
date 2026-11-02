<template>
	<div class="page-guide-admin">
		<div class="pg-header">
			<h3>页面引导管理</h3>
			<el-button type="primary" @click="openEdit(null)">+ 新建引导</el-button>
		</div>

		<el-table :data="tours" border v-loading="loading" style="width: 100%">
			<el-table-column prop="name" label="名称" min-width="140" />
			<el-table-column prop="code" label="唯一标识" min-width="120" />
			<el-table-column prop="route" label="生效路由" width="120" />
			<el-table-column label="步骤数" width="80">
				<template #default="{ row }">{{ row.steps?.length ?? row.steps_count ?? 0 }}</template>
			</el-table-column>
			<el-table-column label="发布推送" width="110">
				<template #default="{ row }">
					<el-switch :model-value="row.is_enabled" @change="(v) => togglePublish(row, v)" />
				</template>
			</el-table-column>
			<el-table-column label="操作" width="320" fixed="right">
				<template #default="{ row }">
					<el-button size="small" @click="openEdit(row)">编辑</el-button>
					<el-button size="small" type="primary" @click="openSteps(row)">步骤</el-button>
					<el-button size="small" @click="previewTour(row)">预览</el-button>
					<el-button size="small" type="warning" @click="resetTour(row)">重新推送</el-button>
					<el-button size="small" type="danger" @click="removeTour(row)">删除</el-button>
				</template>
			</el-table-column>
		</el-table>

		<!-- 新建/编辑引导 -->
		<el-dialog v-model="editVisible" :title="editForm.id ? '编辑引导' : '新建引导'" width="480px">
			<el-form label-width="90px">
				<el-form-item label="名称"><el-input v-model="editForm.name" placeholder="如：首页新手引导" /></el-form-item>
				<el-form-item label="唯一标识"><el-input v-model="editForm.code" placeholder="如 home_guide" /></el-form-item>
				<el-form-item label="生效路由">
					<el-input v-model="editForm.route" placeholder="前端路由前缀，如 /home、/wea-demo；* = 全局" />
				</el-form-item>
				<el-form-item label="排序"><el-input-number v-model="editForm.sort" :min="1" /></el-form-item>
				<el-form-item label="发布推送">
					<el-switch v-model="editForm.is_enabled" />
					<span class="pg-tip">开启后，未完成的用户进入对应页面即自动弹出</span>
				</el-form-item>
			</el-form>
			<template #footer>
				<el-button @click="editVisible = false">取消</el-button>
				<el-button type="primary" @click="saveTour">保存</el-button>
			</template>
		</el-dialog>

		<!-- 步骤编辑 -->
		<el-dialog v-model="stepsVisible" :title="`步骤编辑：${currentTour?.name || ''}`" width="760px">
			<div v-for="(s, i) in stepForm" :key="i" class="pg-step-item">
				<div class="pg-step-row">
					<div class="pg-step-order">{{ i + 1 }}</div>
					<el-input v-model="s.target" placeholder="CSS 选择器，如 #wea-header" style="width: 200px" />
					<el-input v-model="s.title" placeholder="标题" style="width: 140px" />
					<el-input v-model="s.description" placeholder="说明文字" style="flex: 1" />
					<el-button-group>
						<el-button size="small" :disabled="i === 0" @click="moveStep(i, -1)">↑</el-button>
						<el-button size="small" :disabled="i === stepForm.length - 1" @click="moveStep(i, 1)">↓</el-button>
					</el-button-group>
					<el-button size="small" type="danger" @click="stepForm.splice(i, 1)">删</el-button>
				</div>
				<div class="pg-step-meta">
					<el-tag size="small" :type="s.route ? 'success' : 'info'">{{ s.route || '继承引导路由' }}</el-tag>
					<el-tag v-if="s.anchor_text" size="small" type="warning">文本锚点：{{ s.anchor_text }}</el-tag>
					<el-tag v-if="s.anchor_src" size="small" type="warning">图片锚点：{{ s.anchor_src }}</el-tag>
				</div>
			</div>
			<div class="pg-step-toolbar">
				<el-button @click="stepForm.push({ target: '', title: '', description: '', route: pickRoute, anchor_text: '', anchor_src: '' })">+ 添加步骤</el-button>
				<span class="pg-tip">点选路由：</span>
				<el-input v-model="pickRoute" placeholder="如 /home" style="width: 180px" />
				<el-button type="primary" @click="openPicker">进入点选模式</el-button>
			</div>
			<template #footer>
				<el-button @click="stepsVisible = false">取消</el-button>
				<el-button type="primary" @click="saveSteps">保存步骤</el-button>
			</template>
		</el-dialog>

		<!-- 点选模式：iframe 打开目标页面，点击自动生成选择器 -->
		<el-dialog v-model="pickerVisible" title="点选模式：在页面中按引导顺序点击区域，完成后点浮条上的「完成」" fullscreen>
			<iframe v-if="pickerUrl" :src="pickerUrl" class="pg-picker-frame" />
			<template #footer>
				<el-button @click="pickerVisible = false">关闭</el-button>
			</template>
		</el-dialog>

	</div>
</template>

<script setup lang="ts" name="pageGuideAdmin">
import { onMounted, onUnmounted, reactive, ref, watch } from 'vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import { request } from '/@/utils/service';

/**
 * 页面引导管理页：配置引导流程（步骤 = 元素选择器 + 文案），
 * 发布即推送；「重新推送」清空完成记录；「预览」在当前页渲染 el-tour。
 */
const loading = ref(false);
const tours = ref<any[]>([]);
const editVisible = ref(false);
const stepsVisible = ref(false);
const currentTour = ref<any>(null);
const editForm = reactive<any>({ id: null, name: '', code: '', route: '*', sort: 1, is_enabled: false });
const stepForm = ref<any[]>([]);

const fetchList = async () => {
	loading.value = true;
	try {
		const res: any = await request({ url: '/api/page_guide/tours/', method: 'get', params: { limit: 1000 } });
		const data = res?.data;
		tours.value = Array.isArray(data) ? data : (data?.data || data?.results || []);
	} catch (err: any) {
		ElMessage.error(err.msg || '加载失败');
	} finally {
		loading.value = false;
	}
};

const openEdit = (row: any) => {
	Object.assign(editForm, {
		id: row?.id ?? null, name: row?.name ?? '', code: row?.code ?? '',
		route: row?.route ?? '*', sort: row?.sort ?? 1, is_enabled: row?.is_enabled ?? false,
	});
	editVisible.value = true;
};

const saveTour = async () => {
	if (!editForm.name || !editForm.code) return ElMessage.warning('名称和唯一标识必填');
	try {
		const url = editForm.id ? `/api/page_guide/tours/${editForm.id}/` : '/api/page_guide/tours/';
		await request({
			url,
			method: editForm.id ? 'put' : 'post',
			data: {
				name: editForm.name, code: editForm.code, route: editForm.route,
				sort: editForm.sort, is_enabled: editForm.is_enabled,
			},
		});
		ElMessage.success('已保存');
		editVisible.value = false;
		fetchList();
	} catch (err: any) {
		ElMessage.error(err.msg || '保存失败');
	}
};

const togglePublish = async (row: any, v: boolean) => {
	try {
		await request({ url: `/api/page_guide/tours/${row.id}/`, method: 'put', data: { is_enabled: v } });
		row.is_enabled = v;
		ElMessage.success(v ? '已发布推送' : '已下线');
	} catch (err: any) {
		ElMessage.error(err.msg || '操作失败');
	}
};

const openSteps = (row: any) => {
	currentTour.value = row;
	stepForm.value = (row.steps || []).map((s: any) => ({
		target: s.target, title: s.title, description: s.description,
		route: s.route || '', anchor_text: s.anchor_text || '', anchor_src: s.anchor_src || '',
	}));
	pickRoute.value = row.route && row.route !== '*' ? row.route : '/';
	stepsVisible.value = true;
};

const moveStep = (i: number, delta: number) => {
	const [item] = stepForm.value.splice(i, 1);
	stepForm.value.splice(i + delta, 0, item);
};

const saveSteps = async () => {
	try {
		await request({
			url: `/api/page_guide/tours/${currentTour.value.id}/save_steps/`,
			method: 'post',
			data: { steps: stepForm.value },
		});
		ElMessage.success('步骤已保存');
		stepsVisible.value = false;
		fetchList();
	} catch (err: any) {
		ElMessage.error(err.msg || '保存失败');
	}
};

const previewTour = (row: any) => {
	if (!row.steps?.length) return ElMessage.warning('该引导还没有步骤');
	// 预览在真实目标页面进行（新标签页 + ?guidePreview=<id>），管理页不再本地模拟
	const r = row.route && row.route !== '*' ? row.route : '/';
	window.open(`${location.origin}/#${r}?guidePreview=${row.id}`, '_blank');
};

const resetTour = async (row: any) => {
	await ElMessageBox.confirm(`将清空「${row.name}」的全部完成记录，所有用户将再次看到该引导。继续？`, '重新推送', { type: 'warning' });
	try {
		await request({ url: `/api/page_guide/tours/${row.id}/reset/`, method: 'post' });
		ElMessage.success('已重新推送');
	} catch (err: any) {
		ElMessage.error(err.msg || '操作失败');
	}
};

const removeTour = async (row: any) => {
	await ElMessageBox.confirm(`确认删除「${row.name}」？步骤与完成记录将一并删除。`, '删除', { type: 'warning' });
	try {
		await request({ url: `/api/page_guide/tours/${row.id}/`, method: 'delete' });
		ElMessage.success('已删除');
		fetchList();
	} catch (err: any) {
		ElMessage.error(err.msg || '删除失败');
	}
};

// ── 点选模式（iframe 打开目标页面点选，自动生成选择器）──────────
const pickerVisible = ref(false);
const pickerUrl = ref('');
const pickRoute = ref('/');

const openPicker = () => {
	const r = pickRoute.value.trim() || '/';
	pickerUrl.value = `${location.origin}/#${r}?guidePick=1`;
	pickerVisible.value = true;
};

const applyPicked = (result: any[]) => {
	// 合并：已存在同选择器的步骤保留原文案，新点选的追加为空文案（锚点+路由随行携带）
	const existing = new Map(stepForm.value.map((s: any) => [s.target, s]));
	stepForm.value = result.map((item) => {
		const p = typeof item === 'string' ? { target: item, anchor_text: '', anchor_src: '', route: pickRoute.value } : item;
		return (
			existing.get(p.target) || {
				target: p.target,
				anchor_text: p.anchor_text || '',
				anchor_src: p.anchor_src || '',
				route: p.route || pickRoute.value,
				title: '',
				description: '',
			}
		);
	});
};

const onPickMessage = (ev: MessageEvent) => {
	if (ev.origin !== location.origin || ev.data?.type !== 'page-guide-picked') return;
	// 消费掉 sessionStorage 里的同一份结果，避免轮询重复处理
	sessionStorage.removeItem('pageGuidePickResult');
	pickerVisible.value = false;
	if (ev.data.steps === null) {
		ElMessage.info('已取消点选');
		return;
	}
	applyPicked(ev.data.steps || []);
	ElMessage.success(`已点选 ${(ev.data.steps || []).length} 个步骤，请补充文案后保存`);
};

const processCachedPick = (cached: string) => {
	if (cached === 'null') {
		ElMessage.info('已取消点选');
		return;
	}
	try {
		const arr = JSON.parse(cached);
		applyPicked(Array.isArray(arr) ? arr : []);
		ElMessage.success(`已点选 ${Array.isArray(arr) ? arr.length : 0} 个步骤，请补充文案后保存`);
	} catch {
		ElMessage.warning('点选结果解析失败');
	}
};

// 兜底轮询：postMessage 万一被阻断，iframe 内也总会写 sessionStorage
const pickPoll = ref<any>(null);
watch(pickerVisible, (on) => {
	if (on) {
		pickPoll.value = setInterval(() => {
			const cached = sessionStorage.getItem('pageGuidePickResult');
			if (!cached) return;
			sessionStorage.removeItem('pageGuidePickResult');
			clearInterval(pickPoll.value);
			pickPoll.value = null;
			pickerVisible.value = false;
			processCachedPick(cached);
		}, 500);
	} else if (pickPoll.value) {
		clearInterval(pickPoll.value);
		pickPoll.value = null;
	}
});

onMounted(() => {
	window.addEventListener('message', onPickMessage);
	// 新标签页点选场景的兜底回读
	const cached = sessionStorage.getItem('pageGuidePickResult');
	if (cached) {
		sessionStorage.removeItem('pageGuidePickResult');
		processCachedPick(cached);
	}
	fetchList();
});
onUnmounted(() => window.removeEventListener('message', onPickMessage));
</script>

<style scoped lang="scss">
.page-guide-admin {
	padding: 20px;
	.pg-header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		margin-bottom: 16px;
		h3 {
			margin: 0;
			font-size: 18px;
		}
	}
	.pg-tip {
		margin-left: 10px;
		font-size: 12px;
		color: #909399;
	}
	.pg-step-item {
		margin-bottom: 10px;
	}
	.pg-step-row {
		display: flex;
		align-items: center;
		gap: 8px;
		.pg-step-order {
			width: 24px;
			text-align: center;
			font-size: 13px;
			color: #909399;
		}
	}
	.pg-step-meta {
		display: flex;
		align-items: center;
		gap: 6px;
		flex-wrap: wrap;
		margin: 4px 0 0 32px;
	}
	.pg-step-toolbar {
		display: flex;
		align-items: center;
		gap: 12px;
		margin-top: 12px;
	}
	.pg-picker-frame {
		width: 100%;
		height: calc(100vh - 200px);
		border: 0;
	}
}
</style>
