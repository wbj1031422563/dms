<template>
	<fs-page>
		<p class="page-lead">
			<el-text type="info" size="small">今日值得知道的消息快览，按分类筛选浏览各类日常贴士。</el-text>
		</p>
		<div class="category-filter" role="tablist" aria-label="贴士分类">
			<button
				v-for="c in categoryChips"
				:key="c.value || '__all__'"
				type="button"
				class="category-filter__btn"
				:class="{
					'is-active': category === c.value,
					'category-filter__btn--all': !c.value,
				}"
				:style="c.color ? { '--chip-color': c.color } : undefined"
				role="tab"
				:aria-selected="category === c.value"
				@click="selectCategory(c.value)"
			>
				<span
					v-if="c.color"
					class="category-filter__dot"
					:style="{ background: c.color }"
					aria-hidden="true"
				/>
				{{ c.label }}
			</button>
		</div>
		<el-form :inline="true" class="query-form">
			<el-form-item label="关键词">
				<el-input v-model="keyword" clearable placeholder="标题/摘要" style="width: 200px" @keyup.enter="onSearch" />
			</el-form-item>
			<el-form-item label="重要程度">
				<el-select v-model="importance" clearable placeholder="全部" style="width: 120px" @change="fetchList">
					<el-option label="一般" value="normal" />
					<el-option label="重要" value="important" />
				</el-select>
			</el-form-item>
			<el-form-item label="时间">
				<el-select v-model="timeRange" style="width: 120px" @change="fetchList">
					<el-option label="全部" value="all" />
					<el-option label="今日" value="today" />
					<el-option label="本周" value="week" />
				</el-select>
			</el-form-item>
			<el-form-item>
				<el-button type="primary" @click="onSearch">查询</el-button>
				<el-button @click="onReset">重置</el-button>
			</el-form-item>
		</el-form>

		<div v-loading="loading" class="tip-grid-wrap">
			<div v-if="rows.length" class="tip-grid">
				<article
					v-for="row in rows"
					:key="row.id"
					class="tip-card"
					:class="{
						'tip-card--important': row.importance === 'important',
						'tip-card--pinned': row.is_pinned,
					}"
					:style="tipCardStyle(row)"
					role="button"
					tabindex="0"
					@click="openDetail(row.id)"
					@keyup.enter="openDetail(row.id)"
				>
					<header class="tip-card__header">
						<div class="tip-card__tags">
							<span class="tip-card__category">{{ row.category_name || '贴士' }}</span>
							<el-tag v-if="row.importance === 'important'" size="small" type="danger" effect="dark" round>
								重要
							</el-tag>
							<el-tag v-if="row.is_pinned" size="small" type="warning" effect="plain" round>置顶</el-tag>
						</div>
					</header>
					<h3 class="tip-card__title">{{ row.title }}</h3>
					<p v-if="row.summary" class="tip-card__summary">{{ row.summary }}</p>
					<p v-else class="tip-card__summary tip-card__summary--empty">点击查看详情</p>
					<footer class="tip-card__footer">
						<time v-if="displayTime(row)" class="tip-card__time">{{ displayTime(row) }}</time>
						<span class="tip-card__link">
							详情
							<el-icon><ArrowRight /></el-icon>
						</span>
					</footer>
				</article>
			</div>
			<el-empty v-else-if="!loading" class="tip-grid-empty" description="暂无贴士" />
		</div>
	</fs-page>
</template>

<script lang="ts" setup name="dailyTipsCenter">
import { computed, onMounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ArrowRight } from '@element-plus/icons-vue';
import * as api from '/@/views/daily_tips/api';
import { DAILY_TIPS_CENTER_DETAIL_NAME } from '/@/views/daily_tips/routes';

const route = useRoute();
const router = useRouter();
const loading = ref(false);
const rows = ref<any[]>([]);
const categories = ref<any[]>([]);
const category = ref('');
const keyword = ref('');
const importance = ref('');
const timeRange = ref('all');

const DEFAULT_ACCENT = '#409eff';

function parseAccent(color: string | undefined): string {
	const c = (color || '').trim();
	return /^#[0-9a-fA-F]{3,8}$/.test(c) ? c : DEFAULT_ACCENT;
}

