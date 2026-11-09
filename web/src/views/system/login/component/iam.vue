<template>
	<el-form ref="formRef" size="large" class="login-content-form" :model="state.ruleForm" :rules="rules" @keyup.enter="loginClick">
		<el-form-item class="login-animation1" prop="username">
			<el-input type="text" placeholder="请输入IAM账号" v-model="ruleForm.username"
				clearable autocomplete="off">
				<template #prefix>
					<el-icon class="el-input__icon"><ele-User /></el-icon>
				</template>
			</el-input>
		</el-form-item>
		<el-form-item class="login-animation2" prop="password">
			<el-input :type="isShowPassword ? 'text' : 'password'" placeholder="请输入密码"
				v-model="ruleForm.password">
				<template #prefix>
					<el-icon class="el-input__icon"><ele-Unlock /></el-icon>
				</template>
				<template #suffix>
					<i class="iconfont el-input__icon login-content-password"
						:class="isShowPassword ? 'icon-yincangmima' : 'icon-xianshimima'"
						@click="isShowPassword = !isShowPassword">
					</i>
				</template>
			</el-input>
		</el-form-item>
		<el-form-item class="login-animation3 login-remember">
			<el-checkbox v-model="rememberPassword">记住账号密码</el-checkbox>
		</el-form-item>
		<el-form-item class="login-animation4">
			<el-button type="primary" class="login-content-submit" round @click="loginClick"
				:loading="loading.signIn">
				<span>统一认证登录</span>
			</el-button>
		</el-form-item>
		<div class="iam-tips login-animation5">
			<el-text type="info" size="small">
				<el-icon><ele-InfoFilled /></el-icon>
				使用统一身份管理系统(iam)账号登录
			</el-text>
		</div>
	</el-form>
</template>

<script lang="ts">
import { toRefs, reactive, defineComponent, computed, onMounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage, ElMessageBox, FormInstance, FormRules } from 'element-plus';
import Cookies from 'js-cookie';
import { storeToRefs } from 'pinia';
import { useThemeConfig } from '/@/stores/themeConfig';
import { initFrontEndControlRoutes } from '/@/router/frontEnd';
import { initBackEndControlRoutes } from '/@/router/backEnd';
import { Local, Session } from '/@/utils/storage';
import { formatAxis } from '/@/utils/formatTime';
import { NextLoading } from '/@/utils/loading';
import * as loginApi from '/@/views/system/login/api';
import { useUserInfo } from '/@/stores/userInfo';
import { DictionaryStore } from '/@/stores/dictionary';
import { SystemConfigStore } from '/@/stores/systemConfig';

const IAM_REMEMBER_KEY = 'login_iam_remember';

