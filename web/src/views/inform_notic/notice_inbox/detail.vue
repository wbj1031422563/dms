<template>

	<fs-page>

		<div class="toolbar">

			<el-button @click="navigateToInbox()">返回收件箱</el-button>

		</div>



		<div v-loading="loading" class="detail-wrap">

			<article v-if="detail" class="detail-article">

				<div class="detail-head">

					<h2 class="detail-title">{{ detail.title }}</h2>

					<div class="detail-meta">

						<el-tag :type="detail.notice_type === 'urgent' ? 'danger' : 'info'" size="small">

							{{ detail.notice_type === 'urgent' ? '紧急' : '普通' }}

						</el-tag>

						<span class="meta-item">发布时间：{{ detail.publish_at || '—' }}</span>

						<span v-if="detail.category_name" class="meta-item">分类：{{ detail.category_name }}</span>

					</div>

				</div>

				<div class="detail-body">
					<NoticeHtmlContent variant="detail" :html="detail.content || ''" />
				</div>

				<ContentAttachmentsSection
					:attachments="detail.attachments || []"
					:preview-api="api.inboxAttachmentPreview"
				/>

			</article>

		</div>

	</fs-page>

</template>



<script lang="ts" setup name="noticeInboxDetail">

import { ref, watch } from 'vue';

import { useRoute, useRouter } from 'vue-router';

import { ElMessage } from 'element-plus';

import * as api from '/@/views/inform_notic/api';
import NoticeHtmlContent from '/@/views/inform_notic/components/NoticeHtmlContent.vue';
import ContentAttachmentsSection from '/@/components/contentAttachments/ContentAttachmentsSection.vue';
import { NOTICE_INBOX_PATH } from '/@/views/inform_notic/routes';



const route = useRoute();

const router = useRouter();



const loading = ref(false);

const detail = ref<any>(null);



/** 优先回到进入详情前的收件箱地址（菜单 web_path 可能与常量不一致）；否则回到 /notice_inbox（可能为前端注入的兜底路由） */

function navigateToInbox(mode: 'push' | 'replace' = 'push') {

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

	nav({ path: NOTICE_INBOX_PATH }).catch(() => {});

}



async function loadDetail(noticeId: number) {

	if (!Number.isFinite(noticeId)) {

		ElMessage.error('无效的通知');

		navigateToInbox('replace');

		return;

	}

	loading.value = true;

	detail.value = null;

	try {

		const res: any = await api.inboxFindByNotice(noticeId);

		if (res.code === 2000) {

			detail.value = res.data;

		} else {

			ElMessage.info(res.msg || '未找到该通知，可能已撤回或您不在接收范围内');

			navigateToInbox('replace');

		}

	} catch {

		ElMessage.error('加载详情失败');

		navigateToInbox('replace');

	} finally {

		loading.value = false;

	}

}



watch(

	() => route.params.noticeId,

	(nid) => {

		const id = Number(nid);

		loadDetail(id);

	},

	{ immediate: true }

);

</script>





