type CacheEntry<T> = {
	expiresAt: number;
	value?: T;
	promise?: Promise<T>;
};

const cache = new Map<string, CacheEntry<unknown>>();

/** 短时共享首页请求，避免动态 Widget 重挂载时重复打接口。 */
export function loadHomeData<T>(
	key: string,
	factory: () => Promise<T>,
	options: { ttlMs?: number; force?: boolean } = {},
): Promise<T> {
	const current = cache.get(key) as CacheEntry<T> | undefined;
	if (current?.promise) return current.promise;
	if (!options.force && current && current.expiresAt > Date.now() && current.value !== undefined) {
		return Promise.resolve(current.value);
	}
	const promise = Promise.resolve()
		.then(factory)
		.then((value) => {
			cache.set(key, { value, expiresAt: Date.now() + Math.max(1000, options.ttlMs || 10000) });
			return value;
		})
		.catch((error) => {
			if (cache.get(key)?.promise === promise) cache.delete(key);
			throw error;
		});
	cache.set(key, { promise, expiresAt: 0 });
	return promise;
}
