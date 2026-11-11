<template>
	<div class="portal-widget-host">
		<div v-if="failed" class="portal-widget-host__error">
			<el-icon class="portal-widget-host__error-icon"><WarningFilled /></el-icon>
			<div class="portal-widget-host__error-copy">
				<span class="portal-widget-host__error-title">组件暂时不可用</span>
				<span class="portal-widget-host__error-text">该卡片加载失败，不影响其他门户组件。</span>
			</div>
			<el-button link type="primary" size="small" @click="retry">重试</el-button>
		</div>
		<Suspense v-else>
			<component
				ref="widgetRef"
				:is="component"
				:key="renderKey"
				:type="type"
				:widget-id="widgetId"
				:config="config"
				:chrome="chrome"
				:data-adapter="dataAdapter"
				:runtime="runtime"
				:onVnodeMounted="onWidgetMounted"
				@saved="emit('saved')"
			/>
			<template #fallback>
				<el-skeleton :rows="3" animated />
			</template>
		</Suspense>
	</div>
</template>

<script setup lang="ts">
/**
 * 单个门户 Widget 的运行时隔离层。
 * 动态组件可能来自异步 chunk 或独立数据源，失败时只替换当前卡片内容，
 * 不让异常冒泡到门户根组件；重试会重新创建组件实例。
 */
import { nextTick, onErrorCaptured, ref, shallowRef, watch, type Component, type VNode } from 'vue';
import { WarningFilled } from '@element-plus/icons-vue';
import { reportPortalTelemetry } from '/@/utils/portalTelemetry';
import type { PortalWidgetRuntime } from '/@/types/portalWidget';

defineOptions({ name: 'PortalWidgetHost' });

const props = defineProps<{
	component: Component;
	type: string;
	widgetId: string | number;
	pageCode?: 'home' | 'home__draft';
	config?: Record<string, any>;
	chrome?: Record<string, any>;
	dataAdapter?: string;
	runtime?: PortalWidgetRuntime;
}>();

const emit = defineEmits<{
	(event: 'saved'): void;
	(event: 'error', payload: { widgetId: string | number; widgetType: string; message: string }): void;
}>();

const failed = ref(false);
const widgetRef = shallowRef<{ reload?: () => unknown } | null>(null);
const refreshing = ref(false);
const renderKey = ref(0);
const retryCount = ref(0);
const loadStartedAt = ref(performance.now());
const firstLoadReported = ref(false);

function elapsed() {
	return Math.max(0, Math.round(performance.now() - loadStartedAt.value));
}

function resetLoadMeasurement() {
	loadStartedAt.value = performance.now();
	firstLoadReported.value = false;
}

function onWidgetMounted(_vnode: VNode) {
	if (failed.value || firstLoadReported.value) return;
	firstLoadReported.value = true;
	nextTick(() => {
		reportPortalTelemetry({
			event: 'widget_first_load',
			page_code: props.pageCode || 'home',
			widget_id: props.widgetId,
			widget_type: props.type,
			duration_ms: elapsed(),
			retry_count: retryCount.value,
			preview: props.pageCode === 'home__draft',
			status: 'success',
		});
	});
}

onErrorCaptured((error) => {
	if (!failed.value) {
		failed.value = true;
		reportPortalTelemetry({
			event: 'widget_error',
			page_code: props.pageCode || 'home',
			widget_id: props.widgetId,
			widget_type: props.type,
			duration_ms: elapsed(),
			failure_type: 'runtime',
			retry_count: retryCount.value,
			preview: props.pageCode === 'home__draft',
			status: 'failure',
		});
		emit('error', {
			widgetId: props.widgetId,
			widgetType: props.type,
			message: error instanceof Error ? error.message : String(error),
		});
	}
	// 当前卡片已经消费异常，避免继续冒泡导致整个门户进入全局错误态。
	return false;
});

watch(
	() => [props.component, props.widgetId, props.type, props.runtime?.revision],
	() => {
		failed.value = false;
		renderKey.value += 1;
		resetLoadMeasurement();
	}
);

function retry() {
	retryCount.value += 1;
	reportPortalTelemetry({
		event: 'widget_retry',
		page_code: props.pageCode || 'home',
		widget_id: props.widgetId,
		widget_type: props.type,
		duration_ms: elapsed(),
		retry_count: retryCount.value,
		preview: props.pageCode === 'home__draft',
		status: 'success',
	});
	failed.value = false;
	renderKey.value += 1;
	resetLoadMeasurement();
}

async function reload() {
	if (refreshing.value) return;
	refreshing.value = true;
	try {
		if (failed.value) {
			retry();
		} else if (typeof widgetRef.value?.reload === 'function') {
			await widgetRef.value.reload();
		} else {
			// 无数据刷新契约的组件仅重建自身，不触碰其它卡片或门户布局。
			renderKey.value += 1;
			resetLoadMeasurement();
		}
		await nextTick();
	} finally {
		refreshing.value = false;
	}
}
defineExpose({ reload });
</script>

<style scoped>
.portal-widget-host {
	min-height: 56px;
}
.portal-widget-host__error {
	display: flex;
	align-items: center;
	gap: var(--dms-space-2);
	min-height: 56px;
	padding: var(--dms-space-3);
	border: 1px dashed var(--dms-line);
	border-radius: var(--dms-radius-sm);
	background: var(--dms-page-bg-deep);
}
.portal-widget-host__error-icon {
	flex: none;
	color: var(--dms-color-warning, #e6a23c);
	font-size: var(--dms-font-lg);
}
.portal-widget-host__error-copy {
	display: flex;
	flex: 1;
	min-width: 0;
	flex-direction: column;
	gap: 2px;
}
.portal-widget-host__error-title {
	color: var(--dms-text-primary);
	font-size: var(--dms-font-sm);
	font-weight: 600;
}
.portal-widget-host__error-text {
	color: var(--dms-text-secondary);
	font-size: var(--dms-font-xs);
}
</style>
