import type { GuideStep } from '/@/api/pageGuides';
import { anchorSrcOf, buildSelector } from './guideSelector';

export const MAX_GUIDE_STEPS = 40;
/** getRandomValues 兼容内网 HTTP；会话标识仅用于关联点选/预览消息。 */
export function guideSessionId() {
	const bytes = crypto.getRandomValues(new Uint8Array(16));
	return Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('');
}
export function guideRouteError(value: string, inherit = false, wildcard = false) {
	if ((inherit && !value) || (wildcard && value === '*')) return '';
	const hasControlCharacter = Array.from(value).some((char) => char.charCodeAt(0) < 32);
	return !value.startsWith('/') ||
		value.startsWith('//') ||
		/[?#\\\s%]/.test(value) ||
		hasControlCharacter ||
		value.split('/').some((s) => s === '.' || s === '..')
		? '请填写站内路由 path，不含参数或锚点'
		: '';
}
export function selectorError(value: string) {
	if (!value.trim() || value.length > 256 || ['body', 'html', '*'].includes(value.trim().toLowerCase())) return '请选择具体页面区域';
	try {
		document.querySelector(value);
		return '';
	} catch {
		return 'CSS 选择器语法不正确';
	}
}
export function guideStepErrors(steps: GuideStep[]) {
	if (steps.length > MAX_GUIDE_STEPS) return ['每条引导最多 40 个步骤'];
	let currentRoute = '';
	return steps.flatMap((step, i) => {
		currentRoute = step.route.replace(/\/+$/, '') || (step.route ? '/' : currentRoute);
		const nextPath = steps[i + 1]?.route;
		const nextRoute = nextPath ? nextPath.replace(/\/+$/, '') || '/' : '';
		const message =
			selectorError(step.target) ||
			guideRouteError(step.route, true) ||
			(step.follow_target && (!currentRoute || !nextRoute || currentRoute === nextRoute)
				? '跟随目标跳转需要明确当前页面，且紧接的下一步须填写不同的站内路由'
				: '') ||
			(step.title.length > 64 ? '标题最多 64 字' : '') ||
			(step.description.length > 2000 ? '说明最多 2000 字' : '');
		return message ? [`第 ${i + 1} 步：${message}`] : [];
	});
}
export function resolveGuideTarget(step: GuideStep, allowFallback = true) {
	const visible = (el: Element) =>
		!el.closest('.el-tour,.guide-runtime-panel,.guide-pick-bar') &&
		el.getBoundingClientRect().width > 0 &&
		el.getBoundingClientRect().height > 0 &&
		getComputedStyle(el).visibility !== 'hidden';
	const invalid = selectorError(step.target);
	if (invalid) return { status: '选择器无效', target: '', element: null };
	const matches = Array.from(document.querySelectorAll(step.target)).filter(visible);
	if (matches.length === 1) return { status: '选择器命中', target: buildSelector(matches[0]), element: matches[0] };
	if (allowFallback && step.anchor_text) {
		const candidates = Array.from(document.querySelectorAll('body *'))
			.slice(0, 5000)
			.filter((el) => visible(el) && el.children.length <= 3 && (el.textContent || '').trim() === step.anchor_text.trim());
		if (candidates.length === 1) return { status: '文本锚点恢复', target: buildSelector(candidates[0]), element: candidates[0] };
	}
	if (allowFallback && step.anchor_src) {
		const candidates = Array.from(document.querySelectorAll('img')).filter((el) => visible(el) && anchorSrcOf(el) === step.anchor_src);
		if (candidates.length === 1) return { status: '图片锚点恢复', target: buildSelector(candidates[0]), element: candidates[0] };
	}
	return { status: matches.length > 1 ? '目标不唯一' : '目标未找到或不可见', target: '', element: null };
}
export function newGuideStep(route = ''): GuideStep {
	return { target: '', route, title: '', description: '', anchor_text: '', anchor_src: '', follow_target: false };
}
