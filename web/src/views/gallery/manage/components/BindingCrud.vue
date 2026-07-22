<template>
	<div class="crud-tab-wrap">
		<fs-crud ref="crudRef" v-bind="crudBinding" />
	</div>
</template>

<script setup lang="ts">
import { onMounted } from 'vue';
import { useFs } from '@fast-crud/fast-crud';
import { createCrudOptions } from '../../binding/crud';

const { crudBinding, crudRef, crudExpose } = useFs({ createCrudOptions });
onMounted(() => {
	crudExpose.doRefresh();
});
</script>

<style scoped>
.crud-tab-wrap {
	padding: 8px 0;
	height: calc(100vh - 360px);
	min-height: 400px;
}
</style>
