<template>
	<div class="portal-card" :style="cardStyle">
		<div v-if="showHeader" class="portal-card__header">
			<span class="portal-card__title">{{ title }}</span>
			<span class="portal-card__toolbar">
				<el-tooltip v-if="toolbar.refresh && !placeholder" content="刷新" placement="top" :trigger-keys="[]">
					<button type="button" class="portal-card__tool" :aria-label="`刷新${title}`" :disabled="refreshing" @click.stop="$emit('refresh')"><el-icon :class="{ 'is-loading': refreshing }"><Refresh /></el-icon></button>
				</el-tooltip>
				<el-tooltip v-if="toolbar.more" content="更多" placement="top" :trigger-keys="[]">
					<button type="button" class="portal-card__tool" :aria-label="`查看${title}更多内容`" @click.stop="$emit('more')"><el-icon><ArrowRight /></el-icon></button>
				</el-tooltip>
			</span>
		</div>
		<div v-if="placeholder" class="portal-card__placeholder">
			<el-icon class="portal-card__placeholder-icon"><Clock /></el-icon>
			<p class="portal-card__placeholder-title">{{ title }}</p>
			<p class="portal-card__placeholder-text">{{ placeholderText }}</p>
		</div>
		<div v-else class="portal-card__body">
			<slot />
		</div>
	</div>
</template>

<script setup lang="ts">
/**
 * PortalCard：门户 Widget 外壳（chrome）。
 * 字段对齐 docs/研发门户B侧规划/02 附录 A（C 的 chrome 映射）：toolbar(more/refresh)、圆角、字号、标题栏。
 * 样式只许引用 tokens（web/src/theme/README.md 三条规矩）。
 */
import { computed } from 'vue';
import { Refresh, ArrowRight, Clock } from '@element-plus/icons-vue';
import type { PortalCardProps } from '/@/types/portalWidget';

const props = withDefaults(defineProps<PortalCardProps>(), {
	title: '',
	chrome: () => ({}),
	placeholder: false,
	refreshing: false,
});
defineEmits<{
	(event: 'refresh'): void;
	(event: 'more'): void;
}>();

const toolbar = computed(() => ({ more: false, refresh: false, ...(props.chrome?.toolbar || {}) }));
const showHeader = computed(() => props.chrome?.showHeader !== false);
const placeholderText = computed(() => props.chrome?.placeholderText || '该组件即将上线，敬请期待');

const cardStyle = computed(() => {
	const radiusMap: Record<string, string> = { sm: 'var(--dms-radius-sm)', md: 'var(--dms-radius-md)', lg: 'var(--dms-radius-lg)' };
	const radius = radiusMap[props.chrome?.cornerTopRadian] || 'var(--dms-radius-md)';
	return { borderRadius: radius };
});
</script>

<style scoped>
.portal-card {
	display: flex;
	flex-direction: column;
	background: var(--dms-card-bg);
	border: 1px solid var(--dms-card-border);
	box-shadow: var(--dms-shadow-card);
	transition: box-shadow 0.2s ease;
	overflow: hidden;
}
.portal-card:hover {
	box-shadow: var(--dms-shadow-card-hover);
}
.portal-card__header {
	display: flex;
	align-items: center;
	justify-content: space-between;
	height: var(--dms-card-header-height);
	padding: 0 var(--dms-space-4);
	border-bottom: 1px solid var(--dms-line-lighter);
	flex-shrink: 0;
}
.portal-card__title {
	min-width: 0;
	flex: 1;
	font-size: var(--dms-font-lg);
	font-weight: var(--dms-card-header-weight);
	color: var(--dms-text-primary);
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.portal-card__toolbar {
	flex-shrink: 0;
	display: flex;
	align-items: center;
	gap: var(--dms-space-2);
}
.portal-card__tool {
	display: inline-flex;
	align-items: center;
	padding: var(--dms-space-1);
	border: none;
	border-radius: var(--dms-radius-sm);
	background: none;
	font-size: var(--dms-font-md);
	color: var(--dms-text-secondary);
	cursor: pointer;
}
.portal-card__tool:disabled { cursor: wait; color: var(--dms-text-placeholder); }
.portal-card__tool:focus-visible { outline: 2px solid var(--dms-color-primary); }
.portal-card__tool:hover {
	color: var(--dms-color-primary);
}
.portal-card__body {
	flex: 1;
	min-height: 0;
	padding: var(--dms-space-3) var(--dms-space-4);
	font-size: var(--dms-font-md);
	color: var(--dms-text-regular);
}
.portal-card__placeholder {
	flex: 1;
	display: flex;
	flex-direction: column;
	align-items: center;
	justify-content: center;
	gap: var(--dms-space-2);
	padding: var(--dms-space-5) var(--dms-space-4);
	text-align: center;
}
.portal-card__placeholder-icon {
	font-size: 32px;
	color: var(--dms-text-placeholder);
}
.portal-card__placeholder-title {
	font-size: var(--dms-font-md);
	font-weight: 600;
	color: var(--dms-text-regular);
	margin: 0;
}
.portal-card__placeholder-text {
	font-size: var(--dms-font-sm);
	color: var(--dms-text-secondary);
	margin: 0;
}
</style>