const categoryChips = computed(() => [
	{ value: '', label: '全部', color: '' },
	...categories.value.map((c) => ({
		value: c.code,
		label: c.name,
		
		color: parseAccent(c.color),
	})),
]);

function tipCardStyle(row: any) {
	const accent = parseAccent(row.category_color);
	return {
		'--tip-accent': accent,
		'--tip-accent-soft': `${accent}18`,
	};
}

function displayTime(row: any): string {
	const raw = row.publish_start || row.create_datetime;
	if (!raw) return '';
	const s = String(raw);
	return s.length >= 10 ? s.slice(0, 10) : s;
}

function selectCategory(code: string) {
	if (category.value === code) return;
	category.value = code;
	fetchList();
}

async function loadCategories() {
	const res: any = await api.dailyTipsCategories();
	categories.value = res?.data ?? [];
}

async function fetchList() {
	loading.value = true;
	try {
		const res: any = await api.dailyTipsGetList({
			limit: 200,
			category: category.value || undefined,
			keyword: keyword.value || undefined,
			importance: importance.value || undefined,
			time_range: timeRange.value,
		});
		rows.value = res?.data?.data ?? res?.data ?? [];
	} finally {
		loading.value = false;
	}
}

function onSearch() {
	fetchList();
}

function onReset() {
	category.value = '';
	keyword.value = '';
	importance.value = '';
	timeRange.value = 'all';
	fetchList();
}

function openDetail(id: number) {
	router
		.push({
			name: DAILY_TIPS_CENTER_DETAIL_NAME,
			params: { tipId: String(id) },
			query: { from: encodeURIComponent(route.fullPath) },
		})
		.catch(() => {});
}

onMounted(async () => {
	await loadCategories();
	await fetchList();
});
</script>

<style scoped lang="scss">
.page-lead {
	margin: 0 0 12px;
}

.category-filter {
	display: flex;
	flex-wrap: wrap;
	align-items: center;
	gap: 10px;
	margin-bottom: 16px;
	padding: 10px 12px;
	border-radius: 10px;
	background: var(--el-fill-color-lighter);
	border: 1px solid var(--el-border-color-extra-light);
}

