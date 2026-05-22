<template>
	<div class="crud-page">
		<fs-crud ref="crudRef" v-bind="crudBinding" />
	</div>
</template>

<script setup lang="ts">
import { onMounted } from 'vue';
import { useFs } from '@fast-crud/fast-crud';
import { createCrudOptions } from './crud';

const { crudBinding, crudRef, crudExpose } = useFs({ createCrudOptions });
onMounted(() => {
	crudExpose.doRefresh();
});
</script>

<style scoped>
.crud-page {
	padding: 8px;
}
</style>