// IAM 认证接口对特殊字符解码有缺陷（<> 直接拒绝；+/&= 空格等易致密码被改），
// 登录前预检提示用户（不拦截，用户确认后照常尝试）
const IAM_RISKY_PASSWORD_PATTERN = /[<>+/&= #%?]/;

const encodePwd = (pwd: string) => {
	try {
		return btoa(unescape(encodeURIComponent(pwd)));
	} catch {
		return '';
	}
};

const decodePwd = (pwd: string) => {
	try {
		return decodeURIComponent(escape(atob(pwd)));
	} catch {
		return '';
	}
};

export default defineComponent({
	name: 'loginIAM',
	setup() {
		const storesThemeConfig = useThemeConfig();
		const { themeConfig } = storeToRefs(storesThemeConfig);
		const { userInfos } = storeToRefs(useUserInfo());
		const route = useRoute();
		const router = useRouter();
		const state = reactive({
			isShowPassword: false,
			rememberPassword: true,
			ruleForm: {
				username: '',
				password: '',
			},
			loading: {
				signIn: false,
			},
			iamConfig: {
				enableIAM: false,
				iamHost: '',
				appId: '',
			},
		});
		const rules = reactive<FormRules>({
			username: [
				{ required: true, message: '请填写IAM账号', trigger: 'blur' },
			],
			password: [
				{
					required: true,
					message: '请填写密码',
					trigger: 'blur',
				},
			],
		});
		const formRef = ref();
		
		// 时间获取
		const currentTime = computed(() => {
			return formatAxis(new Date());
		});

		/**
		 * 通过 JSONP 调用 IAM 的 setIDPCookie 接口，
		 * 让浏览器在 IAM 域名下写入 session cookie，实现出站 SSO。
		 */
		const setIAMCookie = (setCookieUrl: string): Promise<void> => {
			return new Promise((resolve) => {
				const callbackName = 'Token';
				(window as any)[callbackName] = () => {
					delete (window as any)[callbackName];
					resolve();
				};
				const script = document.createElement('script');
				script.src = setCookieUrl;
				script.onerror = () => {
					delete (window as any)[callbackName];
					console.warn('setIDPCookie JSONP 调用失败，SSO cookie 未写入');
					resolve();
				};
				document.head.appendChild(script);
				script.onload = () => {
					document.head.removeChild(script);
				};
				// 超时兜底，避免无限等待
				setTimeout(() => {
					delete (window as any)[callbackName];
					resolve();
				}, 5000);
			});
		};

		// 获取IAM配置
		const loadIAMConfig = async () => {
			try {
				const res: any = await loginApi.getIAMConfig();
				if (res.code === 2000) {
					state.iamConfig = res.data;
				}
			} catch (error) {
				console.error('获取IAM配置失败', error);
			}
		};

		// IAM登录
		const saveRememberedAccount = () => {
			if (state.rememberPassword) {
				Local.set(IAM_REMEMBER_KEY, {
					username: state.ruleForm.username,
					password: encodePwd(state.ruleForm.password),
				});
			} else {
				Local.remove(IAM_REMEMBER_KEY);
			}
		};

		const loadRememberedAccount = () => {
			try {
				const saved = Local.get(IAM_REMEMBER_KEY);
				if (saved?.username) {
					state.ruleForm.username = saved.username;
					state.ruleForm.password = decodePwd(saved.password || '');
					state.rememberPassword = true;
				}
			} catch {
				Local.remove(IAM_REMEMBER_KEY);
			}
		};

		const loginClick = async () => {
			if (!formRef.value) return;
			await formRef.value.validate(async (valid: any) => {
				if (valid) {
					// 特殊字符密码预检：IAM 认证接口对 <> 等解码有缺陷（不拦截，仅提示）
					if (IAM_RISKY_PASSWORD_PATTERN.test(state.ruleForm.password)) {
						try {
							await ElMessageBox.confirm(
								'您的密码含特殊字符（<>+/&= #%?），统一身份认证接口可能不支持（官网可正常登录）。建议到统一身份认证官网修改密码后重试。是否仍要尝试登录？',
								'特殊字符密码提醒',
								{ type: 'warning', confirmButtonText: '仍要登录', cancelButtonText: '取消' }
							);
						} catch {
							return;
						}
					}
					state.loading.signIn = true;
					try {
						const res: any = await loginApi.iamLogin({
							username: state.ruleForm.username,
							password: state.ruleForm.password,
						});
						
					if (res.code === 2000) {
						const { data } = res;
						saveRememberedAccount();
						Cookies.set('username', data.user.username);
						Session.set('token', data.access);
						Session.set('authProvider', 'iam');
						Session.set('iamTokenId', data.tokenId);
							Session.set('iamSetCookieUrl', data.setCookieUrl || '');
						
						// 写入 IAM SSO Cookie，使跳转其他系统时免登
						if (data.setCookieUrl) {
							await setIAMCookie(data.setCookieUrl);
						}
						
						if (!themeConfig.value.isRequestRoutes) {
							await initFrontEndControlRoutes();
							loginSuccess();
						} else {
							await initBackEndControlRoutes();
							loginSuccess();
						}
					}
					} catch (err: any) {
						ElMessage.error(err.msg || 'IAM认证失败');
					} finally {
						state.loading.signIn = false;
					}
				} else {
					ElMessage.error('请填写登录信息');
				}
			});
		};

		// 登录成功后的跳转
		const loginSuccess = () => {
			DictionaryStore().getSystemDictionarys();
			let currentTimeInfo = currentTime.value;
			
			if (route.query?.redirect) {
				router.push({
					path: <string>route.query?.redirect,
					query: Object.keys(<string>route.query?.params).length > 0 ? JSON.parse(<string>route.query?.params) : '',
				});
			} else {
				router.push('/');
			}
			
			ElMessage.success(`${currentTimeInfo}，IAM统一认证登录成功`);
			// 如果 initBackEndControlRoutes / initFrontEndControlRoutes 已经启动了 loading 则跳过
			if (!window.nextLoading) NextLoading.start();
		};

		// OA 免密入站：OA 门户点链接 → /getticket 验证后带 oaCode 回登录页
		const handleOaSso = async () => {
			const oaError = route.query?.oaError;
			if (oaError) {
				ElMessage.error(String(oaError));
				return;
			}
			const oaCode = route.query?.oaCode;
			if (!oaCode) return;
			try {
				const res: any = await loginApi.oaSsoExchange({ code: String(oaCode) });
				if (res.code === 2000 && res.data?.access) {
					Cookies.set('username', res.data.user.username);
					Session.set('token', res.data.access);
					Session.set('authProvider', 'oa');
					if (!themeConfig.value.isRequestRoutes) {
						await initFrontEndControlRoutes();
					} else {
						await initBackEndControlRoutes();
					}
					loginSuccess();
				} else {
					ElMessage.error(res.msg || 'OA 单点登录失败');
				}
			} catch (err: any) {
				ElMessage.error(err.msg || 'OA 单点登录失败');
			}
		};

		// 检查SSO状态
		const checkSSO = async () => {
			try {
				const res: any = await loginApi.checkSSOStatus();
				if (res.code === 2000 && res.data.hasSSO) {
					// 如果有SSO会话，自动登录
					const tokenRes: any = await loginApi.iamTokenLogin({
						tokenId: res.data.tokenId,
					});
					
				if (tokenRes.code === 2000) {
					const { data } = tokenRes;
					Cookies.set('username', data.user.username);
					Session.set('token', data.access);
					Session.set('authProvider', 'iam');
					
					if (data.setCookieUrl) {
						Session.set('iamSetCookieUrl', data.setCookieUrl);
						await setIAMCookie(data.setCookieUrl);
					}
					
					if (!themeConfig.value.isRequestRoutes) {
						await initFrontEndControlRoutes();
					} else {
						await initBackEndControlRoutes();
					}
					loginSuccess();
				}
				}
			} catch (error) {
				console.log('SSO检查完成，无有效会话');
			}
		};

		onMounted(() => {
			loadRememberedAccount();
			loadIAMConfig();
			SystemConfigStore().getSystemConfigs();
			// 尝试SSO自动登录
			checkSSO();
			// OA 免密入站（OA 门户点链接 302 回来后带 oaCode）
			handleOaSso();
		});

		return {
			loginClick,
			loginSuccess,
			state,
			formRef,
			rules,
			...toRefs(state),
		};
	},
});
</script>

<style scoped lang="scss">
.login-content-form {
	margin-top: 20px;

	.login-remember {
		margin-bottom: 0;

		:deep(.el-form-item__content) {
			justify-content: flex-start;
		}
	}

	@for $i from 1 through 5 {
		.login-animation#{$i} {
			opacity: 0;
			animation-name: error-num;
			animation-duration: 0.5s;
			animation-fill-mode: forwards;
			animation-delay: calc($i/10) + s;
		}
	}

	.login-content-password {
		display: inline-block;
		width: 20px;
		cursor: pointer;

		&:hover {
			color: #909399;
		}
	}

	.login-content-submit {
		width: 100%;
		letter-spacing: 2px;
		font-weight: 800;
		margin-top: 15px;
	}

	.iam-tips {
		text-align: center;
		margin-top: 10px;
		
		.el-text {
			display: flex;
			align-items: center;
			justify-content: center;
			gap: 4px;
		}
	}
}
</style>
