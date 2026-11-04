<template>
	<div v-loading="loading" class="portal-engine" :style="{ background: page?.bgcolor || 'var(--dms-page-bg)' }">
		<template v-if="page">
			<!-- slot 模式（轻量档）：按 layoutConfig.slots 分栏，栏内按 sort 排序 -->
			<div class="portal-engine__columns">
				<div
					v-for="slotDef in slots"
					:key="slotDef.flag"
					class="portal-engine__column"
					:style="{ width: slotDef.size || 'auto', flex: slotDef.size ? 'none' : '1' }"
				>
					<PortalCard
						v-for="w in widgetsBySlot(slotDef.flag)"
						:key="w.id"
						:title="w.title"
						:chrome="w.chrome"
						:placeholder="w.placeholder"
						class="portal-engine__card"
						@refresh="onRefresh(w)"
						@more="onMore(w)"
					>
						<component
							:is="resolveWidget(w.type)"
							v-if="!w.placeholder"
							:config="w.config"
							:chrome="w.chrome"
							:data-adapter="w.dataAdapter"
						/>
					</PortalCard>
					<el-empty v-if="!widgetsBySlot(slotDef.flag).length" description="该栏暂无组件" :image-size="48" />
				</div>
			</div>
		</template>

		<!-- 降级（00 规划 §4.3）：引擎数据失败时保证门户可用 -->
		<el-result v-else-if="!loading" icon="warning" title="门户引擎数据加载失败" sub-title="可重试，或回到旧版首页">
			<template #extra>
				<el-button type="primary" @click="load">重试</el-button>
				<el-button @click="goLegacy">回旧版首页</el-button>
			</template>
		</el-result>
	</div>
</template>

<script setup lang="ts">
/**
 * 门户引擎渲染器（阶段 1 · 2026-11-04）。
 *
 * 数据：GET /api/portal/home/（后端已合并 模板→个人覆盖→个人组件 三段）。
 * 渲染：page.layoutConfig.slots 分栏 → 每栏按 layout.sort 排序 →
 *       PortalCard 外壳（chrome） + registry 组件（config 注入）；placeholder 实例渲染占位卡。
 * 降级：接口失败 → el-result + 回旧版首页（旧首页保留，引擎不破坏现状）。
 * 验证路由：/portal-home（Strangler-fig：验证通过后再切换默认首页）。
 */
import { computed, onMounted, ref } from 'vue';
import { useRouter } from 'vue-router';
import { request } from '/@/utils/service';
import PortalCard from './widgets/PortalCard.vue';
import WidgetUnknown from './widgets/WidgetUnknown.vue';
import { widgetRegistry } from './widgets/registry';

const router = useRouter();
const loading = ref(false);
const page = ref<any>(null);
const widgets = ref<any[]>([]);

const slots = computed(() => page.value?.layoutConfig?.slots || []);

function widgetsBySlot(flag: string) {
	return widgets.value
		.filter((w) => (w.layout?.slot || '') === flag)
		.sort((a, b) => (a.layout?.sort ?? 99) - (b.layout?.sort ?? 99));
}

function resolveWidget(type: string) {
	return widgetRegistry[type] || WidgetUnknown;
}

async function load() {
	loading.value = true;
	try {
		const res: any = await request({ url: '/api/portal/home/', method: 'get', params: { code: 'home' } });
		const data = res?.data;
		if (data?.page) {
			page.value = data.page;
			widgets.value = data.widgets || [];
		} else {
			page.value = null;
		}
	} catch (e) {
		page.value = null;
	} finally {
		loading.value = false;
	}
}

function onRefresh(_w: any) {
	// 阶段 1：整页轻量重取（单组件 reload 随 A1 元素级缓存信号二期细化）
	load();
}

function onMore(w: any) {
	const href = w.config?.moreHref;
	if (href) router.push(href);
}

function goLegacy() {
	router.push('/');
}

onMounted(load);
</script>

<style scoped>
.portal-engine {
	min-height: 100%;
	padding: var(--dms-space-4);
	box-sizing: border-box;
}
.portal-engine__columns {
	display: flex;
	gap: var(--dms-card-gap);
	align-items: flex-start;
}
.portal-engine__column {
	display: flex;
	flex-direction: column;
	gap: var(--dms-card-gap);
	min-width: 0;
}
.portal-engine__card {
	width: 100%;
}
</style>