.category-filter__btn {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	margin: 0;
	padding: 7px 16px;
	font-size: 13px;
	font-weight: 500;
	line-height: 1.3;
	font-family: inherit;
	border-radius: 999px;
	border: 1px solid var(--el-border-color-light);
	background: var(--el-bg-color);
	color: var(--el-text-color-regular);
	cursor: pointer;
	transition:
		color 0.2s ease,
		background 0.2s ease,
		border-color 0.2s ease,
		box-shadow 0.2s ease;

	&:hover:not(.is-active) {
		border-color: var(--el-color-primary-light-5);
		color: var(--el-color-primary);
		box-shadow: 0 1px 4px rgba(15, 23, 42, 0.06);
	}

	&--all.is-active {
		background: var(--el-color-primary);
		border-color: var(--el-color-primary);
		color: #fff;
		box-shadow: 0 2px 8px rgba(64, 158, 255, 0.28);
	}

	&:not(.category-filter__btn--all):not(.is-active) {
		color: var(--chip-color, var(--el-text-color-regular));
		border-color: color-mix(in srgb, var(--chip-color, var(--el-border-color)) 40%, var(--el-border-color));
		background: color-mix(in srgb, var(--chip-color, transparent) 10%, var(--el-bg-color));
	}

	&:not(.category-filter__btn--all).is-active {
		background: var(--chip-color, var(--el-color-primary));
		border-color: var(--chip-color, var(--el-color-primary));
		color: #fff;
		box-shadow: 0 2px 8px color-mix(in srgb, var(--chip-color, #409eff) 35%, transparent);
	}

	&:focus-visible {
		outline: 2px solid var(--el-color-primary);
		outline-offset: 2px;
	}
}

.category-filter__dot {
	width: 7px;
	height: 7px;
	border-radius: 50%;
	flex-shrink: 0;
	box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.5);
}

.tip-grid-wrap {
	min-height: 200px;
}

.tip-grid {
	display: grid;
	grid-template-columns: repeat(1, minmax(0, 1fr));
	gap: 16px;

	@media (min-width: 640px) {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}

	@media (min-width: 992px) {
		grid-template-columns: repeat(3, minmax(0, 1fr));
	}

	@media (min-width: 1400px) {
		grid-template-columns: repeat(4, minmax(0, 1fr));
	}
}

.tip-grid-empty {
	grid-column: 1 / -1;
	padding: 48px 0;
}

.tip-card {
	position: relative;
	display: flex;
	flex-direction: column;
	min-height: 168px;
	padding: 16px 16px 14px;
	border-radius: 12px;
	border: 1px solid var(--el-border-color-lighter);
	background: var(--el-bg-color);
	box-shadow:
		0 1px 2px rgba(15, 23, 42, 0.04),
		0 4px 12px rgba(15, 23, 42, 0.03);
	cursor: pointer;
	overflow: hidden;
	transition:
		transform 0.22s ease,
		box-shadow 0.22s ease,
		border-color 0.22s ease;

	&::before {
		content: '';
		position: absolute;
		left: 0;
		top: 0;
		bottom: 0;
		width: 4px;
		background: var(--tip-accent, var(--el-color-primary));
		border-radius: 12px 0 0 12px;
		opacity: 0.9;
	}

	&:hover {
		transform: translateY(-3px);
		border-color: var(--tip-accent, var(--el-color-primary-light-5));
		box-shadow: 0 8px 20px rgba(15, 23, 42, 0.08);

		.tip-card__link {
			color: var(--tip-accent, var(--el-color-primary));
			transform: translateX(2px);
		}
	}

	&:focus-visible {
		outline: 2px solid var(--tip-accent, var(--el-color-primary));
		outline-offset: 2px;
	}

	&--important {
		border-color: color-mix(in srgb, var(--el-color-danger) 35%, var(--el-border-color-lighter));

		&::before {
			background: var(--el-color-danger);
		}
	}

	&--pinned .tip-card__title::after {
		content: '';
		display: inline-block;
		width: 6px;
		height: 6px;
		margin-left: 6px;
		border-radius: 50%;
		background: var(--el-color-warning);
		vertical-align: middle;
		box-shadow: 0 0 0 2px color-mix(in srgb, var(--el-color-warning) 25%, transparent);
	}
}

.tip-card__header {
	position: relative;
	z-index: 1;
	margin-bottom: 10px;
}

.tip-card__tags {
	display: flex;
	flex-wrap: wrap;
	align-items: center;
	gap: 6px;
}

.tip-card__category {
	display: inline-flex;
	align-items: center;
	padding: 2px 10px;
	font-size: 11px;
	font-weight: 600;
	line-height: 1.5;
	color: var(--tip-accent, var(--el-color-primary));
	background: var(--tip-accent-soft, var(--el-color-primary-light-9));
	border-radius: 999px;
	letter-spacing: 0.02em;
}

.tip-card__title {
	position: relative;
	z-index: 1;
	margin: 0 0 8px;
	padding-left: 2px;
	font-size: 15px;
	font-weight: 600;
	line-height: 1.45;
	color: var(--el-text-color-primary);
	display: -webkit-box;
	-webkit-line-clamp: 2;
	line-clamp: 2;
	-webkit-box-orient: vertical;
	overflow: hidden;
}

.tip-card__summary {
	position: relative;
	z-index: 1;
	flex: 1;
	margin: 0;
	padding-left: 2px;
	font-size: 13px;
	line-height: 1.55;
	color: var(--el-text-color-secondary);
	display: -webkit-box;
	-webkit-line-clamp: 3;
	line-clamp: 3;
	-webkit-box-orient: vertical;
	overflow: hidden;

	&--empty {
		color: var(--el-text-color-placeholder);
		font-style: italic;
	}
}

.tip-card__footer {
	position: relative;
	z-index: 1;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	margin-top: 12px;
	padding-top: 10px;
	border-top: 1px dashed var(--el-border-color-extra-light);
}

.tip-card__time {
	font-size: 12px;
	color: var(--el-text-color-placeholder);
	white-space: nowrap;
}

.tip-card__link {
	display: inline-flex;
	align-items: center;
	gap: 2px;
	font-size: 12px;
	font-weight: 500;
	color: var(--el-text-color-secondary);
	transition:
		color 0.2s ease,
		transform 0.2s ease;

	.el-icon {
		font-size: 12px;
	}
}
</style>
