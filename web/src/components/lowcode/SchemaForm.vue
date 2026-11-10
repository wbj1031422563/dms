<template>
	<el-form label-width="96px" class="lowcode-schema-form" :disabled="disabled">
		<template v-for="field in entries" :key="field.name">
			<el-form-item
				v-if="isVisible(field)"
				:label="fieldLabel(field)"
				:required="Boolean(field.schema.required)"
				:error="fieldErrors[field.name]"
				:data-schema-field="field.name"
			>
				<el-select
					v-if="field.schema.type === 'enum'"
					:model-value="fieldValue(field)"
					class="lowcode-schema-form__control"
					@update:model-value="(value) => updateField(field.name, value)"
				>
					<el-option
						v-for="item in optionItems(field.schema.items)"
						:key="String(optionValue(item))"
						:label="optionLabel(item)"
						:value="optionValue(item)"
					/>
				</el-select>
				<el-input-number
					v-else-if="field.schema.type === 'int'"
					:model-value="fieldValue(field)"
					:min="fieldMin(field)"
					:max="fieldMax(field)"
					class="lowcode-schema-form__control"
					@update:model-value="(value) => updateField(field.name, value)"
				/>
				<el-switch
					v-else-if="field.schema.type === 'bool'"
					:model-value="Boolean(fieldValue(field))"
					@update:model-value="(value) => updateField(field.name, value)"
				/>
				<el-select
					v-else-if="field.schema.type === 'array' && Array.isArray(field.schema.items)"
					:model-value="fieldValue(field)"
					multiple
					collapse-tags
					class="lowcode-schema-form__control"
					@update:model-value="(value) => updateField(field.name, value)"
				>
					<el-option
						v-for="item in optionItems(field.schema.items)"
						:key="String(optionValue(item))"
						:label="optionLabel(item)"
						:value="optionValue(item)"
					/>
				</el-select>
				<el-input
					v-else-if="field.schema.type === 'array'"
					:model-value="arrayDraft[field.name] || '[]'"
					class="lowcode-schema-form__control"
					placeholder="请输入 JSON 数组，例如 [1, 2]"
					@focus="arrayFocused[field.name] = true"
					@blur="syncArrayField(field.name)"
					@update:model-value="(value) => { arrayDraft[field.name] = value; arrayDirty[field.name] = true; }"
				/>
				<el-input
					v-else-if="field.schema.type === 'textarea' || field.schema.type === 'json'"
					:model-value="fieldValue(field)"
					type="textarea"
					:rows="field.schema.type === 'json' ? 4 : 3"
					class="lowcode-schema-form__control"
					@update:model-value="(value) => updateField(field.name, value)"
				/>
				<el-input
					v-else-if="field.schema.type === 'url'"
					:model-value="fieldValue(field)"
					type="url"
					:placeholder="field.schema.placeholder || '仅支持站内路径或 HTTPS 地址'"
					class="lowcode-schema-form__control"
					@update:model-value="(value) => updateField(field.name, value)"
				/>
				<el-input
					v-else
					:model-value="fieldValue(field)"
					:placeholder="field.schema.placeholder || ''"
					class="lowcode-schema-form__control"
					@update:model-value="(value) => updateField(field.name, value)"
				/>
				<div v-if="field.schema.note || field.schema.description" class="lowcode-schema-form__note">
					{{ field.schema.note || field.schema.description }}
				</div>
			</el-form-item>
		</template>
	</el-form>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue';
import { ElMessage } from 'element-plus';
import { normalizeSchemaValues, schemaFieldVisible } from '/@/utils/schemaValues';

type SchemaField = Record<string, any>;

const props = withDefaults(
	defineProps<{
		modelValue: Record<string, any>;
		schema?: Record<string, SchemaField>;
		fieldLabels?: Record<string, string>;
		disabled?: boolean;
	}>(),
	{
		schema: () => ({}),
		fieldLabels: () => ({}),
	}
);

const emit = defineEmits<{
	(e: 'update:modelValue', value: Record<string, any>): void;
}>();

const arrayDraft = reactive<Record<string, string>>({});
const arrayFocused = reactive<Record<string, boolean>>({});
const arraySeen = reactive<Record<string, string>>({});
const arrayDirty = reactive<Record<string, boolean>>({});
const fieldErrors = ref<Record<string, string>>({});
const entries = computed(() =>
	Object.entries(props.schema || {}).map(([name, schema]) => ({
		name,
		schema: schema || {},
	}))
);

function cloneValue(value: any) {
	return value === undefined ? undefined : JSON.parse(JSON.stringify(value));
}

