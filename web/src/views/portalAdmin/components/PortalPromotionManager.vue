<template>
	<el-button @click="open">门户运营</el-button>
	<PageDialog
		v-model="visible"
		:title="editing ? '编辑门户投放' : '门户运营'"
		width="900px"
		:show-close="!busy"
		:close-on-press-escape="!busy"
		:close-on-click-modal="!busy"
	>
		<PageState v-if="loading" kind="loading" title="正在加载投放" />
		<el-alert v-if="error" :title="error" type="error" :closable="false" />
		<template v-if="!loading && !editing">
			<PageToolbar label="投放列表操作">
				<el-input v-model="newTitle" maxlength="64" placeholder="投放名称" aria-label="新投放名称" />
				<el-button type="primary" :loading="busy" @click="create">新建投放</el-button>
				<el-button :disabled="busy" @click="load">刷新</el-button>
			</PageToolbar>
			<PageTable :rows="items" label="门户投放" border>
				<el-table-column prop="title" label="投放" min-width="140" />
				<el-table-column label="形式" width="78"
					><template #default="{ row }">{{ row.mode === 'dialog' ? '弹窗' : '飘窗' }}</template></el-table-column
				>
				<el-table-column label="状态" width="100"
					><template #default="{ row }"><el-tag size="small" :type="runtimeStatusType(row.runtime_status.code)">{{ row.runtime_status.label }}</el-tag></template></el-table-column
				>
				<el-table-column label="运营回执" min-width="150">
					<template #default="{ row }">
						<div>{{ row.metrics.displayed }} 次展示 · {{ row.metrics.dismissed }} 次关闭</div>
						<small class="promotion-runtime-last">最近展示：{{ formatMetricTime(row.metrics.last_displayed_at) }}</small>
						<small v-if="row.runtime_status.reason" class="promotion-runtime-reason">{{ row.runtime_status.reason }}</small>
					</template>
				</el-table-column>
				<el-table-column label="操作" width="82"
					><template #default="{ row }"><el-button link type="primary" @click="edit(row.id)">编辑</el-button></template></el-table-column
				>
			</PageTable>
		</template>
		<el-form v-if="editing" :disabled="busy" :model="editing.draft" label-position="top" class="promotion-form">
			<div class="promotion-form__grid">
				<el-form-item label="投放标题"><el-input v-model="editing.draft.title" maxlength="64" aria-label="投放标题" /></el-form-item>
				<el-form-item label="展示形式">
					<el-radio-group v-model="editing.draft.mode">
						<el-radio value="dialog">弹窗</el-radio><el-radio value="floating">固定飘窗</el-radio>
					</el-radio-group>
				</el-form-item>
				<el-form-item label="位置">
					<el-select v-model="editing.draft.position.preset" aria-label="弹窗位置">
						<el-option v-for="preset in presets" :key="preset.value" :value="preset.value" :label="preset.label" />
					</el-select>
				</el-form-item>
				<el-form-item label="宽度（px）"
					><el-input-number v-model="editing.draft.position.width" :min="240" :max="960" :step="20" aria-label="投放宽度"
				/></el-form-item>
				<template v-if="editing.draft.position.preset === 'custom'">
					<el-form-item label="水平位置（左 0% · 右 100%）"
						><el-input-number v-model="editing.draft.position.x" :min="0" :max="100" aria-label="水平位置"
					/></el-form-item>
					<el-form-item label="垂直位置（上 0% · 下 100%）"
						><el-input-number v-model="editing.draft.position.y" :min="0" :max="100" aria-label="垂直位置"
					/></el-form-item>
				</template>
			</div>
			<el-divider content-position="left">图文内容</el-divider>
			<fieldset v-for="(block, index) in editing.draft.blocks" :key="index" class="promotion-form__block" :disabled="busy">
				<legend>{{ index + 1 }} · {{ block.kind === 'text' ? '文字' : '图片' }}</legend>
				<PromotionTextEditor v-if="block.kind === 'text'" v-model="block.ops" :disabled="busy" />
				<template v-else>
					<el-form-item label="选择图片">
						<el-select v-model="block.image_id" placeholder="选择已上传图片" aria-label="选择投放图片" placement="top-start">
							<el-option v-for="image in editing.images" :key="image.id" :value="image.id" :label="image.name" />
						</el-select>
					</el-form-item>
					<input type="file" accept="image/png,image/jpeg,image/webp" aria-label="上传投放图片" @change="upload(block, $event)" />
					<div class="promotion-form__asset-actions">
						<el-button size="small" @click="openGalleryPicker(block)">从图库选择</el-button>
						<el-tag v-if="selectedImage(block)?.source === 'gallery'" size="small" type="info">共享图库素材</el-tag>
					</div>
					<el-form-item label="图片说明"
						><el-input v-model="block.alt" maxlength="150" placeholder="简述图片内容" aria-label="图片说明"
					/></el-form-item>
				</template>
				<PageTableActions label="内容块操作">
					<el-button size="small" :disabled="index === 0" @click="move(index, -1)">上移</el-button>
					<el-button size="small" :disabled="index === editing.draft.blocks.length - 1" @click="move(index, 1)">下移</el-button>
					<el-button size="small" link type="danger" @click="editing.draft.blocks.splice(index, 1)">移除</el-button>
				</PageTableActions>
			</fieldset>
			<PageTableActions label="添加内容块">
				<el-button size="small" :disabled="editing.draft.blocks.length >= 10" @click="editing.draft.blocks.push({ kind: 'text', ops: [] })"
					>添加文字</el-button
				>
				<el-button
					size="small"
					:disabled="editing.draft.blocks.length >= 10 || imageCount >= 4"
					@click="editing.draft.blocks.push({ kind: 'image', image_id: null, alt: '' })"
					>添加图片</el-button
				>
			</PageTableActions>
			<el-collapse v-if="unusedImages.length">
				<el-collapse-item title="未选用图片">
					<div v-for="image in unusedImages" :key="image.id" class="promotion-form__image-row">
						<span>{{ image.name }}</span
						><el-button size="small" link type="danger" @click="removeImage(image.id)">删除</el-button>
					</div>
				</el-collapse-item>
			</el-collapse>
			<el-divider content-position="left">投放规则</el-divider>
			<div class="promotion-form__grid">
				<el-form-item label="投放页面">
					<el-select v-model="editing.draft.pages" multiple collapse-tags aria-label="投放页面"
						><el-option v-for="page in pages" :key="page.code" :value="page.code" :label="page.name"
					/></el-select>
				</el-form-item>
				<el-form-item label="受众范围">
					<el-select v-model="editing.draft.scope_type" aria-label="受众范围" @change="audienceChanged">
						<el-option :value="3" label="所有登录用户" /><el-option :value="1" label="指定角色" /><el-option :value="2" label="指定部门及下级" />
					</el-select>
				</el-form-item>
				<el-form-item v-if="editing.draft.scope_type !== 3" label="受众对象">
					<el-select
						v-model="editing.draft.target_ids"
						multiple
						filterable
						collapse-tags
						aria-label="受众对象"
						placement="top-start"
						:loading="audienceLoading"
					>
						<el-option v-for="row in audiences" :key="row.id" :value="row.id" :label="row.name" />
					</el-select>
					<el-button v-if="audienceFailed" link type="primary" @click="loadAudiences">重新加载对象</el-button>
				</el-form-item>
				<el-form-item label="展示频率">
					<el-select v-model="editing.draft.frequency" aria-label="展示频率"
						><el-option value="once" label="每人每版一次" /><el-option value="daily" label="每人每天一次"
					/></el-select>
				</el-form-item>
				<el-form-item label="开始时间（留空立即生效）"
					><el-date-picker v-model="editing.draft.starts_at" type="datetime" value-format="YYYY-MM-DDTHH:mm:ssZ"
				/></el-form-item>
				<el-form-item label="结束时间（留空持续展示）"
					><el-date-picker v-model="editing.draft.ends_at" type="datetime" value-format="YYYY-MM-DDTHH:mm:ssZ"
				/></el-form-item>
				<el-form-item label="优先级"><el-input-number v-model="editing.draft.priority" :min="0" :max="100" aria-label="投放优先级" /></el-form-item>
				<el-form-item label="点击动作">
					<el-select v-model="actionKey" clearable filterable placeholder="无动作（仅展示）" aria-label="投放点击动作">
						<el-option
							v-for="option in actionOptions"
							:key="`${option.kind}:${option.id}`"
							:value="`${option.kind}:${option.id}`"
							:label="`${actionKindLabel(option.kind)} · ${option.name}`"
						/>
					</el-select>
				</el-form-item>
				<el-form-item v-if="editing.draft.action" label="按钮文字">
					<el-input v-model="editing.draft.action.label" maxlength="32" placeholder="留空使用入口名称" aria-label="投放按钮文字" />
				</el-form-item>
			</div>
		</el-form>
		<template v-if="editing" #footer>
			<PageTableActions label="投放操作" :disabled="busy">
				<el-button @click="backToList">返回列表</el-button>
				<el-button @click="preview = true">预览</el-button>
				<el-button v-if="editing.enabled" type="warning" plain @click="changeState('disable')">停用</el-button>
				<el-button @click="save">保存草稿</el-button>
				<el-button type="primary" @click="changeState('publish')">发布当前内容</el-button>
			</PageTableActions>
		</template>
	</PageDialog>
	<PromotionPanel
		v-if="editing && preview"
		:model-value="preview"
		:content="previewContent"
		:id="editing.id"
		page="home"
		:version="0"
		preview
		@dismiss="preview = false"
	/>
	<el-dialog v-model="galleryVisible" title="选择门户素材" width="min(760px, calc(100vw - 32px))" append-to-body>
		<PageToolbar label="图库素材筛选">
			<el-input v-model="gallerySearch" clearable placeholder="搜索标题、相册、标签" aria-label="搜索图库素材" @keyup.enter="loadGalleryAssets" />
			<el-button type="primary" :loading="galleryLoading" @click="loadGalleryAssets">搜索</el-button>
		</PageToolbar>
		<PageState v-if="galleryLoading" kind="loading" title="正在加载图库素材" />
		<PageState v-else-if="!galleryAssets.length" title="暂无可用门户素材" description="请先在公开图库中维护图片，或调整搜索条件。" />
		<el-table v-else :data="galleryAssets" border max-height="420" aria-label="图库素材列表">
			<el-table-column label="预览" width="84">
				<template #default="{ row }"><img v-if="row.thumbnail_url" :src="row.thumbnail_url" :alt="row.alt_text || row.title" class="promotion-gallery-thumb" /></template>
			</el-table-column>
			<el-table-column prop="title" label="素材" min-width="180" show-overflow-tooltip />
			<el-table-column prop="album_name" label="相册" min-width="140" show-overflow-tooltip />
			<el-table-column label="操作" width="92" fixed="right">
				<template #default="{ row }"><el-button link type="primary" :disabled="busy" @click="selectGalleryAsset(row)">选用</el-button></template>
			</el-table-column>
		</el-table>
	</el-dialog>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import PageDialog from '/@/components/page/PageDialog.vue';
