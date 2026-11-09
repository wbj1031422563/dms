<template>
	<el-form ref="formRef" size="large" class="login-content-form" :model="state.ruleForm" :rules="rules" @keyup.enter="loginClick">
		<el-form-item class="login-animation1" prop="username">
			<el-input type="text" :placeholder="$t('message.account.accountPlaceholder1')" v-model="ruleForm.username"
				clearable autocomplete="off">
				<template #prefix>
					<el-icon class="el-input__icon"><ele-User /></el-icon>
				</template>
			</el-input>
		</el-form-item>
		<el-form-item class="login-animation2" prop="password">
			<el-input :type="isShowPassword ? 'text' : 'password'" :placeholder="$t('message.account.accountPlaceholder2')"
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
		<el-form-item class="login-animation3" v-if="isShowCaptcha" prop="captcha">
			<el-col :span="15">
				<el-input type="text" maxlength="4" :placeholder="$t('message.account.accountPlaceholder3')"
					v-model="ruleForm.captcha" clearable autocomplete="off">
					<template #prefix>
						<el-icon class="el-input__icon"><ele-Position /></el-icon>
					</template>
				</el-input>
			</el-col>
			<el-col :span="1"></el-col>
			<el-col :span="8">
				<el-button class="login-content-captcha">
					<el-image :src="ruleForm.captchaImgBase" @click="refreshCaptcha" />
				</el-button>
			</el-col>
		</el-form-item>
		<el-form-item class="login-animation4 login-remember">
			<el-checkbox v-model="rememberPassword">{{ $t('message.account.rememberPassword') }}</el-checkbox>
		</el-form-item>
		<el-form-item class="login-animation5">
			<el-button type="primary" class="login-content-submit" round @click="loginClick"
				:loading="loading.signIn">
				<span>{{ $t('message.account.accountBtnText') }}</span>
			</el-button>
		</el-form-item>
	</el-form>
  <!--      申请试用-->
  <div style="text-align: center" v-if="showApply()">
    <el-button class="login-content-apply" link type="primary" plain round @click="applyBtnClick">
      <span>申请试用</span>
    </el-button>
  </div>
</template>

<script lang="ts">
import { toRefs, reactive, defineComponent, computed, onMounted, onUnmounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage, FormInstance, FormRules } from 'element-plus';
import { useI18n } from 'vue-i18n';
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
import { BtnPermissionStore } from '/@/plugin/permission/store.permission';
import { Md5 } from 'ts-md5';
import { errorMessage } from '/@/utils/message';
import {getBaseURL} from "/@/utils/baseUrl";