function syncDrafts() {
	for (const field of entries.value) {
		if (field.schema.type !== 'array' || Array.isArray(field.schema.items) || arrayFocused[field.name]) continue;
		const value = props.modelValue?.[field.name] === undefined ? field.schema.default : props.modelValue[field.name];
		const snapshot = JSON.stringify(value) ?? '__unset__';
		if (!(field.name in arrayDraft) || arraySeen[field.name] !== snapshot) {
			arrayDraft[field.name] = JSON.stringify(Array.isArray(value) ? value : []);
			arrayDirty[field.name] = false;
		}
		arraySeen[field.name] = snapshot;
	}
}

watch(() => props.schema, syncDrafts, { deep: true, immediate: true });
watch(() => props.modelValue, syncDrafts, { deep: true });

function fieldLabel(field: { name: string; schema: SchemaField }) {
	return field.schema.label || props.fieldLabels?.[field.name] || field.name;
}

function fieldValue(field: { name: string; schema: SchemaField }) {
	const value = props.modelValue?.[field.name] === undefined ? cloneValue(field.schema.default) : props.modelValue[field.name];
	if (field.schema.type === 'json' && value && typeof value === 'object') {
		return JSON.stringify(value, null, 2);
	}
	return value === undefined ? '' : value;
}

function updateField(name: string, value: any) {
	delete fieldErrors.value[name];
	emit('update:modelValue', { ...(props.modelValue || {}), [name]: value });
}

function optionItems(items: any) {
	return Array.isArray(items) ? items : [];
}

function optionValue(item: any) {
	return item && typeof item === 'object' ? item.value : item;
}

function optionLabel(item: any) {
	return String(item && typeof item === 'object' ? item.label ?? item.value : item);
}

function fieldMin(field: { name: string; schema: SchemaField }) {
	return Number.isInteger(field.schema.min) ? field.schema.min : field.name === 'interval' ? 500 : 1;
}

function fieldMax(field: { name: string; schema: SchemaField }) {
	return Number.isInteger(field.schema.max) ? field.schema.max : field.name === 'interval' ? 60000 : 50;
}

function isVisible(field: { name: string; schema: SchemaField }) {
	return schemaFieldVisible(props.schema, props.modelValue, field.name);
}

function syncArrayField(name: string) {
	arrayFocused[name] = false;
	if (!arrayDirty[name] && props.modelValue[name] === undefined && props.schema[name]?.default === undefined) return;
	try {
		const parsed = JSON.parse(arrayDraft[name] || '[]');
		if (!Array.isArray(parsed)) throw new Error('not-array');
		updateField(name, parsed);
	} catch {
		fieldErrors.value[name] = '请输入合法的 JSON 数组';
		ElMessage.warning(`${fieldLabel({ name, schema: props.schema?.[name] || {} })}必须是合法的 JSON 数组`);
	}
}

/** 保存前由调用方调用；全部校验通过后才写回规范化值。 */
function sync() {
	const next = { ...(props.modelValue || {}) };
	fieldErrors.value = {};
	for (const field of entries.value) {
		if (field.schema.type === 'array' && !Array.isArray(field.schema.items)) {
			if (!arrayDirty[field.name] && next[field.name] === undefined && field.schema.default === undefined) continue;
			try {
				const parsed = JSON.parse(arrayDraft[field.name] || '[]');
				if (!Array.isArray(parsed)) throw new Error('not-array');
				next[field.name] = parsed;
			} catch {
				fieldErrors.value[field.name] = '请输入合法的 JSON 数组';
				ElMessage.warning(`${fieldLabel(field)}必须是合法的 JSON 数组`);
				return false;
			}
		}
	}
	const result = normalizeSchemaValues(props.schema, next);
	fieldErrors.value = result.errors;
	const first = Object.keys(result.errors)[0];
	if (first) {
		ElMessage.warning(`${fieldLabel({ name: first, schema: props.schema[first] })}：${result.errors[first]}`);
		return false;
	}
	emit('update:modelValue', result.values);
	return true;
}

defineExpose({ sync });
</script>

<style scoped lang="scss">
.lowcode-schema-form__control {
	width: 100%;
}

.lowcode-schema-form :deep(.el-form-item__content) {
	min-width: 0;
}

.lowcode-schema-form__note {
	margin-top: 4px;
	color: var(--el-text-color-secondary);
	font-size: 12px;
	line-height: 1.4;
}

@media (max-width: 600px) {
	.lowcode-schema-form :deep(.el-form-item) {
		display: block;
		margin-bottom: 14px;
	}
	.lowcode-schema-form :deep(.el-form-item__label) {
		display: block;
		width: auto !important;
		padding: 0;
		line-height: 1.5;
		text-align: left;
	}
	.lowcode-schema-form :deep(.el-form-item__content) {
		margin-left: 0 !important;
	}
}
</style>