import PageState from '/@/components/page/PageState.vue';
import PageTable from '/@/components/page/PageTable.vue';
import PageToolbar from '/@/components/page/PageToolbar.vue';
import PageTableActions from '/@/components/page/PageTableActions.vue';
import { request } from '/@/utils/service';
import { unwrapList } from '/@/api/portal';
import {
	changePromotionState,
	createPromotion,
	deletePromotionImage,
	getPromotion,
	linkPromotionImage,
	listPromotionAssets,
	listPromotions,
	savePromotion,
	uploadPromotionImage,
	type PromotionBlock,
	type PromotionActionOption,
	type PromotionDetail,
	type PromotionGalleryAsset,
	type PromotionPreset,
	type PromotionSummary,
} from '/@/api/portalPromotions';
import PromotionPanel from '/@/views/portalHome/promotions/PromotionPanel.vue';
import PromotionTextEditor from './PromotionTextEditor.vue';

const presets: { value: PromotionPreset; label: string }[] = [
	{ value: 'center', label: '居中' },
	{ value: 'top-left', label: '左上' },
	{ value: 'top', label: '顶部居中' },
	{ value: 'top-right', label: '右上' },
	{ value: 'left', label: '左侧居中' },
	{ value: 'right', label: '右侧居中' },
	{ value: 'bottom-left', label: '左下' },
	{ value: 'bottom', label: '底部居中' },
	{ value: 'bottom-right', label: '右下' },
	{ value: 'custom', label: '自定义百分比' },
];
const visible = ref(false),
	loading = ref(false),
	busy = ref(false),
	preview = ref(false),
	error = ref(''),
	newTitle = ref('');
