/** 受控表单的即时校验；服务端契约仍为最终写入边界。 */
export type SchemaDefinition = Record<string, Record<string, any>>;
export function schemaValue(schema: SchemaDefinition, values: Record<string, unknown>, name: string) {
	return values[name] === undefined ? schema[name]?.default : values[name];
}
export function schemaFieldVisible(schema: SchemaDefinition, values: Record<string, unknown>, name: string) {
	const rule = schema[name]?.visibleWhen;
	if (!rule || typeof rule !== 'object') return true;
	const value = schemaValue(schema, values, rule.field);
	return Array.isArray(rule.in) ? rule.in.includes(value) : 'equals' in rule ? value === rule.equals : true;
}

export function normalizeSchemaValues(schema: SchemaDefinition, input: Record<string, any>) {
	const values = { ...input };
	const errors: Record<string, string> = {};
	for (const [name, field] of Object.entries(schema)) {
		if (values[name] === undefined && field.default !== undefined) values[name] = JSON.parse(JSON.stringify(field.default));
	}
	for (const [name, field] of Object.entries(schema)) {
		let value = values[name];
		if (field.type === 'json' && typeof value === 'string' && value.trim()) {
			try {
				value = JSON.parse(value);
				values[name] = value;
			} catch {
				errors[name] = '请输入合法的 JSON 对象';
				continue;
			}
		}
		const empty =
			value == null || value === '' || (Array.isArray(value) && !value.length) || (typeof value === 'object' && value && !Object.keys(value).length);
		if (field.required && schemaFieldVisible(schema, values, name) && empty) {
			errors[name] = '此项不能为空';
			continue;
		}
		if (value === undefined) continue;
		if (field.type === 'int') {
			const min = field.min ?? (name === 'interval' ? 500 : 1),
				max = field.max ?? (name === 'interval' ? 60000 : 50);
			if (typeof value !== 'number' || !Number.isInteger(value) || value < min || value > max) errors[name] = `请输入 ${min}～${max} 的整数`;
		} else if (field.type === 'bool') {
			if (typeof value !== 'boolean') errors[name] = '请选择是或否';
		} else if (['string', 'textarea', 'url'].includes(field.type)) {
			if (typeof value !== 'string' || value.length > 255) errors[name] = '请输入不超过 255 字的文本';
			else if (/^(javascript|data|vbscript):/i.test(value.trim())) errors[name] = '不支持脚本或数据协议';
			else if ((field.type === 'url' || name.toLowerCase().endsWith('href')) && value && !/^(\/|https:\/\/)/.test(value))
				errors[name] = '仅支持站内路径或 HTTPS 地址';
		} else if (field.type === 'enum') {
			if (!Array.isArray(field.items) || !field.items.some((item: any) => (item && typeof item === 'object' ? item.value : item) === value))
				errors[name] = '请选择有效选项';
		} else if (field.type === 'json') {
			if (!value || typeof value !== 'object' || Array.isArray(value) || Object.keys(value).length > 24)
				errors[name] = '请输入最多 24 个字段的 JSON 对象';
		} else if (field.type === 'array') {
			if (!Array.isArray(value) || value.length < (field.minItems ?? 0) || value.length > (field.maxItems ?? 100))
				errors[name] = `数量需在 ${field.minItems ?? 0}～${field.maxItems ?? 100} 之间`;
			else if (
				Array.isArray(field.items) &&
				value.some((item) => !field.items.some((option: any) => (option && typeof option === 'object' ? option.value : option) === item))
			)
				errors[name] = '包含不支持的选项';
			else if (field.items === 'int' && value.some((item) => typeof item !== 'number' || !Number.isInteger(item)))
				errors[name] = '数组每一项都必须是整数';
			else if (field.items === 'string' && value.some((item) => typeof item !== 'string' || item.length > 255))
				errors[name] = '数组每一项都必须是有效文本';
		}
	}
	return { values, errors };
}
