import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, renameSync, unlinkSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import test from 'node:test';
import { ESLint } from 'eslint';
import { changedTargets, parseArgs, selectWebTargets, summarize, toolingChanged, webRoot } from './frontend-quality.mjs';

const eslint = new ESLint({ cwd: webRoot });
const lint = (source, file = 'src/components/page/QualityProbe.vue') => eslint.lintText(source, { filePath: resolve(webRoot, file) });

test('Vue 3 setup + TypeScript props/template 能正确解析', async () => {
	const result = await lint(
		'<template><div>{{ props.title }}</div></template>\n<script setup lang="ts">const props = defineProps<{ title: string }>();</script>'
	);
	assert.deepEqual(summarize(result), { files: 1, errors: 0, warnings: 0 });
});

test('TypeScript 重复声明被拒绝，规则不再抛 context.getScope', async () => {
	const result = await lint('let duplicate: number = 1; let duplicate: number = 2; export { duplicate };', 'src/quality-probe.ts');
	assert(result[0].messages.some((item) => item.ruleId === '@typescript-eslint/no-redeclare'));
});

test('非法 TS 语法不能通过', async () => {
	const result = await lint('const broken: = 1;', 'src/quality-probe.ts');
	assert(result[0].fatalErrorCount > 0);
});

test('JSX/TSX 文件正确解析', async () => {
	for (const extension of ['jsx', 'tsx']) {
		const result = await lint('export const view = () => <div>probe</div>;', `src/quality-probe.${extension}`);
		assert.deepEqual(summarize(result), { files: 1, errors: 0, warnings: 0 });
	}
});

test('Vue TypeScript 的尖括号断言不会被误当成 JSX', async () => {
	const result = await lint(
		'<template><div /></template>\n<script setup lang="ts">const target = <HTMLElement | null>null; defineExpose({ target });</script>'
	);
	assert.deepEqual(summarize(result), { files: 1, errors: 0, warnings: 0 });
});

test('损坏的 Vue 模板不能通过', async () => {
	const result = await lint('<template><div></section></template>');
	assert(result[0].messages.some((item) => item.ruleId === 'vue/no-parsing-error'));
});

test('console 和未用变量仍被检测，空变量不能靠配置掩盖', async () => {
	const result = await lint('const unused: number = 1; console.log("probe");', 'src/quality-probe.ts');
	assert(result[0].messages.some((item) => item.ruleId === 'no-console' && item.severity === 2));
	assert(result[0].messages.some((item) => item.ruleId === '@typescript-eslint/no-unused-vars'));
	assert(summarize(result).warnings > 0);
});

test('CLI 拒绝遗漏/未知参数与错误模式', () => {
	assert.throws(() => parseArgs(['--base']));
	assert.throws(() => parseArgs(['--platfrom']));
	assert.throws(() => parseArgs(['--platform', '--base', 'HEAD']));
	assert.deepEqual(parseArgs(['--', '--changed', '--base', 'HEAD', '--fix']), { mode: 'changed', base: 'HEAD', fix: true, report: undefined });
});

test('Git 增量包含提交/暂存/未暂存/新文件，处理中文空格与重命名', () => {
	const artifactRoot = resolve(webRoot, '../qa-artifacts/frontend-quality');
	mkdirSync(artifactRoot, { recursive: true });
	const repo = mkdtempSync(resolve(artifactRoot, 'git-fixture-'));
	const git = (...args) => execFileSync('git', args, { cwd: repo, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
	const put = (path, content = 'export const value = 1;') => {
		mkdirSync(resolve(repo, path, '..'), { recursive: true });
		writeFileSync(resolve(repo, path), content);
	};
	git('init');
	git('config', 'user.name', 'frontend-quality-test');
	git('config', 'user.email', 'test@example.invalid');
	git('config', 'core.autocrlf', 'false');
	for (const file of ['base.ts', 'rename.ts', 'remove.ts']) put(`web/src/${file}`);
	git('add', '.');
	git('commit', '-m', 'initial');
	const base = git('rev-parse', 'HEAD').trim();
	put('web/src/base.ts', 'export const value = 2;');
	renameSync(resolve(repo, 'web/src/rename.ts'), resolve(repo, 'web/src/改名 [区域].ts'));
	unlinkSync(resolve(repo, 'web/src/remove.ts'));
	git('add', '.');
	git('commit', '-m', 'rename and update');
	put('web/src/base.ts', 'export const value = 3;');
	put('web/src/staged.ts');
	git('add', 'web/src/staged.ts');
	put('web/src/new $(literal).ts');
	put('docs/note.md');
	const paths = changedTargets(repo, base);
	assert(paths.includes('web/src/base.ts'));
	assert(paths.includes('web/src/staged.ts'));
	assert(paths.includes('web/src/new $(literal).ts'));
	assert(paths.includes('web/src/改名 [区域].ts'));
	const selected = selectWebTargets(repo, paths);
	assert.equal(selected.length, 4);
	assert(!selected.some((path) => path.endsWith('remove.ts')));
	assert.throws(() => changedTargets(repo, 'invalid-base-ref'));
	assert(toolingChanged(['web/package.json']));
	assert(toolingChanged(['web/scripts/frontend-quality.mjs']));
	assert(!toolingChanged(['docs/note.md']));
	// 临时仓库保留在忽略目录作为测试证据，不修改工作仓库 Git 配置。
});