const editing = ref<PromotionDetail>();
const items = ref<PromotionSummary[]>([]);
const pages = ref<{ code: string; name: string }[]>([]);
const actionOptions = ref<PromotionActionOption[]>([]);
const galleryVisible = ref(false),
	galleryLoading = ref(false),
	gallerySearch = ref(''),
	galleryAssets = ref<PromotionGalleryAsset[]>([]),
	galleryBlock = ref<Extract<PromotionBlock, { kind: 'image' }>>();
const audiences = ref<{ id: number; name: string }[]>([]);
const audienceLoading = ref(false),
	audienceFailed = ref(false);
let audienceRequest = 0;
const imageCount = computed(() => editing.value?.draft.blocks.filter((block) => block.kind === 'image').length || 0);
const unusedImages = computed(
	() =>
		editing.value?.images.filter((image) => !editing.value?.draft.blocks.some((block) => block.kind === 'image' && block.image_id === image.id)) || []
);
const actionKey = computed({
	get: () => {
		const action = editing.value?.draft.action;
		return action ? `${action.kind}:${action.id}` : '';
	},
	set: (value: string) => {
		if (!editing.value) return;
		if (!value) {
			editing.value.draft.action = null;
			return;
		}
		const option = actionOptions.value.find((item) => `${item.kind}:${item.id}` === value);
		const previous = editing.value.draft.action;
		const label = previous && `${previous.kind}:${previous.id}` === value ? previous.label || '' : '';
		editing.value.draft.action = option ? { kind: option.kind, id: option.id, label } : null;
	},
});
const previewContent = computed(() => {
	const draft = editing.value?.draft;
	if (!draft) return { title: '', mode: 'dialog' as const, position: { preset: 'center' as const, x: 50, y: 50, width: 480 }, blocks: [], ends_at: null, action: null };
	const action = draft.action ? actionOptions.value.find((item) => item.kind === draft.action?.kind && item.id === draft.action?.id) : null;
	return { ...draft, action: action ? { ...action, label: draft.action?.label || action.name } : null };
});

