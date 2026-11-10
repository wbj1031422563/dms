/**
 * 页面引导点选模式：点击元素 → 自动生成唯一 CSS 选择器。
 * 优先级：data-guide > 稳定 id > 唯一 class 链 > 结构路径（nth-of-type 兜底）。
 */

const isUnique = (sel: string): boolean => {
	try {
		return document.querySelectorAll(sel).length === 1;
	} catch {
		return false;
	}
};

export function buildSelector(el: Element): string {
	const hook = el.getAttribute('data-guide');
	if (hook) {
		const sel = `[data-guide="${CSS.escape(hook)}"]`;
		if (isUnique(sel)) return sel;
	}
	// ① id 最稳
	if (el.id && !el.id.startsWith('el-id-')) {
		const sel = `#${CSS.escape(el.id)}`;
		if (isUnique(sel)) return sel;
	}
	// ② 类名组合到唯一
	const classes = Array.from(el.classList).filter((c) => c && !/^(is-|has-|el-)/.test(c));
	if (classes.length) {
		for (let n = classes.length; n >= 1; n--) {
			const sel = classes.slice(0, n).map((c) => `.${CSS.escape(c)}`).join('');
			if (isUnique(sel)) return sel;
		}
	}
	// ③ 结构路径兜底：自元素向 body 逐级 nth-of-type，直到唯一
	let node: Element | null = el;
	const parts: string[] = [];
	while (node && node !== document.body) {
		const parent = node.parentElement;
		if (!parent) break;
		const tag = node.tagName.toLowerCase();
		const sameTags = Array.from(parent.children).filter((c) => c.tagName === node!.tagName);
		parts.unshift(`${tag}:nth-of-type(${sameTags.indexOf(node) + 1})`);
		const sel = parts.join(' > ');
		if (isUnique(sel)) return sel;
		node = parent;
	}
	return 'body';
}

/** 图片锚点归一化：只比较文件名（去扩展名/域名/查询串），兼容 dev/prod 域名差异。 */
export function normalizeSrcBase(src: string): string {
	try {
		const u = new URL(src, location.origin);
		return (u.pathname.split('/').pop() || '').split('.')[0];
	} catch {
		const p = src.split(/[?#]/)[0];
		return (p.split('/').pop() || '').split('.')[0];
	}
}

/** 文本锚点：元素自身的简短文字（子元素 ≤3 才记录，避免把整块内容当锚点）。 */
export const anchorTextOf = (el: Element): string => {
	const t = (el.textContent || '').trim();
	return t && t.length <= 50 && el.children.length <= 3 ? t : '';
};

/** 图片锚点：元素是 img 或含 img 子元素时记录其文件名。 */
export const anchorSrcOf = (el: Element): string => {
	if (el.tagName === 'IMG') return normalizeSrcBase(el.getAttribute('src') || '');
	const img = el.querySelector('img');
	return img ? normalizeSrcBase(img.getAttribute('src') || '') : '';
};
