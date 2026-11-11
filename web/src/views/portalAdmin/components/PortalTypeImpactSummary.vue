<template>
	<section v-if="impact" class="type-impact" aria-label="组件修改影响">
		<strong>组件修改影响</strong>
		<p>
			已绑定模板 {{ impact.counts.bound_templates }} 个、个人组件 {{ impact.counts.bound_personal }} 个保持原契约；{{
				impact.counts.drafts
			}}
			个草稿待发布时采用新契约。
		</p>
		<p>历史未绑定：模板 {{ impact.counts.legacy_templates }} 个、个人组件 {{ impact.counts.legacy_personal }} 个，保存后会采用当前定义。</p>
		<el-alert v-if="stale" title="候选定义已修改，请重新检查影响" type="warning" :closable="false" />
		<el-alert v-if="impact.blocking_count" :title="`存在 ${impact.blocking_count} 个不兼容的未绑定实例，暂不能保存`" type="error" :closable="false" />
		<ul>
			<li v-for="(message, index) in impact.blocking" :key="index">{{ message }}</li>
		</ul>
		<el-collapse v-if="impact.samples.length"
			><el-collapse-item title="查看模板配置兼容诊断（最多 20 项）"
				><p v-for="item in impact.samples" :key="item.id">{{ item.page }} / {{ item.title }}：{{ item.message }}</p></el-collapse-item
			></el-collapse
		>
	</section>
</template>
<script setup lang="ts">
import type { PortalTypeImpact } from '/@/api/portal';
defineProps<{ impact?: PortalTypeImpact; stale?: boolean }>();
</script>
<style scoped lang="scss">
.type-impact {
	padding: var(--dms-space-4);
	background: var(--dms-page-bg);
	border-radius: var(--dms-radius-md);
	font-size: var(--dms-font-sm);
	line-height: 1.6;
	overflow-wrap: anywhere;
}
</style>
