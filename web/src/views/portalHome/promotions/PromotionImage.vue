<template>
	<img v-if="src" :src="src" :alt="alt" class="promotion-image" />
	<p v-else role="status" class="promotion-image__status">{{ failed ? '图片暂不可用' : '正在加载图片' }}</p>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue';
import { loadPromotionImage } from '/@/api/portalPromotions';

const props = defineProps<{ id: number; image: number; page: string; version: number; preview: boolean; alt: string }>();
const src = ref('');
const failed = ref(false);
let sequence = 0;

function clear() {
	if (src.value) URL.revokeObjectURL(src.value);
	src.value = '';
}

watch(
	() => [props.id, props.image, props.page, props.version, props.preview],
	async () => {
		const active = ++sequence;
		clear();
		failed.value = false;
		try {
			const blob = await loadPromotionImage(props.id, props.image, props.page, props.version, props.preview);
			if (active === sequence) src.value = URL.createObjectURL(blob);
		} catch {
			if (active === sequence) failed.value = true;
		}
	},
	{ immediate: true }
);
onBeforeUnmount(() => {
	sequence++;
	clear();
});
</script>

<style scoped lang="scss">
.promotion-image {
	display: block;
	width: 100%;
	max-height: 26rem;
	object-fit: contain;
	border-radius: var(--dms-radius-sm);
}
.promotion-image__status {
	color: var(--dms-text-secondary);
	text-align: center;
}
</style>
