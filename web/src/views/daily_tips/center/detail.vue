<template>
	<fs-page v-loading="loading">
		<el-page-header @back="goBack">
			<template #content>
				<span class="detail-title">{{ detail?.title || '贴士详情' }}</span>
				<el-tag v-if="detail?.has_override" type="warning" size="small" class="detail-tag">临时调整</el-tag>
			</template>
		</el-page-header>

		<el-card v-if="detail" shadow="never" class="detail-card">
			<el-descriptions :column="2" border size="small" class="detail-meta">
				<el-descriptions-item label="分类">{{ detail.category_label || detail.category }}</el-descriptions-item>
				<el-descriptions-item label="类型">{{ tipTypeLabel(detail.tip_type) }}</el-descriptions-item>
				<el-descriptions-item v-if="detail.publish_start" label="生效开始">{{ detail.publish_start }}</el-descriptions-item>
				<el-descriptions-item v-if="detail.publish_end" label="生效结束">{{ detail.publish_end }}</el-descriptions-item>
			</el-descriptions>

			<div class="structured-section">
				<MealView v-if="detail.category === 'meal'" :data="detail.structured_data" />
				<ShuttleView v-else-if="detail.category === 'shuttle'" :data="detail.structured_data" />
				<RichTextView v-else :html="detail.content" />
			</div>

			<div v-if="detail.content && detail.category !== 'office' && detail.category !== 'other'" class="supplement">
				<h4>补充说明</h4>
				<RichTextView :html="detail.content" />
			</div>
			<div v-else-if="detail.category === 'office' || detail.category === 'other'" class="supplement">
				<h4 v-if="detail.structured_data">正文</h4>
			</div>

			<el-card v-if="detail.overridden_regular" shadow="never" class="regular-card">
				<template #header>常规信息（参考）</template>
				<MealView
					v-if="detail.category === 'meal'"
					:data="detail.overridden_regular.structured_data"
				/>
				<ShuttleView
					v-else-if="detail.category === 'shuttle'"
					:data="detail.overridden_regular.structured_data"
				/>
				<RichTextView v-else :html="detail.overridden_regular.content" />
			</el-card>

			<div v-if="detail.attachments?.length" class="attachments-section">
				<h4>附件</h4>
				<ul class="att-list">
					<li v-for="att in detail.attachments" :key="att.id">
						<span>{{ att.file_name }}</span>
						<el-button
							v-if="canPreview(att)"
							type="primary"
							link
							size="small"
							@click="openPreview(att)"
						>
							在线浏览
						</el-button>
						<el-button type="primary" link size="small" @click="downloadAtt(att)">下载</el-button>
					</li>
				</ul>
			</div>
		</el-card>

		<el-drawer v-model="previewVisible" :title="previewAtt?.file_name || '预览'" size="60%" destroy-on-close>
			<FilePreview
				v-if="previewUrl"
				:src="previewUrl"
				:file-name="previewAtt?.file_name"
				:mime-type="previewAtt?.mime_type"
			/>
		</el-drawer>
	</fs-page>
</template>

<script lang="ts" setup name="dailyTipsCenterDetail">
import { onMounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import * as api from '/@/views/daily_tips/api';
import { DAILY_TIPS_CENTER_PATH } from '/@/views/daily_tips/routes';
import MealView from '/@/views/daily_tips/components/MealView.vue';
import ShuttleView from '/@/views/daily_tips/components/ShuttleView.vue';
import RichTextView from '/@/views/daily_tips/components/RichTextView.vue';
import FilePreview from '/@/components/filePreview/index.vue';

const route = useRoute();
const router = useRouter();
const loading = ref(false);
const detail = ref<any>(null);
const previewVisible = ref(false);
const previewAtt = ref<any>(null);
const previewUrl = ref('');

const TIP_TYPE_MAP: Record<string, string> = {
	regular: '常规',
	temporary: '临时调整',
	attachment: '附件主导',
};

function tipTypeLabel(t: string) {
	return TIP_TYPE_MAP[t] || t;
}

function goBack() {
	router.push(DAILY_TIPS_CENTER_PATH);
}

async function loadDetail() {
	const id = route.params.tipId;
	if (!id) return;
	loading.value = true;
	try {
		const res: any = await api.dailyTipsGetDetail(id as string);
		detail.value = res?.data ?? res;
	} finally {
		loading.value = false;
	}
}

function canPreview(att: any) {
	const name = (att.file_name || '').toLowerCase();
	const mt = (att.mime_type || '').toLowerCase();
	return (
		/\.(pdf|docx|xlsx|xls)$/i.test(name) ||
		mt.includes('pdf') ||
		mt.includes('word') ||
		mt.includes('spreadsheet') ||
		mt.includes('excel')
	);
}

async function openPreview(att: any) {
	const res: any = await api.dailyTipsAttachmentPreview(att.id);
	const url = res?.data?.signed_url;
	if (!url) return;
	previewAtt.value = att;
	previewUrl.value = url;
	previewVisible.value = true;
}

function downloadAtt(att: any) {
	const url = att.display_url || att.file_url || att.preview_url;
	if (url) window.open(url, '_blank');
}

onMounted(loadDetail);
</script>

<style scoped lang="scss">
.detail-title {
	font-size: 18px;
	font-weight: 600;
}
.detail-tag {
	margin-left: 8px;
}
.detail-card {
	margin-top: 16px;
}
.structured-section {
	margin-top: 16px;
}
.supplement h4,
.attachments-section h4 {
	margin: 16px 0 8px;
	font-size: 15px;
}
.regular-card {
	margin-top: 16px;
}
.att-list {
	list-style: none;
	padding: 0;
	margin: 0;
	li {
		display: flex;
		align-items: center;
		gap: 8px;
		padding: 8px 0;
		border-bottom: 1px solid var(--el-border-color-lighter);
	}
}
</style>
