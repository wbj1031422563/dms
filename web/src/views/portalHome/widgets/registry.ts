/**
 * WidgetRegistry：门户组件注册表（type code → 异步组件）。
 *
 * 与后端 PortalWidgetType 表的 code 一一对应；按需加载（defineAsyncComponent）。
 * 新增 Widget 的规矩（04 评审"规范带抓手"）：
 *   1. 后端 portal_widget_types 登记类型（含 config_schema）；
 *   2. 本目录新建组件（props 契约：config/chrome/dataAdapter）；
 *   3. 本表登记 code → 组件；
 *   4. 未登记的 type 引擎自动回退 WidgetUnknown，页面不崩。
 */
import { defineAsyncComponent, type Component } from 'vue';
import type { PortalWidgetRuntime } from '/@/types/portalWidget';
import WidgetUnknown from './WidgetUnknown.vue';
import WidgetContractUnavailable from './WidgetContractUnavailable.vue';

export const widgetRegistry: Record<string, Component> = {
	'profile-card': defineAsyncComponent(() => import('./ProfileCard.vue')),
	'article-list': defineAsyncComponent(() => import('./ArticleList.vue')),
	'sso-app-grid': defineAsyncComponent(() => import('./SsoAppGrid.vue')),
	'app-shortcuts': defineAsyncComponent(() => import('./AppShortcuts.vue')),
	// 2026-11-05 原样剥离（旧首页板块模样保持现状，只整卡可拖，勿重画内部）
	'party-carousel': defineAsyncComponent(() => import('./PartyCarousel.vue')),
	'bi-report-list': defineAsyncComponent(() => import('./BiReportList.vue')),
	'tool-download-list': defineAsyncComponent(() => import('./ToolDownloadList.vue')),
};

/** 每个已声明的运行版本都必须指向明确实现，禁止不匹配时自动选最新版本。 */
export const widgetRuntimeRegistry: Record<number, Record<string, Component>> = { 1: widgetRegistry };

export function supportsWidgetRuntime(type: string, version = 1) {
	if (!Number.isSafeInteger(version) || version < 1) return false;
	const catalog = widgetRuntimeRegistry[version];
	return Boolean(catalog && Object.prototype.hasOwnProperty.call(catalog, type));
}

export function resolveWidgetRuntime(type: string, runtime?: PortalWidgetRuntime): Component {
	if (runtime === undefined) return supportsWidgetRuntime(type) ? widgetRegistry[type] : WidgetUnknown; // 兼容旧接口。
	if (
		!runtime ||
		runtime.format !== 1 ||
		!['bound', 'legacy', 'preview'].includes(runtime.state) ||
		!Number.isSafeInteger(runtime.componentVersion) ||
		runtime.typeCode !== type ||
		!supportsWidgetRuntime(type, runtime.componentVersion)
	)
		return WidgetContractUnavailable;
	return widgetRuntimeRegistry[runtime.componentVersion][type];
}
