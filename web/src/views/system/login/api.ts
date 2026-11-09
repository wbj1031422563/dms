import { request } from "/@/utils/service";

export interface AuthProviderConfig {
	name: string;
	label: string;
	enabled: boolean;
	configured: boolean;
	state: string;
	directions: string[];
	capabilities: string[];
}

export interface AuthConfigResponse {
	contract_version: string;
	default_provider: string;
	session?: {
		enabled: boolean;
		type: string;
		endpoint: string;
		providers: string[];
	};
	providers: AuthProviderConfig[];
	security: {
		network_probe_performed: boolean;
		sensitive_values_included: boolean;
		browser_receives_credentials: boolean;
	};
}

export interface UnifiedAuthResult {
	ok: boolean;
	provider: string;
	correlation_id: string;
	identity?: {
		source: string;
		subject: string;
		username: string;
		display_name: string;
		email: string;
		mobile: string;
		org_code: string;
		roles: string[];
	};
	error_code?: string;
	message?: string;
}

// 读取统一认证能力清单；只返回低敏元数据，不触发 IAM/OA 请求
export function getAuthConfig() {
	return request({
		url: '/api/auth/config/',
		method: 'get',
	});
}

// 统一认证编排入口；首版只返回身份结果，不签发 JWT，不替换旧登录接口
export function authenticateProvider(data: { provider: string; credentials: Record<string, unknown> }) {
	return request({
		url: '/api/auth/authenticate/',
		method: 'post',
		data,
	});
}

// 统一注销编排入口；IAM 可能返回全局注销 URL，OA/本地只声明本地注销边界
export function logoutProvider(provider: string) {
	return request({
		url: '/api/auth/logout/',
		method: 'post',
		data: { provider },
	});
}

// 统一会话门面；默认关闭，启用后返回现有 DMS SimpleJWT 格式的会话
export function createUnifiedSession(data: { provider: string; credentials: Record<string, unknown> }) {
	return request({
		url: '/api/auth/session/',
		method: 'post',
		data,
	});
}




/**
 * IAM 统一身份认证 API
 */

// 获取IAM配置
export function getIAMConfig() {
	return request({
		url: '/api/iam/auth/config/',
		method: 'get',
	});
}

// IAM登录
export function iamLogin(data: { username: string; password: string }) {
	return request({
		url: '/api/iam/auth/login/',
		method: 'post',
		data,
	});
}

// IAM登出
export function iamLogout() {
	return request({
		url: '/api/iam/auth/logout/',
		method: 'post',
	});
}

// 检查SSO状态
export function checkSSOStatus() {
	return request({
		url: '/api/iam/auth/sso/',
		method: 'get',
	});
}

// 通过Token登录（SSO场景）
export function iamTokenLogin(data: { tokenId: string }) {
	return request({
		url: '/api/iam/auth/token-login/',
		method: 'post',
		data,
	});
}

// OA 免密入站：用一次性 code 换 DMS 会话（120 秒内、仅一次）
export function oaSsoExchange(data: { code: string }) {
	return request({
		url: '/api/oa/sso-exchange/',
		method: 'post',
		data,
	});
}

export function getCaptcha() {
    return request({
        url: '/api/captcha/',
        method: 'get',
    });
}
export function login(params: object) {
    return request({
        url: '/api/login/',
        method: 'post',
        data: params
    });
}

export function loginChangePwd(data: object) {
    return request({
        url: '/api/system/user/login_change_password/',
        method: 'post',
        data: data
    });
}

export function getUserInfo() {
    return request({
        url: '/api/system/user/user_info/',
        method: 'get',
    });
}

export function getBackends() {
    return request({
        url: '/api/dvadmin3_social_oauth2/backend/get_login_backend/',
        method: 'get',
    });
}
