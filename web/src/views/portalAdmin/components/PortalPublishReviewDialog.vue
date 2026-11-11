<template>
	<PageDialog
		:model-value="modelValue"
		title="发布前检查"
		width="960px"
		:close-on-click-modal="!posting"
		:close-on-press-escape="!posting"
		:show-close="!posting"
		:before-close="close"
		@update:model-value="$emit('update:modelValue', $event)"
	>
		<el-alert
			title="检查已保存草稿，冻结 Schema、默认外壳和运行版本。权限与上下架实时生效；业务数据、文件和代码部署分别管理版本。"
			type="info"
			:closable="false"
		/>
		<PageState v-if="loading" kind="loading" title="正在检查草稿与组件契约" />
		<PageState v-else-if="failed" kind="error" title="发布检查加载失败" action-label="重新检查" @action="review" />
		<template v-else-if="report">
			<p class="publish-summary" role="status">
				共 {{ report.summary.instances }} 个实例，{{ report.summary.binding_changes }} 个契约绑定变化，{{ report.summary.deleted }} 个移除项
			</p>
			<el-alert v-if="blocking.length" :title="`存在 ${blocking.length} 项问题，暂不能发布`" type="error" :closable="false" />
			<ul v-if="blocking.length">
				<li v-for="(message, index) in blocking.slice(0, 20)" :key="index">{{ message }}</li>
			</ul>
			<el-alert v-if="stale" title="检查后配置已变化，请重新检查并确认" type="warning" :closable="false" />
			<el-alert v-if="report.warnings.length" :title="report.warnings.join('；')" type="warning" :closable="false" />
			<PageTable :rows="report.items" label="发布契约检查" border class="publish-items">
				<el-table-column prop="title" label="卡片" min-width="150" show-overflow-tooltip />
				<el-table-column prop="type" label="类型" min-width="150" show-overflow-tooltip />
				<el-table-column label="运行版本" width="95"
					><template #default="{ row }">v{{ row.component_version }}</template></el-table-column
				>
				<el-table-column label="契约指纹" min-width="130"
					><template #default="{ row }">{{ row.revision?.slice(0, 12) || '—' }}</template></el-table-column
				>
				<el-table-column label="检查结果" min-width="180"
					><template #default="{ row }">{{
						row.deleted
							? '移除'
							: row.errors.length
							? row.errors[0]
							: row.placeholder
							? '占位，启用前须检查'
							: row.contract_changed
							? '发布时冻结新契约'
							: '契约保持'
					}}</template></el-table-column
				>
			</PageTable>
			<el-input v-model="note" type="textarea" :rows="2" maxlength="255" placeholder="发布说明（选填）" aria-label="发布说明" />
		</template>
		<template #footer>
			<el-button :disabled="posting" @click="close()">取消</el-button>
			<el-button v-if="!failed" :disabled="posting" :loading="loading" @click="review">重新检查</el-button>
			<el-button type="primary" :disabled="!report || loading || failed || !!blocking.length || stale" :loading="posting" @click="publish"
				>确认发布</el-button
			>
		</template>
	</PageDialog>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { ElMessage } from 'element-plus';
import PageDialog from '/@/components/page/PageDialog.vue';
import PageState from '/@/components/page/PageState.vue';
import PageTable from '/@/components/page/PageTable.vue';
import { publishPortalDraft, reviewPortalDraft, type PortalPublishReview } from '/@/api/portal';
import { supportsWidgetRuntime } from '/@/views/portalHome/widgets/registry';

const props = withDefaults(defineProps<{ modelValue: boolean; pageCode?: string }>(), { pageCode: 'home' });
const emit = defineEmits<{ (e: 'update:modelValue', value: boolean): void; (e: 'published'): void; (e: 'busy', value: boolean): void }>();
const report = ref<PortalPublishReview>(),
	loading = ref(false),
	failed = ref(false),
	posting = ref(false),
	stale = ref(false),
	note = ref('');
let sequence = 0;
const blocking = computed(() => [
	...(report.value?.errors || []),
	...(report.value?.items || [])
		.filter((item) => item.runnable && !supportsWidgetRuntime(item.type, item.component_version))
		.map((item) => `${item.title}：当前前端未安装对应的组件运行版本`),
]);
async function review() {
	const id = ++sequence;
	loading.value = true;
	failed.value = false;
	stale.value = false;
	report.value = undefined;
	try {
		const response = await reviewPortalDraft(props.pageCode);
		if (id !== sequence) return;
		const data = response.data;
		const messages = (value: unknown): value is string[] => Array.isArray(value) && value.every((item) => typeof item === 'string');
		if (
			!data ||
			!Array.isArray(data.items) ||
			!messages(data.errors) ||
			!messages(data.warnings) ||
			!/^[a-f0-9]{64}$/.test(data.review_token) ||
			typeof data.draft_version !== 'string' ||
			!data.summary ||
			!['instances', 'binding_changes', 'deleted'].every((key) => {
				const count = data.summary[key as keyof typeof data.summary];
				return Number.isInteger(count) && count >= 0;
			}) ||
			!data.items.every(
				(item) =>
					item &&
					typeof item.title === 'string' &&
					typeof item.type === 'string' &&
					typeof item.revision === 'string' &&
					Number.isInteger(item.component_version) &&
					item.component_version > 0 &&
					messages(item.errors) &&
					['enabled', 'runnable', 'placeholder', 'deleted', 'contract_changed'].every((key) => typeof item[key as keyof typeof item] === 'boolean')
			)
		)
			throw new Error('invalid review');
		report.value = data;
	} catch {
		if (id === sequence) failed.value = true;
	} finally {
		if (id === sequence) loading.value = false;
	}
}
async function publish() {
	if (!report.value || posting.value || stale.value || blocking.value.length) return;
	posting.value = true;
	try {
		await publishPortalDraft(props.pageCode, report.value.draft_version, note.value || undefined, report.value.review_token);
		ElMessage.success('门户已发布，组件契约已冻结');
		emit('update:modelValue', false);
		emit('published');
	} catch (error: unknown) {
		const result = error as { code?: number; response?: { status?: number } };
		if (result.code === 409 || result.response?.status === 409) stale.value = true;
		ElMessage.warning('发布未完成，请重新检查后再确认');
	} finally {
		posting.value = false;
	}
}
function close(done?: () => void) {
	if (!posting.value) {
		if (done) done();
		else emit('update:modelValue', false);
	}
}
watch(
	() => props.modelValue,
	(value) => {
		if (value) {
			note.value = '';
			void review();
		} else {
			sequence++;
			loading.value = false;
		}
	},
	{ immediate: true }
);
watch([loading, posting], () => emit('busy', loading.value || posting.value));
onBeforeUnmount(() => {
	sequence++;
});
</script>

<style scoped lang="scss">
.publish-summary {
	color: var(--dms-text-secondary);
	font-size: var(--dms-font-sm);
	margin: var(--dms-space-4) 0;
}
.publish-items {
	margin: var(--dms-space-4) 0;
}
li {
	overflow-wrap: anywhere;
	font-size: var(--dms-font-sm);
	line-height: 1.6;
}
</style>
