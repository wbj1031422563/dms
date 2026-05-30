<template>
	<fs-page>
		<div class="toolbar">
			<el-button @click="navigateToList()">返回党委宣传</el-button>
			<el-button v-if="detail?.link_url" type="primary" @click="openLink">打开外链</el-button>
		</div>

		<div v-loading="loading" class="detail-wrap">
			<article v-if="detail" class="detail-article">
				<div class="detail-head">
					<h2 class="detail-title">{{ detail.title }}</h2>
					<div class="detail-meta">
						<el-tag v-if="detail.category_name" type="info" size="small">{{ detail.category_name }}</el-tag>
						<span class="meta-item">发布时间：{{ detail.publish_at || '—' }}</span>
						<span v-if="detail.expire_at" class="meta-item">有效期至：{{ detail.expire_at }}</span>
						<span v-if="detail.creator_name" class="meta-item">创建人：{{ detail.creator_name }}</span>
					</div>
					<p v-if="detail.summary" class="detail-summary">{{ detail.summary }}</p>
				</div>

				<div v-if="detail.content" class="detail-body">
					<NoticeHtmlContent variant="detail" :html="detail.content || ''" />
				</div>
				<div v-else-if="detail.link_url" class="detail-empty">暂无正文，请使用「打开外链」查看。</div>
				<div v-else class="detail-empty">暂无正文。</div>

				<ContentAttachmentsSection
					:attachments="detail.attachments || []"
					:preview-api="api.partyCommitteePublicAttachmentPreview"
				/>
			</article>
		</div>
	</fs-page>
</template>

<script lang="ts" setup name="partyCommitteePublicDetail">
import { ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import * as api from '/@/views/party_committee/api';
import NoticeHtmlContent from '/@/views/inform_notic/components/NoticeHtmlContent.vue';
import ContentAttachmentsSection from '/@/components/contentAttachments/ContentAttachmentsSection.vue';
import { PARTY_COMMITTEE_PUBLIC_PATH } from '/@/views/party_committee/routes';

const route = useRoute();
const router = useRouter();

const loading = ref(false);
const detail = ref<any>(null);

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
	nav({ path: PARTY_COMMITTEE_PUBLIC_PATH }).catch(() => {});
}

function openLink() {
	const u = (detail.value?.link_url || '').trim();
	if (!u) return;
	window.open(u, '_blank', 'noopener,noreferrer');
}

async function loadDetail(id: number) {
	if (!Number.isFinite(id)) {
		ElMessage.error('无效的记录');
		navigateToList('replace');
		return;
	}
	loading.value = true;
	detail.value = null;
	try {
		const res: any = await api.partyCommitteePublicGetDetail(id);
		detail.value = res.data;
	} catch {
		ElMessage.error('加载失败');
		navigateToList('replace');
	} finally {
		loading.value = false;
	}
}

watch(
	() => route.params.itemId,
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
</style>
