<template>
	<el-button @click="open">门户菜单</el-button>
	<PageDialog
		v-model="visible"
		title="门户菜单"
		width="820px"
		:close-on-click-modal="!saving"
		:close-on-press-escape="!saving"
		:show-close="!saving"
	>
		<PageState v-if="loading" kind="loading" title="正在加载门户菜单" />
		<PageState v-else-if="failed" kind="error" title="门户菜单加载失败" action-label="重试" @action="load" />
		<template v-else-if="version">
			<p class="nav-editor__hint">菜单分组显示在门户顶部，快捷区直接显示入口。保存后即时生效，用户只看到自己有权访问的入口。</p>
			<el-alert v-if="stale" title="菜单已被其他管理员修改，请重新加载后再保存。" type="warning" :closable="false" />
			<el-alert v-if="error" :title="error" type="error" :closable="false" />
			<el-empty v-if="!groups.length" description="暂无自定义分组" :image-size="56" />
			<fieldset v-for="(group, groupIndex) in groups" :key="groupIndex" class="nav-editor__group" :disabled="saving">
				<div class="nav-editor__row">
					<el-input v-model="group.name" :aria-label="`分组 ${groupIndex + 1} 名称`" maxlength="40" placeholder="分组名称" />
					<el-select v-model="group.placement" :aria-label="`分组 ${groupIndex + 1} 位置`">
						<el-option value="menu" label="顶部门单" />
						<el-option value="shortcuts" label="快捷区" />
					</el-select>
				</div>
				<PageTableActions :label="`分组 ${groupIndex + 1} 操作`">
					<el-button size="small" :disabled="groupIndex === 0" @click="move(groups, groupIndex, -1)">上移分组</el-button>
					<el-button size="small" :disabled="groupIndex === groups.length - 1" @click="move(groups, groupIndex, 1)">下移分组</el-button>
					<el-button size="small" link type="danger" @click="groups.splice(groupIndex, 1)">移除分组</el-button>
				</PageTableActions>
				<ul v-if="group.items.length" class="nav-editor__entries">
					<li v-for="(item, itemIndex) in group.items" :key="referenceKey(item)" class="nav-editor__entry">
						<span>{{ kindLabel[item.kind] }} · {{ optionsByKey.get(referenceKey(item))?.name || `入口 ${item.id} 已不可用` }}</span>
						<PageTableActions :label="`入口 ${itemIndex + 1} 操作`">
							<el-button size="small" link :disabled="itemIndex === 0" @click="move(group.items, itemIndex, -1)">上移</el-button>
							<el-button size="small" link :disabled="itemIndex === group.items.length - 1" @click="move(group.items, itemIndex, 1)">下移</el-button>
							<el-button size="small" link type="danger" @click="group.items.splice(itemIndex, 1)">移除</el-button>
						</PageTableActions>
					</li>
				</ul>
				<el-select
					:model-value="''"
					:aria-label="`分组 ${groupIndex + 1} 添加入口`"
					filterable
					placement="top-start"
					placeholder="选择专题、系统菜单或登记应用"
					:disabled="saving || group.items.length >= 20"
					@change="addReference(group, $event)"
				>
					<el-option
						v-for="option in options"
						:key="referenceKey(option)"
						:value="referenceKey(option)"
						:label="`${kindLabel[option.kind]} · ${option.name}`"
						:disabled="groups.some((row) => row.placement === group.placement && row.items.some((item) => referenceKey(item) === referenceKey(option)))"
					/>
				</el-select>
			</fieldset>
			<el-button size="small" :disabled="saving || groups.length >= 12" @click="groups.push({ name: '', placement: 'menu', items: [] })">添加分组</el-button>
		</template>
		<template #footer>
			<el-button v-if="stale" :disabled="saving" @click="load">重新加载</el-button>
			<el-button v-if="configured" :disabled="saving || stale || loading || failed" @click="restoreDefault">恢复默认专题菜单</el-button>
			<el-button type="primary" :loading="saving" :disabled="!version || loading || failed || stale" @click="save(groups)">保存菜单</el-button>
		</template>
	</PageDialog>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import { getNavigationSettings, saveNavigationSettings, type NavigationGroup, type NavigationReference, type NavigationSettings } from '/@/api/portal';
