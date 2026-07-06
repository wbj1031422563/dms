<template>
	<fs-page>
		<fs-crud ref="crudRef" v-bind="crudBinding">
			<template #form_attachments="{ form }">
				<div v-if="!form.attachments?.length" class="feedback-att-empty">无截图</div>
				<div v-else class="feedback-att-list">
					<el-image
						v-for="(att, idx) in form.attachments"
						:key="idx"
						:src="attachmentSrc(att)"
						fit="cover"
						class="feedback-att-thumb"
						:preview-src-list="previewList(form.attachments)"
						:initial-index="idx"
					/>
				</div>
			</template>
		</fs-crud>
	</fs-page>
</template>

<script lang="ts" setup name="feedbackManage">
import { onMounted } from 'vue';
import { useFs } from '@fast-crud/fast-crud';
import { createCrudOptions } from './crud';
import { getMediaURL } from '/@/utils/baseUrl';

const { crudBinding, crudRef, crudExpose } = useFs({ createCrudOptions });

function attachmentSrc(att: { display_url?: string; url?: string }) {
	const raw = (att?.display_url || att?.url || '').trim();
	return raw ? getMediaURL(raw) : '';
}

function previewList(attachments: { display_url?: string; url?: string }[]) {
	return (attachments || []).map((att) => attachmentSrc(att)).filter(Boolean);
}

onMounted(() => {
	crudExpose.doRefresh();
});
</script>

<style scoped lang="scss">
.feedback-att-empty {
	font-size: 13px;
	color: var(--el-text-color-secondary);
}
.feedback-att-list {
	display: flex;
	flex-wrap: wrap;
	gap: 12px;
}
.feedback-att-thumb {
	width: 80px;
	height: 80px;
	border-radius: 6px;
	border: 1px solid var(--el-border-color-lighter);
	cursor: pointer;
}
</style>
