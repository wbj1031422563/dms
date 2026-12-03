<template>
	<PageDialog
		v-if="content.mode === 'dialog'"
		:model-value="modelValue"
		:title="title"
		:style="panelStyle"
		class="portal-promotion-dialog"
		append-to-body
		destroy-on-close
		:z-index="3050"
		@update:model-value="(open) => !open && emit('dismiss')"
	>
		<PromotionBody :content="content" :id="id" :page="page" :version="version" :preview="preview" />
		<template #footer>
			<el-button v-if="content.action" type="primary" @click="runAction">{{ content.action.label || '查看详情' }}</el-button>
			<el-button @click="emit('dismiss')">关闭</el-button>
		</template>
	</PageDialog>
	<Teleport v-else to="body">
		<aside v-if="modelValue" :aria-label="title" :style="panelStyle" class="portal-promotion-float">
			<div class="portal-promotion-float__header">
				<strong>{{ title }}</strong>
				<el-button text size="small" @click="emit('dismiss')">关闭</el-button>
			</div>
			<div class="portal-promotion-float__body">
				<PromotionBody :content="content" :id="id" :page="page" :version="version" :preview="preview" />
				<div v-if="content.action" class="portal-promotion-float__actions">
					<el-button type="primary" @click="runAction">{{ content.action.label || '查看详情' }}</el-button>
				</div>
			</div>
		</aside>
	</Teleport>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import type { CSSProperties } from 'vue';
import { ElMessage } from 'element-plus';
import { useRouter } from 'vue-router';
import type { PromotionContent, PromotionPreset } from '/@/api/portalPromotions';
import PageDialog from '/@/components/page/PageDialog.vue';
import PromotionBody from './PromotionBody.vue';
import { launchPortalApp } from '../widgets/appLaunch';

const props = defineProps<{ modelValue: boolean; content: PromotionContent; id: number; page: string; version: number; preview: boolean }>();
const emit = defineEmits<{ (e: 'dismiss'): void }>();
const router = useRouter();
const positions: Record<Exclude<PromotionPreset, 'custom'>, [number, number]> = {
	'top-left': [0, 0],
	top: [50, 0],
	'top-right': [100, 0],
	left: [0, 50],
	center: [50, 50],
	right: [100, 50],
	'bottom-left': [0, 100],
	bottom: [50, 100],
	'bottom-right': [100, 100],
};
const title = computed(() => (props.preview ? '预览 · ' : '') + props.content.title);
function runAction() {
	const action = props.content.action;
	if (!action) return;
	if (props.preview) {
		ElMessage.info('预览模式不会执行跳转');
		return;
	}
	let launched = false;
	if (action.kind === 'topic' && action.code) {
		void router.push({ name: 'portalTopic', params: { code: action.code } });
		launched = true;
	} else if (action.kind === 'menu' && action.path) {
		void router.push(action.path);
		launched = true;
	} else if (action.kind === 'app' && action.app) {
		launched = launchPortalApp(action.app, router);
	} else if (action.kind === 'notice') {
		void router.push({
			name: 'noticeInboxDetail',
			params: { noticeId: String(action.id) },
			query: { from: encodeURIComponent(router.currentRoute.value.fullPath) },
		});
		launched = true;
	}
	if (!launched) {
		ElMessage.warning('该入口暂不可用，请联系门户管理员');
		return;
	}
	emit('dismiss');
}
const panelStyle = computed<CSSProperties>(() => {
	const position = props.content.position;
	const [x, y] = position.preset === 'custom' ? [position.x, position.y] : positions[position.preset] || [50, 50];
	return {
		'--promotion-x': `${x}%`,
		'--promotion-y': `${y}%`,
		'--promotion-shift-x': `${-x}%`,
		'--promotion-shift-y': `${-y}%`,
		'--promotion-edge-x': String(1 - x / 50),
		'--promotion-edge-y': String(1 - y / 50),
		'--promotion-width': `${position.width}px`,
	} as CSSProperties;
});
</script>

<style lang="scss">
.el-dialog.dms-page-dialog.portal-promotion-dialog,
.portal-promotion-float {
	--promotion-gap: var(--dms-space-4);
	position: fixed;
	top: calc(var(--promotion-y) + var(--promotion-edge-y) * var(--promotion-gap));
	left: calc(var(--promotion-x) + var(--promotion-edge-x) * var(--promotion-gap));
	transform: translate(var(--promotion-shift-x), var(--promotion-shift-y));
	width: min(var(--promotion-width), calc(100vw - 2 * var(--promotion-gap)));
	max-height: calc(100dvh - 2 * var(--promotion-gap));
	margin: 0;
}
.portal-promotion-float {
	z-index: 3040;
	display: flex;
	flex-direction: column;
	background: var(--el-bg-color);
	border: 1px solid var(--dms-line);
	border-radius: var(--dms-radius-md);
	box-shadow: var(--el-box-shadow-light);
}
.portal-promotion-float__header {
	display: flex;
	justify-content: space-between;
	align-items: center;
	gap: var(--dms-space-2);
	padding: var(--dms-space-3);
	overflow-wrap: anywhere;
}
.portal-promotion-float__body {
	min-height: 0;
	overflow: auto;
	padding: 0 var(--dms-space-3) var(--dms-space-3);
}
.portal-promotion-float__actions {
	display: flex;
	justify-content: flex-end;
	padding-top: var(--dms-space-3);
}
</style>
