<template>
	<div class="promotion-body">
		<template v-for="(block, index) in content.blocks" :key="index">
			<div v-if="block.kind === 'text'" class="promotion-body__text">
				<span v-for="(run, runIndex) in block.ops" :key="runIndex" :style="format(run)">{{ run.insert }}</span>
			</div>
			<PromotionImage
				v-else-if="block.image_id"
				:id="id"
				:image="block.image_id"
				:page="page"
				:version="version"
				:preview="preview"
				:alt="block.alt"
			/>
		</template>
	</div>
</template>

<script setup lang="ts">
import type { CSSProperties } from 'vue';
import type { PromotionContent, PromotionTextRun } from '/@/api/portalPromotions';
import PromotionImage from './PromotionImage.vue';

defineProps<{ content: PromotionContent; id: number; page: string; version: number; preview: boolean }>();
const sizes = { small: '0.8em', large: '1.25em', huge: '1.6em' };

function format(run: PromotionTextRun): CSSProperties {
	const attrs = run.attributes;
	return {
		fontSize: attrs?.size ? sizes[attrs.size] : undefined,
		color: attrs?.color && /^#[0-9a-f]{6}$/i.test(attrs.color) ? attrs.color : undefined,
		fontWeight: attrs?.bold ? 'bold' : undefined,
		fontStyle: attrs?.italic ? 'italic' : undefined,
		textDecoration: attrs?.underline ? 'underline' : undefined,
	};
}
</script>

<style scoped lang="scss">
.promotion-body {
	display: grid;
	gap: var(--dms-space-3);
}
.promotion-body__text {
	white-space: pre-wrap;
	overflow-wrap: anywhere;
	line-height: 1.55;
}
</style>
