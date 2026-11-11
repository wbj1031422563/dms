<template>
	<div class="widget-contract-unavailable" role="status">
		<strong>该卡片暂不可用</strong>
		<p>{{ runtime?.diagnostic || '该组件配置版本暂不受支持，请联系门户管理员检查并重新发布' }}</p>
	</div>
</template>
<script setup lang="ts">
import type { PortalWidgetRuntime } from '/@/types/portalWidget';
defineOptions({ inheritAttrs: false });
defineProps<{ runtime?: PortalWidgetRuntime }>();
</script>
<style scoped lang="scss">
.widget-contract-unavailable {
	padding: var(--dms-space-4);
	color: var(--dms-text-secondary);
	font-size: var(--dms-font-sm);
	line-height: 1.6;
	overflow-wrap: anywhere;
}
</style>
