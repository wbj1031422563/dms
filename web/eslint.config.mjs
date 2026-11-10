import js from '@eslint/js';
import tsPlugin from '@typescript-eslint/eslint-plugin';
import tsParser from '@typescript-eslint/parser';
import vue from 'eslint-plugin-vue';
import vueParser from 'vue-eslint-parser';
import globals from 'globals';

// 保留既有规则口径；忽略项迁入 flat config，Vue 3 不再混用 Vue 2 配置。
const legacyRules = {
	'vue/custom-event-name-casing': 'off',
	'vue/attributes-order': 'off',
	'vue/one-component-per-file': 'off',
	'vue/html-closing-bracket-newline': 'off',
	'vue/max-attributes-per-line': 'off',
	'vue/multiline-html-element-content-newline': 'off',
	'vue/singleline-html-element-content-newline': 'off',
	'vue/attribute-hyphenation': 'off',
	'vue/html-self-closing': 'off',
	'vue/no-multiple-template-root': 'off',
	'vue/require-default-prop': 'off',
	'vue/no-v-model-argument': 'off',
	'vue/no-arrow-functions-in-watch': 'off',
	'vue/no-template-key': 'off',
	'vue/no-v-html': 'off',
	'vue/comment-directive': 'off',
	'vue/no-deprecated-v-on-native-modifier': 'off',
	'vue/multi-word-component-names': 'off',
	'vue/no-unused-vars': 'off',
	'no-useless-escape': 'off',
	'no-sparse-arrays': 'off',
	'no-prototype-builtins': 'off',
	'no-constant-condition': 'off',
	'no-use-before-define': 'off',
	'no-restricted-globals': 'off',
	'no-restricted-syntax': 'off',
	'generator-star-spacing': 'off',
	'no-unreachable': 'off',
	'no-case-declarations': 'off',
	'no-unused-vars': 'warn',
	'no-console': 'error',
	'no-redeclare': 'off',
};

export default [
	{ ignores: ['**/node_modules/**', '**/dist/**', '**/lib/**', 'public/**', 'mock/**', 'bin/**', 'build/**', 'config/**', 'src/assets/**'] },
	{
		files: ['**/*.{js,jsx,mjs,cjs,ts,tsx,vue}'],
		languageOptions: {
			ecmaVersion: 'latest',
			sourceType: 'module',
			globals: { ...globals.browser, ...globals.node },
		},
		linterOptions: { reportUnusedDisableDirectives: 'warn' },
		rules: js.configs.recommended.rules,
	},
	{ files: ['**/*.jsx'], languageOptions: { parserOptions: { ecmaFeatures: { jsx: true } } } },
	...vue.configs['flat/essential'],
	{ files: ['**/*.{js,jsx,mjs,cjs,ts,tsx,vue}'], rules: legacyRules },
	{
		files: ['**/*.{ts,tsx,vue}'],
		languageOptions: { parser: tsParser },
		plugins: { '@typescript-eslint': tsPlugin },
		rules: {
			'no-undef': 'off',
			'no-unused-vars': 'off',
			'@typescript-eslint/no-unused-vars': ['warn', { argsIgnorePattern: '^_', varsIgnorePattern: '^_' }],
			'@typescript-eslint/no-redeclare': 'error',
		},
	},
	{
		files: ['**/*.vue'],
		languageOptions: { parser: vueParser, parserOptions: { parser: tsParser, extraFileExtensions: ['.vue'] } },
		// 保留真实模板解析错误，防止构建前把损坏的模板当作检查通过。
		rules: { 'vue/no-parsing-error': 'error' },
	},
];
