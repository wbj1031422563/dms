import { defineAsyncComponent, AsyncComponentLoader } from 'vue';
export let pluginsAll: any = [];

export const scanAndInstallPlugins = (app: any) => {
	try {
		const components = import.meta.glob('./**/*.ts', { eager: false });
		const pluginNames = new Set<string>();
		for (const [key, value] of Object.entries(components)) {
			try {
				const name = key.slice(key.lastIndexOf('/') + 1, key.lastIndexOf('.'));
				app.component(name, defineAsyncComponent(value as AsyncComponentLoader));
				const pluginsName = key.match(/\/([^/]*)\//)?.[1];
				if (pluginsName) pluginNames.add(pluginsName);
			} catch (e) {
				console.warn('Plugin component scan skip:', key, e);
			}
		}

		try {
			const dreamComponents = import.meta.glob('/node_modules/@great-dream/**/*.ts', { eager: false });
			for (let [key, value] of Object.entries(dreamComponents)) {
				try {
					key = key.replace('node_modules/@great-dream/', '');
					const name = key.slice(key.lastIndexOf('/') + 1, key.lastIndexOf('.'));
					app.component(name, defineAsyncComponent(value as AsyncComponentLoader));
					const pluginsName = key.match(/\/([^/]*)\//)?.[1];
					if (pluginsName) pluginNames.add(pluginsName);
				} catch (e) {
					console.warn('Dream plugin scan skip:', key, e);
				}
			}
		} catch (e) {
			console.warn('Dream plugin scan failed:', e);
		}

		pluginsAll = Array.from(pluginNames);
		console.log('discoverPlugins:', pluginsAll.join(' '));

		for (const pluginName of pluginsAll) {
			try {
				const plugin = import(`./${pluginName}/index.ts`);
				plugin.then((module: any) => {
					try {
						if (module && module.default) {
							app.use(module.default);
						}
						console.log(`${pluginName} loaded`);
					} catch (e) {
						console.warn(`${pluginName} install failed:`, e);
					}
				}).catch((_error: any) => {
					console.log(`${pluginName}: no index.ts (optional)`);
				});
			} catch (e) {
				console.warn(`${pluginName} import skipped:`, e);
			}
		}
	} catch (e) {
		console.warn('Plugin scanner failed, app continues:', e);
	}
};
