<template>
	<PromotionPanel
		v-if="active"
		:model-value="!blocked"
		:content="active"
		:id="active.id"
		:page="page"
		:version="active.version"
		:preview="false"
		@dismiss="dismiss"
	/>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { useRoute } from 'vue-router';
import { getActivePromotion, recordPromotionEvent, type ActivePromotion } from '/@/api/portalPromotions';
import { usePortalOverlay } from '/@/stores/portalOverlay';
import { useNoticeUrgentStore } from '/@/stores/noticeUrgent';
import { useThemeConfig } from '/@/stores/themeConfig';
import PromotionPanel from './PromotionPanel.vue';

const props = defineProps<{ page: string }>();
const route = useRoute();
const theme = useThemeConfig();
const urgent = useNoticeUrgentStore();
const overlay = usePortalOverlay();
const blocked = computed(
	() =>
		overlay.guideBusy ||
		urgent.urgentList.length > 0 ||
		theme.themeConfig.isLockScreen ||
		theme.themeConfig.lockScreenTime <= 1 ||
		route.query.guidePick === '1' ||
		!!route.query.guidePreview
);
const active = ref<ActivePromotion | null>(null);
let generation = 0;
let attempted = false;
let loading = false;
let expiry: ReturnType<typeof setTimeout> | undefined;

function armExpiry(ends: string | null) {
	clearTimeout(expiry);
	if (!ends) return;
	const remaining = Date.parse(ends) - Date.now();
	if (!Number.isFinite(remaining)) return;
	if (remaining <= 0) active.value = null;
	else expiry = setTimeout(() => armExpiry(ends), Math.min(remaining, 2_147_483_647));
}

async function load() {
	if (blocked.value || attempted || loading || !props.page) return;
	const current = generation;
	const page = props.page;
	loading = true;
	try {
		const { data } = await getActivePromotion(page);
		if (current !== generation || blocked.value) return;
		attempted = true;
		if (!data) return;
		const result = await recordPromotionEvent(data.id, page, data.version, 'displayed');
		if (current === generation && result.data?.accepted) {
			active.value = data;
			armExpiry(data.ends_at);
		}
	} catch {
		if (current === generation) attempted = true;
	} finally {
		if (current === generation) {
			loading = false;
			if (!blocked.value && !attempted) void load();
		}
	}
}

function dismiss() {
	if (blocked.value || !active.value) return;
	const item = active.value;
	active.value = null;
	clearTimeout(expiry);
	void recordPromotionEvent(item.id, props.page, item.version, 'dismissed').catch(() => undefined);
}

watch(
	() => props.page,
	() => {
		generation++;
		loading = false;
		attempted = false;
		active.value = null;
		clearTimeout(expiry);
		void load();
	},
	{ immediate: true }
);
watch(blocked, (value) => {
	if (!value) void load();
});
onBeforeUnmount(() => {
	generation++;
	clearTimeout(expiry);
});
</script>