const ACCOUNT_REMEMBER_KEY = 'login_account_remember';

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
	name: 'loginAccount',
		props: {
			useUnifiedSession: {
				type: Boolean,
				default: false,
			},
		},
		setup(props) {
		const { t } = useI18n();
		const storesThemeConfig = useThemeConfig();
		const { themeConfig } = storeToRefs(storesThemeConfig);
		const route = useRoute();
		const router = useRouter();
		const state = reactive({
			isShowPassword: false,
			rememberPassword: true,
			ruleForm: {
				username: '',
				password: '',
				captcha: '',
				captchaKey: '',
				captchaImgBase: '',
			},
			loading: {
				signIn: false,
			},
		});
		const rules = reactive<FormRules>({
			username: [
				{ required: true, message: '请填写账号', trigger: 'blur' },
			],
			password: [
				{
					required: true,
					message: '请填写密码',
					trigger: 'blur',
				},
			],
			captcha: [
				{
					required: true,
					message: '请填写验证码',
					trigger: 'blur',
				},
			],
		})
		const formRef = ref();
		// 时间获取
		const currentTime = computed(() => {
			return formatAxis(new Date());
		});
		// 是否关闭验证码
		const isShowCaptcha = computed(() => {
			return SystemConfigStore().systemConfig['base.captcha_state'];
		});

		const getCaptcha = async () => {
			loginApi.getCaptcha().then((ret: any) => {
				state.ruleForm.captchaImgBase = ret.data.image_base;
				state.ruleForm.captchaKey = ret.data.key;
			});
		};
		const applyBtnClick = async () => {
			window.open(getBaseURL('/api/system/apply_for_trial/'));
		};
    const refreshCaptcha = async () => {
			state.ruleForm.captcha=''
			loginApi.getCaptcha().then((ret: any) => {
				state.ruleForm.captchaImgBase = ret.data.image_base;
				state.ruleForm.captchaKey = ret.data.key;
			});
		};
		const saveRememberedAccount = () => {
			if (state.rememberPassword) {
				Local.set(ACCOUNT_REMEMBER_KEY, {
					username: state.ruleForm.username,
					password: encodePwd(state.ruleForm.password),
				});
			} else {
				Local.remove(ACCOUNT_REMEMBER_KEY);
			}
		};

		const loadRememberedAccount = () => {
			try {
				const saved = Local.get(ACCOUNT_REMEMBER_KEY);
				if (saved?.username) {
					state.ruleForm.username = saved.username;
					state.ruleForm.password = decodePwd(saved.password || '');
					state.rememberPassword = true;
				}
			} catch {
				Local.remove(ACCOUNT_REMEMBER_KEY);
			}
		};

		const canFallbackToLegacyLogin = (error: any) => {
			const businessCode = Number(error?.code);
			if (businessCode >= 4000) {
				return ['AUTH_FEATURE_DISABLED', 'AUTH_SESSION_LEGACY_REQUIRED'].includes(error?.data?.error_code);
			}
			const status = Number(error?.response?.status);
			return !error?.response || [404, 502, 503, 504].includes(status);
		};

		const loginWithSelectedSession = async () => {
			if (!props.useUnifiedSession) {
				return loginApi.login({ ...state.ruleForm, password: Md5.hashStr(state.ruleForm.password) });
			}
			try {
				const response: any = await loginApi.createUnifiedSession({
					provider: 'local',
					credentials: {
						username: state.ruleForm.username,
						password: state.ruleForm.password,
					},
				});
				return {
					...response,
					data: (() => {
						const session = response.data?.session || response.data;
						return {
							...session,
							username: session.user?.username || session.username,
						};
					})(),
				};
			} catch (error) {
				if (!canFallbackToLegacyLogin(error)) {
					throw error;
				}
				console.warn('统一会话入口不可用，回退旧本地登录接口');
				return loginApi.login({ ...state.ruleForm, password: Md5.hashStr(state.ruleForm.password) });
			}
		};

		const loginClick = async () => {
			if (!formRef.value) return
			await formRef.value.validate((valid: any) => {
				if (valid) {
					loginWithSelectedSession().then(async (res: any) => {
						if (res.code === 2000) {
              const {data} = res
							saveRememberedAccount();
              Cookies.set('username', res.data.username);
              Session.set('token', res.data.access);
							Session.set('authProvider', 'local');
              useUserInfo().setPwdChangeCount(data.pwd_change_count)
							if (!themeConfig.value.isRequestRoutes) {
								// 前端控制路由，2、请注意执行顺序
								await initFrontEndControlRoutes();
								loginSuccess();
							} else {
								// 模拟后端控制路由，isRequestRoutes 为 true，则开启后端控制路由
								// 添加完动态路由，再进行 router 跳转，否则可能报错 No match found for location with path "/"
								await initBackEndControlRoutes();
								// 执行完 initBackEndControlRoutes，再执行 signInSuccess
								loginSuccess();
							}
						}
					}).catch((err: any) => {
						// 登录错误之后，刷新验证码
						refreshCaptcha();
					});
				} else {
					errorMessage("请填写登录信息")
				}
			})

		};



		// 登录成功后的跳转
		const loginSuccess = () => {
			//获取所有字典
			DictionaryStore().getSystemDictionarys();
			// 初始化登录成功时间问候语
			let currentTimeInfo = currentTime.value;
			// 登录成功，跳到转首页
        if (route.query?.redirect) {
        	router.push({
        		path: <string>route.query?.redirect,
        		query: Object.keys(<string>route.query?.params).length > 0 ? JSON.parse(<string>route.query?.params) : '',
        	});
        } else {
        	router.push('/');
        }
        state.loading.signIn = true;
        const signInText = t('message.signInText');
        ElMessage.success(`${currentTimeInfo}，${signInText}`);
			// 添加 loading，防止第一次进入界面时出现短暂空白
			// 如果 initBackEndControlRoutes / initFrontEndControlRoutes 已经启动了 loading 则跳过
			if (!window.nextLoading) NextLoading.start();
		};
		onMounted(() => {
			loadRememberedAccount();
			getCaptcha();
			//获取系统配置
			SystemConfigStore().getSystemConfigs();
		});
    // 是否显示申请试用按钮
    const showApply = () => {
      return window.location.href.indexOf('public') != -1
    }

		return {
			refreshCaptcha,
			loginClick,
			loginSuccess,
			isShowCaptcha,
			state,
			formRef,
			rules,
      applyBtnClick,
      showApply,
			...toRefs(state),
		};
	},
});
</script>

<style scoped lang="scss">
// 定义error-num动画的关键帧
@keyframes error-num {
  from {
    opacity: 0;
    transform: translateY(20px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.login-content-form {
	margin-top: 20px;

	// 为输入框添加圆角和设置字体大小
	:deep(.el-input__wrapper) {
		border-radius: 8px !important;
	}
	// 设置输入框文字大小
	:deep(.el-input__inner) {
		font-size: 12px !important; // Element Plus large尺寸的默认字体大小
	}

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
			animation-delay: #{ $i/10 }s;
		}
	}

	.login-content-password {
		display: inline-block;
		width: 20px;
		cursor: pointer;

		&:hover {
			color: #909397;
		}
	}

	.login-content-captcha {
		width: 100%;
		padding: 0;
		font-weight: bold;
		letter-spacing: 5px;
    border-radius: 8px !important;
	}

	.login-content-submit {
		width: 100%;
		letter-spacing: 2px;
		font-weight: 800;
		margin-top: 15px;
    border-radius:8px;
	}
}
</style>
