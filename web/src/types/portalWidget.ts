/**
 * 门户 Widget 运行时契约。
 *
 * 后端 PortalWidgetInstance 的渲染字段统一映射到这里；组件只依赖这份
 * 契约，不直接依赖后端序列化器的字段命名或其它业务页面的状态。
 */
export type PortalWidgetId = string | number;

export type WidgetConfig = Record<string, unknown>;

export interface PortalWidgetRuntime {
	format: number;
	componentVersion: number;
	typeCode: string;
	state: 'bound' | 'legacy' | 'preview' | 'invalid';
	revision?: string;
	diagnostic?: string;
}

export interface PortalWidgetChrome {
	showHeader?: boolean;
	toolbar?: Partial<Record<'more' | 'refresh' | 'close' | 'setting' | 'lock', boolean>>;
	cornerTopRadian?: 'sm' | 'md' | 'lg' | string;
	placeholderText?: string;
	[key: string]: unknown;
}

export interface PortalWidgetProps {
	type?: string;
	widgetId?: PortalWidgetId;
	config?: WidgetConfig;
	chrome?: PortalWidgetChrome;
	dataAdapter?: string;
	runtime?: PortalWidgetRuntime;
}

export interface PortalCardProps {
	title?: string;
	chrome?: PortalWidgetChrome;
	placeholder?: boolean;
	refreshing?: boolean;
}

/** 应用目录在门户端的最小启动契约。 */
export interface PortalAppLink {
	id?: number | string;
	name?: string;
	system_code?: string;
	url?: string;
	access_mode?: 'iam' | 'oa' | 'internal' | 'link' | string;
	release_state?: 'building' | 'link' | 'sso' | string;
	verification_status?: string;
	iam_target_system_id?: string;
	[key: string]: unknown;
}
