<template>
	<div v-if="html" class="rich-text-view" v-html="html" />
	<el-empty v-else description="暂无正文" :image-size="64" />
</template>

<script lang="ts" setup>
defineProps<{
	html?: string;
}>();
</script>

<style scoped lang="scss">
.rich-text-view {
	line-height: 1.6;
	font-size: 14px;
	:deep(img) {
		max-width: 100%;
	}
}
</style>
