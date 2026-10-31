import { request } from "/@/utils/service";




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