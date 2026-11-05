<template>
	<div class="widget-unknown">
		<p>组件「{{ props.type || 'unknown' }}」建设中</p>
		<p class="widget-unknown__tip">该类型已在引擎登记，前端组件待实现</p>
	</div>
</template>

<script setup lang="ts">
/** 未注册类型的兜底渲染：引擎遇到 registry 里没有的 type 时显示，保证页面不崩。 */
import type { PortalWidgetProps } from '/@/types/portalWidget';

const props = defineProps<PortalWidgetProps>();
</script>

<style scoped>
.widget-unknown {
	padding: var(--dms-space-4);
	text-align: center;
	color: var(--dms-text-secondary);
	font-size: var(--dms-font-sm);
}
.widget-unknown__tip {
	font-size: var(--dms-font-xs);
	color: var(--dms-text-placeholder);
}
</style>
