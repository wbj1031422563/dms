<template>
	<el-drawer
		v-model="visible"
		title="问题反馈"
		direction="rtl"
		size="480px"
		:close-on-click-modal="false"
		destroy-on-close
		@closed="onClosed"
	>
		<el-tabs v-model="activeTab" class="feedback-tabs">
			<el-tab-pane label="提交反馈" name="submit">
				<el-form ref="formRef" :model="form" :rules="rules" label-width="80px" class="feedback-form">
					<el-form-item label="问题类型" prop="feedback_type">
						<el-select v-model="form.feedback_type" placeholder="请选择" style="width: 100%">
							<el-option label="功能异常" value="bug" />
							<el-option label="功能建议" value="feature" />
							<el-option label="使用咨询" value="question" />
							<el-option label="其他" value="other" />
						</el-select>
					</el-form-item>
					<el-form-item label="标题" prop="title">
						<el-input v-model="form.title" placeholder="简要描述问题" maxlength="200" show-word-limit />
					</el-form-item>
					<el-form-item label="详细描述" prop="content">
						<el-input
							v-model="form.content"
							type="textarea"
							:rows="5"
							placeholder="请描述操作步骤、期望结果与实际结果"
							maxlength="2000"
							show-word-limit
						/>
					</el-form-item>
					<el-form-item label="截图">
						<div class="upload-wrap">
							<el-upload
								:show-file-list="false"
								accept="image/*"
								:http-request="onUploadImage"
								:disabled="uploading || form.attachments.length >= 5"
							>
								<el-button type="primary" plain :loading="uploading" :disabled="form.attachments.length >= 5">
									上传截图
								</el-button>
							</el-upload>
							<span class="upload-tip">最多 5 张，单张不超过 10MB</span>
						</div>
						<div v-if="form.attachments.length" class="attachment-list">
							<div v-for="(item, idx) in form.attachments" :key="idx" class="attachment-item">
								<el-image
									:src="item.display_url || item.url"
									fit="cover"
									class="attachment-thumb"
									:preview-src-list="previewList"
									:initial-index="idx"
								/>
								<el-button text type="danger" @click="removeAttachment(idx)">删除</el-button>
							</div>
						</div>
					</el-form-item>
					<el-form-item>
						<el-button type="primary" :loading="submitting" @click="handleSubmit">提交反馈</el-button>
						<el-button @click="resetForm">重置</el-button>
					</el-form-item>
				</el-form>
			</el-tab-pane>

			<el-tab-pane label="我的反馈" name="my">
				<div v-loading="myLoading" class="my-feedback-list">
					<el-empty v-if="!myLoading && !myList.length" description="暂无反馈记录" />
					<div v-for="item in myList" :key="item.id" class="my-feedback-item">
						<div class="my-feedback-head">
							<span class="my-feedback-title">{{ item.title }}</span>
							<el-tag :type="statusTagType(item.status)" size="small">{{ item.status_label }}</el-tag>
						</div>
						<div class="my-feedback-meta">
							<span>{{ item.feedback_type_label }}</span>
							<span>{{ item.create_datetime }}</span>
						</div>
						<div class="my-feedback-content">{{ item.content }}</div>
						<div v-if="item.reply" class="my-feedback-reply">
							<strong>处理回复：</strong>{{ item.reply }}
						</div>
					</div>
					<div v-if="myTotal > myList.length" class="load-more">
						<el-button text type="primary" :loading="myLoading" @click="loadMoreMy">加载更多</el-button>
					</div>
				</div>
			</el-tab-pane>
		</el-tabs>
	</el-drawer>
</template>

<script setup lang="ts" name="FeedbackDialog">
import { computed, reactive, ref, watch } from 'vue';
import { useRoute } from 'vue-router';
import type { FormInstance, FormRules, UploadRequestOptions } from 'element-plus';
import { ElMessage } from 'element-plus';
import { getMyFeedback, submitFeedback, uploadFeedbackAttachment } from '/@/api/feedback';

const visible = ref(false);
const activeTab = ref<'submit' | 'my'>('submit');
const formRef = ref<FormInstance>();
const submitting = ref(false);
const uploading = ref(false);
const route = useRoute();

const form = reactive({
	feedback_type: 'bug',
	title: '',
	content: '',
	page_url: '',
	browser_info: '',
	attachments: [] as { url: string; name: string; display_url?: string }[],
});

const rules: FormRules = {
	feedback_type: [{ required: true, message: '请选择问题类型', trigger: 'change' }],
	title: [{ required: true, message: '请输入标题', trigger: 'blur' }],
	content: [{ required: true, message: '请描述问题', trigger: 'blur' }],
};

