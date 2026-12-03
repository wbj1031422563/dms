const VIDEO_SUFFIXES = ['.mp4', '.webm', '.mov', '.avi', '.mkv', '.m4v', '.flv', '.wmv'];
const IMAGE_SUFFIXES = ['.jpg', '.jpeg', '.png', '.webp', '.gif', '.tif', '.tiff'];

export function sanitizeGalleryFileName(name: unknown, fallback = 'file') {
	const value = [...String(name || '')]
		.map((character) => (character.charCodeAt(0) < 32 ? '_' : character))
		.join('')
		.replace(/[\\/:*?"<>|]/g, '_')
		.trim()
		.replace(/[. ]+$/g, '');
	return value || fallback;
}

function stripKnownSuffixes(name: unknown, suffixes: string[], fallback: string) {
	let value = sanitizeGalleryFileName(name, fallback);
	let lower = value.toLowerCase();
	while (suffixes.some((suffix) => lower.endsWith(suffix))) {
		const suffix = suffixes.find((item) => lower.endsWith(item))!;
		value = value.slice(0, -suffix.length).replace(/[. ]+$/g, '');
		lower = value.toLowerCase();
	}
	return value || fallback;
}

function extensionFromUrl(url: string, isVideo: boolean) {
	try {
		const pathname = new URL(url, window.location.origin).pathname;
		const match = pathname.match(/\.([a-zA-Z0-9]+)$/);
		const extension = match ? `.${match[1].toLowerCase()}` : '';
		const allowed = isVideo ? VIDEO_SUFFIXES : IMAGE_SUFFIXES;
		return allowed.includes(extension) ? extension.slice(1) : isVideo ? 'mp4' : 'jpg';
	} catch {
		return isVideo ? 'mp4' : 'jpg';
	}
}

export function buildGalleryDownloadName(title: unknown, url: string, isVideo: boolean, fallback: string) {
	const suffixes = isVideo ? VIDEO_SUFFIXES : IMAGE_SUFFIXES;
	const base = stripKnownSuffixes(title, suffixes, fallback);
	return `${base}.${extensionFromUrl(url, isVideo)}`;
}
