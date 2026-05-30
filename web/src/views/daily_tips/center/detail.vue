<template>
	<fs-page>
		<div class="toolbar">
			<el-button @click="navigateToList()">返回日常贴士</el-button>
		</div>

		<div v-loading="loading" class="detail-wrap">
			<article v-if="detail" class="detail-article">
				<div class="detail-head">
					<h2 class="detail-title">{{ detail.title }}</h2>
					<div class="detail-meta">
						<el-tag
							v-if="detail.category_name"
							size="small"
							effect="plain"
							:style="categoryTagStyle"
						>
							{{ detail.category_name }}
						</el-tag>
						<el-tag v-if="detail.importance === 'important'" type="danger" size="small">重要</el-tag>
						<span v-if="detail.is_pinned" class="meta-item">置顶</span>
						<span class="meta-item">发布时间：{{ detail.publish_start || detail.create_datetime || '—' }}</span>
						<span v-if="detail.publish_end" class="meta-item">有效期至：{{ detail.publish_end }}</span>
						<span v-if="detail.creator_name" class="meta-item">创建人：{{ detail.creator_name }}</span>
					</div>
					<p v-if="detail.summary" class="detail-summary">{{ detail.summary }}</p>
				</div>

				<div class="detail-main">
					<div v-if="detail.content" class="detail-body">
						<NoticeHtmlContent variant="detail" :html="detail.content || ''" />
					</div>
					<div v-else class="detail-empty">暂无正文。</div>
				</div>

				<section v-if="detail.attachments?.length" class="detail-attachments" aria-label="附件列表">
					<header class="detail-attachments-header">
						<el-icon class="detail-attachments-icon" :size="18"><Paperclip /></el-icon>
						<h3 class="detail-attachments-title">附件</h3>
						<span class="detail-attachments-count">共 {{ detail.attachments.length }} 个文件</span>
					</header>
					<ul class="att-list">
						<li v-for="att in detail.attachments" :key="att.id" class="att-item">
							<el-icon class="att-item-icon" :size="16"><Document /></el-icon>
							<span class="att-name" :title="att.file_name">{{ att.file_name }}</span>
							<div class="att-actions">
								<el-button v-if="canPreview(att)" type="primary" link size="small" @click="openPreview(att)">
									在线浏览
								</el-button>
								<el-button type="primary" link size="small" @click="downloadAtt(att)">下载</el-button>
							</div>
						</li>
					</ul>
				</section>
			</article>
		</div>

		<el-drawer
			v-model="previewVisible"
			class="daily-tip-file-preview-drawer"
			:title="previewAtt?.file_name || '预览'"
			size="72%"
			destroy-on-close
		>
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
import { computed, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import { Document, Paperclip } from '@element-plus/icons-vue';
import * as api from '/@/views/daily_tips/api';
import { DAILY_TIPS_CENTER_PATH } from '/@/views/daily_tips/routes';
import NoticeHtmlContent from '/@/views/inform_notic/components/NoticeHtmlContent.vue';
import FilePreview from '/@/components/filePreview/index.vue';

const route = useRoute();
const router = useRouter();

const loading = ref(false);
const detail = ref<any>(null);
const previewVisible = ref(false);
const previewAtt = ref<any>(null);
const previewUrl = ref('');

const categoryTagStyle = computed(() => {
	const color = detail.value?.category_color;
	if (color) return { borderColor: color, color };
	return {};
});

/** 优先回到进入详情前的页面（如首页）；否则回到贴士中心 */
function navigateToList(mode: 'push' | 'replace' = 'push') {
	const nav = mode === 'replace' ? router.replace.bind(router) : router.push.bind(router);
	const raw = route.query.from;
	if (typeof raw === 'string' && raw.length > 0) {
		try {
			const target = decodeURIComponent(raw);
			if (target.startsWith('/') && !target.startsWith('//')) {
				nav(target).catch(() => {});
				return;
			}
		} catch {
			/* ignore */
		}
	}
	nav({ path: DAILY_TIPS_CENTER_PATH }).catch(() => {});
}

async function loadDetail(id: number) {
	if (!Number.isFinite(id)) {
		ElMessage.error('无效的贴士');
		navigateToList('replace');
		return;
	}
	loading.value = true;
	detail.value = null;
	try {
		const res: any = await api.dailyTipsGetDetail(id);
		detail.value = res?.data ?? res;
	} catch {
		ElMessage.error('加载失败');
		navigateToList('replace');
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

watch(
	() => route.params.tipId,
	(id) => {
		loadDetail(Number(id));
	},
	{ immediate: true }
);
</script>

<style scoped lang="scss">
.toolbar {
	display: flex;
	gap: 8px;
	flex-wrap: wrap;
}

.detail-main {
	margin-bottom: 4px;
}

.detail-attachments {
	margin-top: 32px;
	padding: 20px 24px;
	background: var(--el-fill-color-light);
	border: 1px solid var(--el-border-color-lighter);
	border-radius: 8px;
	box-sizing: border-box;

	@media (max-width: 768px) {
		margin-top: 24px;
		padding: 16px;
	}
}

.detail-attachments-header {
	display: flex;
	align-items: center;
	gap: 8px;
	margin-bottom: 16px;
	padding-bottom: 12px;
	border-bottom: 1px dashed var(--el-border-color);
}

.detail-attachments-icon {
	flex-shrink: 0;
	color: var(--el-color-primary);
}

.detail-attachments-title {
	margin: 0;
	font-size: 15px;
	font-weight: 600;
	color: var(--el-text-color-primary);
	line-height: 1.4;
}

.detail-attachments-count {
	margin-left: auto;
	font-size: 12px;
	color: var(--el-text-color-secondary);
	white-space: nowrap;
}

.att-list {
	list-style: none;
	margin: 0;
	padding: 0;
	display: flex;
	flex-direction: column;
	gap: 10px;
}

.att-item {
	display: flex;
	align-items: center;
	gap: 10px;
	padding: 12px 16px;
	background: var(--el-bg-color);
	border: 1px solid var(--el-border-color-lighter);
	border-radius: 6px;
	box-shadow: 0 1px 4px rgba(0, 0, 0, 0.03);
	transition: border-color 0.2s, box-shadow 0.2s;

	&:hover {
		border-color: var(--el-border-color);
		box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
	}
}

.att-item-icon {
	flex-shrink: 0;
	color: var(--el-text-color-secondary);
}

.att-name {
	flex: 1;
	min-width: 0;
	font-size: 14px;
	color: var(--el-text-color-primary);
	word-break: break-all;
}

.att-actions {
	display: flex;
	flex-shrink: 0;
	gap: 4px;
}
</style>

<style lang="scss">
.daily-tip-file-preview-drawer {
	.el-drawer__body {
		display: flex;
		flex-direction: column;
		height: calc(100% - 54px);
		padding: 8px 12px 12px;
		overflow: hidden;
		box-sizing: border-box;
	}

	.file-preview-wrap {
		flex: 1;
		display: flex;
		flex-direction: column;
		min-height: 0;
		max-height: none;
		height: 100%;
	}

	.file-preview-wrap--pdf {
		height: 100%;
	}

	.file-preview-pdf-host {
		min-height: 0;
	}
}
</style>