function selectedImage(block: Extract<PromotionBlock, { kind: 'image' }>) {
	return editing.value?.images.find((image) => image.id === block.image_id);
}

function actionKindLabel(kind: PromotionActionOption['kind']) {
	return kind === 'topic' ? '专题' : kind === 'menu' ? '系统菜单' : kind === 'app' ? '登记应用' : '通知公告';
}

function runtimeStatusType(code: PromotionSummary['runtime_status']['code']) {
	if (code === 'active') return 'success';
	if (code === 'expired' || code === 'asset_unavailable' || code === 'invalid_schedule') return 'danger';
	if (code === 'scheduled') return 'warning';
	return 'info';
}

function formatMetricTime(value: string | null) {
	if (!value) return '尚未展示';
	const date = new Date(value);
	return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

async function load() {
	loading.value = true;
	error.value = '';
	try {
		const { data } = await listPromotions();
		items.value = data.items;
		pages.value = data.pages;
		actionOptions.value = data.action_options || [];
	} catch {
		error.value = '投放列表加载失败，请刷新重试。';
	} finally {
		loading.value = false;
	}
}
function open() {
	visible.value = true;
	editing.value = undefined;
	preview.value = false;
	void load();
}
function backToList() {
	editing.value = undefined;
	galleryVisible.value = false;
	audienceRequest++;
	void load();
}
async function create() {
	if (busy.value || !newTitle.value.trim()) {
		if (!busy.value) error.value = '请输入投放名称。';
		return;
	}
	await run(async () => {
		editing.value = (await createPromotion(newTitle.value.trim())).data;
		actionOptions.value = editing.value.action_options || actionOptions.value;
		newTitle.value = '';
	});
}
async function edit(id: number) {
	await run(async () => {
		editing.value = (await getPromotion(id)).data;
		actionOptions.value = editing.value.action_options || actionOptions.value;
		void loadAudiences();
	});
}
async function loadAudiences() {
	const sequence = ++audienceRequest;
	const scope = editing.value?.draft.scope_type;
	audiences.value = [];
	audienceFailed.value = false;
	audienceLoading.value = scope === 1 || scope === 2;
	if (!audienceLoading.value) return;
	try {
		const result = await request({ url: scope === 1 ? '/api/system/role/all_role/' : '/api/system/dept/all_dept/', method: 'get' });
		if (sequence === audienceRequest) audiences.value = unwrapList(result);
	} catch {
		if (sequence === audienceRequest) audienceFailed.value = true;
	} finally {
		if (sequence === audienceRequest) audienceLoading.value = false;
	}
}
function audienceChanged() {
	if (editing.value) editing.value.draft.target_ids = [];
	void loadAudiences();
}
function move(index: number, delta: number) {
	const blocks = editing.value?.draft.blocks;
	if (!blocks || index + delta < 0 || index + delta >= blocks.length) return;
	const [block] = blocks.splice(index, 1);
	blocks.splice(index + delta, 0, block);
}
async function run(action: () => Promise<void>) {
	if (busy.value) return;
	busy.value = true;
	error.value = '';
	try {
		await action();
	} catch (cause: unknown) {
		const failure = cause as { message?: string; msg?: string; response?: { status?: number } };
		error.value =
			failure.response?.status === 409
				? '操作冲突。请确认图片引用或重新打开投放后再试。'
				: failure.msg || failure.message || '操作失败，请检查配置后重试。';
		ElMessage.warning(error.value);
	} finally {
		busy.value = false;
	}
}
async function upload(block: Extract<PromotionBlock, { kind: 'image' }>, event: Event) {
	const input = event.target as HTMLInputElement;
	const file = input.files?.[0];
	input.value = '';
	const target = editing.value;
	if (!file || !target) return;
	if (file.size > 2 * 1024 * 1024) {
		ElMessage.warning('图片不能超过 2 MB');
		return;
	}
	await run(async () => {
		const { data } = await uploadPromotionImage(target.id, file);
		target.images.unshift(data);
		block.image_id = data.id;
	});
}
async function openGalleryPicker(block: Extract<PromotionBlock, { kind: 'image' }>) {
	galleryBlock.value = block;
	galleryVisible.value = true;
	await loadGalleryAssets();
}
async function loadGalleryAssets() {
	galleryLoading.value = true;
	try {
		galleryAssets.value = (await listPromotionAssets(gallerySearch.value)).data.items;
	} catch (cause: unknown) {
		const failure = cause as { message?: string; msg?: string };
		ElMessage.warning(failure.msg || failure.message || '图库素材加载失败，请重试');
	} finally {
		galleryLoading.value = false;
	}
}
async function selectGalleryAsset(asset: PromotionGalleryAsset) {
	const target = editing.value;
	const block = galleryBlock.value;
	if (!target || !block) return;
	await run(async () => {
		const { data } = await linkPromotionImage(target.id, asset.id);
		if (!target.images.some((image) => image.id === data.id)) target.images.unshift(data);
		block.image_id = data.id;
		galleryVisible.value = false;
	});
}
async function removeImage(id: number) {
	const target = editing.value;
	if (!target) return;
	await run(async () => {
		await deletePromotionImage(target.id, id);
		target.images = target.images.filter((image) => image.id !== id);
	});
}
async function persist(target: PromotionDetail) {
	editing.value = (await savePromotion(target.id, target.version, target.draft)).data;
}
async function save() {
	const target = editing.value;
	if (target)
		await run(async () => {
			await persist(target);
			ElMessage.success('草稿已保存');
		});
}
async function changeState(operation: 'publish' | 'disable') {
	const target = editing.value;
	if (!target || busy.value) return;
	try {
		await ElMessageBox.confirm(
			operation === 'publish' ? '保存并发布当前内容？符合条件的员工进入门户时会看到新版。' : '立即停止后续投放？',
			operation === 'publish' ? '发布投放' : '停用投放',
			{ confirmButtonText: operation === 'publish' ? '发布' : '停用', cancelButtonText: '取消' }
		);
	} catch {
		return;
	}
	await run(async () => {
		if (operation === 'publish') await persist(target);
		const { data } = await changePromotionState(target.id, editing.value?.version || target.version, operation);
		editing.value = operation === 'disable' ? { ...data, draft: target.draft } : data;
		ElMessage.success(operation === 'publish' ? '投放已发布' : '投放已停用');
	});
}
</script>

<style scoped lang="scss">
.promotion-form__grid {
	display: grid;
	grid-template-columns: repeat(auto-fit, minmax(min(100%, 15rem), 1fr));
	column-gap: var(--dms-space-4);
}
.promotion-form__block {
	min-inline-size: 0;
	margin: var(--dms-space-2) 0 var(--dms-space-4);
	padding: var(--dms-space-3);
	border: 1px solid var(--dms-line);
	border-radius: var(--dms-radius-md);
}
.promotion-form__block input[type='file'] {
	max-width: 100%;
}
.promotion-form__asset-actions {
	display: flex;
	align-items: center;
	flex-wrap: wrap;
	gap: var(--dms-space-2);
	margin-top: var(--dms-space-2);
}
.promotion-gallery-thumb {
	display: block;
	width: 48px;
	height: 48px;
	object-fit: cover;
	border-radius: var(--dms-radius-sm);
}
.promotion-form__block .dms-page-table-actions {
	margin-top: var(--dms-space-2);
}
.promotion-form__image-row {
	display: flex;
	align-items: center;
	gap: var(--dms-space-2);
	overflow-wrap: anywhere;
}
.promotion-runtime-last,
.promotion-runtime-reason {
	display: block;
	margin-top: 2px;
	color: var(--el-text-color-secondary);
	line-height: 1.35;
	overflow-wrap: anywhere;
}
</style>