const previewList = computed(() =>
	form.attachments.map((a) => a.display_url || a.url).filter(Boolean)
);

const myList = ref<any[]>([]);
const myLoading = ref(false);
const myPage = ref(1);
const myTotal = ref(0);

const statusTagType = (status: string) => {
	const map: Record<string, string> = {
		pending: 'warning',
		processing: 'primary',
		resolved: 'success',
		closed: 'info',
	};
	return map[status] || 'info';
};

const fillContext = () => {
	form.page_url = window.location.href;
	form.browser_info = navigator.userAgent;
};

const resetForm = () => {
	form.feedback_type = 'bug';
	form.title = '';
	form.content = '';
	form.attachments = [];
	fillContext();
	formRef.value?.clearValidate();
};

const onUploadImage = async (options: UploadRequestOptions) => {
	uploading.value = true;
	try {
		const res: any = await uploadFeedbackAttachment(options.file as File);
		const data = res?.data || res;
		form.attachments.push({
			url: data.url,
			name: data.name || options.file.name,
			display_url: data.display_url,
		});
		ElMessage.success('上传成功');
	} catch {
		ElMessage.error('上传失败');
	} finally {
		uploading.value = false;
	}
};

const removeAttachment = (idx: number) => {
	form.attachments.splice(idx, 1);
};

const handleSubmit = async () => {
	if (!formRef.value) return;
	await formRef.value.validate();
	submitting.value = true;
	try {
		await submitFeedback({
			feedback_type: form.feedback_type,
			title: form.title,
			content: form.content,
			page_url: form.page_url || window.location.href,
			browser_info: form.browser_info || navigator.userAgent,
			attachments: form.attachments,
		});
		ElMessage.success('反馈已提交，我们会尽快处理');
		resetForm();
		activeTab.value = 'my';
		myPage.value = 1;
		await fetchMyList(true);
	} finally {
		submitting.value = false;
	}
};

const fetchMyList = async (reset = false) => {
	myLoading.value = true;
	try {
		const res: any = await getMyFeedback({ page: myPage.value, limit: 10 });
		const rows = Array.isArray(res?.data) ? res.data : [];
		myTotal.value = res?.total ?? rows.length;
		myList.value = reset ? rows : [...myList.value, ...rows];
	} finally {
		myLoading.value = false;
	}
};

const loadMoreMy = async () => {
	myPage.value += 1;
	await fetchMyList(false);
};

const open = (tab: 'submit' | 'my' = 'submit') => {
	activeTab.value = tab;
	visible.value = true;
	fillContext();
	if (tab === 'my') {
		myPage.value = 1;
		fetchMyList(true);
	}
};

const onClosed = () => {
	activeTab.value = 'submit';
};

watch(activeTab, (tab) => {
	if (tab === 'my' && visible.value) {
		myPage.value = 1;
		fetchMyList(true);
	}
});

watch(
	() => route.path,
	() => {
		if (visible.value) fillContext();
	}
);

defineExpose({ open });
</script>

<style scoped lang="scss">
.feedback-tabs {
	padding: 0 4px;
}
.feedback-form {
	padding-top: 8px;
}
.upload-wrap {
	display: flex;
	align-items: center;
	gap: 12px;
}
.upload-tip {
	font-size: 12px;
	color: var(--el-text-color-secondary);
}
.attachment-list {
	display: flex;
	flex-wrap: wrap;
	gap: 12px;
	margin-top: 12px;
}
.attachment-item {
	display: flex;
	flex-direction: column;
	align-items: center;
	gap: 4px;
}
.attachment-thumb {
	width: 72px;
	height: 72px;
	border-radius: 6px;
	border: 1px solid var(--el-border-color-lighter);
}
.my-feedback-list {
	min-height: 200px;
}
.my-feedback-item {
	padding: 12px 0;
	border-bottom: 1px solid var(--el-border-color-lighter);
	&:last-child {
		border-bottom: none;
	}
}
.my-feedback-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	margin-bottom: 6px;
}
.my-feedback-title {
	font-weight: 600;
	flex: 1;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.my-feedback-meta {
	display: flex;
	gap: 12px;
	font-size: 12px;
	color: var(--el-text-color-secondary);
	margin-bottom: 8px;
}
.my-feedback-content {
	font-size: 13px;
	color: var(--el-text-color-regular);
	line-height: 1.6;
	white-space: pre-wrap;
}
.my-feedback-reply {
	margin-top: 8px;
	padding: 8px 10px;
	background: var(--el-fill-color-light);
	border-radius: 6px;
	font-size: 13px;
	line-height: 1.5;
}
.load-more {
	text-align: center;
	padding: 12px 0;
}
</style>