import PageDialog from '/@/components/page/PageDialog.vue';
import PageState from '/@/components/page/PageState.vue';
import PageTableActions from '/@/components/page/PageTableActions.vue';

const visible = ref(false);
const loading = ref(false);
const saving = ref(false);
const failed = ref(false);
const stale = ref(false);
const error = ref('');
const version = ref('');
const configured = ref(false);
const groups = ref<NavigationGroup[]>([]);
const options = ref<NavigationSettings['options']>([]);
const kindLabel = { topic: '专题', menu: '系统菜单', app: '应用' };
const optionsByKey = computed(() => new Map(options.value.map((item) => [referenceKey(item), item])));

function referenceKey(item: NavigationReference) {
	return `${item.kind}:${item.id}`;
}

function move<T>(rows: T[], index: number, step: number) {
	const target = index + step;
	if (target < 0 || target >= rows.length) return;
	const [row] = rows.splice(index, 1);
	rows.splice(target, 0, row);
}

function addReference(group: NavigationGroup, key: string) {
	const option = optionsByKey.value.get(key);
	if (option && !group.items.some((item) => referenceKey(item) === key)) group.items.push({ kind: option.kind, id: option.id });
}

function apply(data: NavigationSettings) {
	version.value = data.version;
	configured.value = data.configured;
	groups.value = data.groups;
	options.value = data.options;
}

async function load() {
	if (loading.value || saving.value) return;
	loading.value = true;
	failed.value = false;
	error.value = '';
	try {
		const { data } = await getNavigationSettings();
		if (!data || !Array.isArray(data.groups) || !Array.isArray(data.options) || !/^[a-f0-9]{64}$/.test(data.version)) throw new Error('invalid menu');
		apply(data);
		stale.value = false;
	} catch {
		failed.value = true;
	} finally {
		loading.value = false;
	}
}

function open() {
	visible.value = true;
	void load();
}

async function save(value: NavigationGroup[] | null) {
	if (loading.value || saving.value || stale.value || !version.value) return;
	error.value = '';
	const groupsToSave = value?.map((group) => ({ ...group, name: group.name.trim() })) ?? null;
	if (groupsToSave?.some((group) => !group.name || !group.items.length)) {
		error.value = '请填写所有分组名称，并为每个分组选择至少一个入口。';
		return;
	}
	saving.value = true;
	try {
		const { data } = await saveNavigationSettings(version.value, groupsToSave);
		apply(data);
		visible.value = false;
		ElMessage.success('门户菜单已保存');
	} catch (cause: unknown) {
		const failure = cause as { code?: number; response?: { status?: number } };
		stale.value = failure.code === 409 || failure.response?.status === 409;
		if (!stale.value) error.value = '保存失败，请检查分组名称、重复入口及失效引用。';
	} finally {
		saving.value = false;
	}
}

async function restoreDefault() {
	try {
		await ElMessageBox.confirm('恢复后顶部按当前权限自动显示已发布专题，自定义分组和快捷区将被清除。', '恢复默认专题菜单');
	} catch {
		return;
	}
	await save(null);
}
</script>

<style scoped lang="scss">
.nav-editor__hint {
	margin: 0 0 var(--dms-space-4);
	color: var(--dms-text-secondary);
}
.nav-editor__group {
	display: grid;
	gap: var(--dms-space-3);
	min-inline-size: 0;
	margin: var(--dms-space-3) 0;
	padding: var(--dms-space-3);
	border: 1px solid var(--dms-line);
	border-radius: var(--dms-radius-md);
}
.nav-editor__row {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: var(--dms-space-2);
}
.nav-editor__entries {
	margin: 0;
	padding: 0;
	list-style: none;
}
.nav-editor__entry {
	display: flex;
	align-items: center;
	justify-content: space-between;
	flex-wrap: wrap;
	gap: var(--dms-space-2);
	padding: var(--dms-space-2) 0;
	overflow-wrap: anywhere;
}
</style>
