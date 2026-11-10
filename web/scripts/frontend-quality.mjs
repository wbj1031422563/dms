import { execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { dirname, isAbsolute, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { ESLint } from 'eslint';

export const webRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const scope = JSON.parse(readFileSync(resolve(webRoot, 'quality-scope.json'), 'utf8'));
const extensions = /\.(?:js|jsx|mjs|cjs|ts|tsx|vue)$/i;

function git(cwd, args) {
	return execFileSync('git', args, { cwd, encoding: 'utf8', maxBuffer: 32 * 1024 * 1024, stdio: ['ignore', 'pipe', 'pipe'] });
}

/** NUL 分隔保留中文/空格；直接传参数数组，路径不会被 shell 执行。 */
export function changedTargets(repoRoot, base) {
	let revision = 'HEAD';
	if (base) revision = git(repoRoot, ['rev-parse', '--verify', '--end-of-options', `${base}^{commit}`]).trim();
	const tracked = git(repoRoot, ['diff', '--name-only', '--diff-filter=ACMR', '-z', revision, '--']);
	const untracked = git(repoRoot, ['ls-files', '--others', '--exclude-standard', '-z']);
	return [...new Set((tracked + untracked).split('\0').filter(Boolean))].sort();
}

export function selectWebTargets(repoRoot, paths) {
	return paths
		.filter((path) => {
			const normalized = path.replaceAll('\\', '/');
			const absolute = resolve(repoRoot, path),
				withinWeb = relative(resolve(repoRoot, 'web'), absolute);
			return (
				normalized.startsWith('web/') &&
				!withinWeb.startsWith('..') &&
				!isAbsolute(withinWeb) &&
				extensions.test(normalized) &&
				existsSync(absolute) &&
				statSync(absolute).isFile()
			);
		})
		.map((path) => resolve(repoRoot, path));
}

export function toolingChanged(paths) {
	return paths.some((path) =>
		/^web\/(?:(?:eslint\.config\.mjs|package\.json|pnpm-lock\.yaml|quality-scope\.json)$|scripts\/)/.test(path.replaceAll('\\', '/'))
	);
}

export function summarize(results) {
	return results.reduce((sum, item) => ({ files: sum.files + 1, errors: sum.errors + item.errorCount, warnings: sum.warnings + item.warningCount }), {
		files: 0,
		errors: 0,
		warnings: 0,
	});
}

export function parseArgs(args) {
	const options = { mode: 'changed', fix: false, base: undefined, report: undefined };
	for (let i = 0; i < args.length; i++) {
		const arg = args[i];
		if (['--platform', '--changed', '--all'].includes(arg)) options.mode = arg.slice(2);
		else if (arg === '--fix') options.fix = true;
		else if (arg === '--base' || arg === '--report') {
			if (!args[i + 1] || args[i + 1].startsWith('--')) throw new Error(`${arg} 需要参数`);
			options[arg.slice(2)] = args[++i];
		} else if (arg !== '--') throw new Error(`未知参数：${arg}`);
	}
	if (options.base && options.mode !== 'changed') throw new Error('--base 仅用于增量检查');
	return options;
}

export async function main(args) {
	const options = parseArgs(args);
	const eslint = new ESLint({ cwd: webRoot, fix: options.fix, errorOnUnmatchedPattern: true });
	let targets = options.mode === 'all' ? ['src/**/*.{js,jsx,ts,tsx,vue}', 'eslint.config.mjs', 'scripts/**/*.mjs'] : [...scope];
	if (options.mode === 'changed') {
		const repoRoot = git(webRoot, ['rev-parse', '--show-toplevel']).trim();
		const paths = changedTargets(repoRoot, options.base);
		targets = selectWebTargets(repoRoot, paths);
		if (toolingChanged(paths)) targets.push(...scope);
		targets = await Promise.all(targets.map(async (target) => (isAbsolute(target) && (await eslint.isPathIgnored(target)) ? null : target)));
		targets = [...new Set(targets.filter(Boolean))];
	}
	const results = targets.length ? await eslint.lintFiles(targets) : [];
	if (options.fix) await ESLint.outputFixes(results);
	const summary = summarize(results);
	if (options.report) {
		const reportPath = resolve(webRoot, options.report);
		mkdirSync(dirname(reportPath), { recursive: true });
		writeFileSync(
			reportPath,
			JSON.stringify(
				{
					mode: options.mode,
					...summary,
					results: results.map((item) => ({ file: relative(webRoot, item.filePath).split(sep).join('/'), messages: item.messages })),
				},
				null,
				2
			)
		);
	}
	if (summary.errors || summary.warnings) process.stdout.write((await eslint.loadFormatter('stylish')).format(results));
	process.stdout.write(`frontend quality (${options.mode}): ${summary.files} files, ${summary.errors} errors, ${summary.warnings} warnings\n`);
	return summary.errors || summary.warnings ? 1 : 0;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
	try {
		process.exitCode = await main(process.argv.slice(2));
	} catch (error) {
		process.stderr.write(`frontend quality failed: ${error.message}\n`);
		process.exitCode = 1;
	}
}
