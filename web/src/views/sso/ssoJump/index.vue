<template>
	<div class="sso-jump-wrap">
		<div class="sso-jump-card">
			<el-icon class="sso-jump-icon" :size="40">
				<component :is="'Promotion'" />
			</el-icon>
			<h3 class="sso-jump-title">正在跳转到「{{ targetName }}」</h3>
			<p class="sso-jump-status">{{ statusText }}</p>
			<ul class="sso-jump-steps">
				<li v-for="(s, i) in steps" :key="i">{{ s }}</li>
			</ul>
			<p class="sso-jump-fallback">
				<el-button v-if="hold" type="primary" @click="jumpNow">立即进入目标系统</el-button>
				<a v-else :href="safeTarget">浏览器长时间未跳转？点击此处直接进入</a>
			</p>
		</div>
	</div>
</template>

<script lang="ts">
import { computed, onMounted, ref } from 'vue';
import { useRoute } from 'vue-router';
import { Session } from '/@/utils/storage';

/**
 * 出站 SSO 中转页（v3：浏览器直连换票）。
 *
 * IAM 的 getIDPToken 读取「浏览器请求里的 IDP Cookie」——服务端代调必被拒
 * （实测 hasSSO=false），只有浏览器直连 IAM（JSONP，自动携带 Cookie）才能换到票。
 *
 * 流程：
 *   1) DMS sso-browser-context/ 取 appId / remoteIp / IAM 地址；
 *   2) 浏览器 JSONP 直连 IAM getIDPToken → isValid/tokenid；
 *   3) 有效 → 经 /api/iam/setIDPCookie 302 把新票种回 IAM Cookie（16 分钟窗口续期）；
 *   4) 无效/失败 → 重放登录时保存的旧票地址兜底；
 *   5) 都没有 → 直接跳转（不阻塞入口）。
 *
 * 调试模式：URL 加 `&hold=1` 驻留本页展示每一步结果，手动点击按钮再跳转。
 */
export default {
	name: 'ssoJump',
	setup() {
		const route = useRoute();
		const statusText = ref('正在准备单点登录凭证…');
		const steps = ref<string[]>([]);

		const target = String(route.query.target || '');
		const targetName = String(route.query.name || '目标系统');
		const hold = route.query.hold === '1';
		const safeTarget = computed(() => (/^https?:\/\//i.test(target) ? target : '#'));
		const jumpable = computed(() => /^https?:\/\//i.test(target));

		const pushStep = (s: string) => steps.value.push(s);
		const jumpNow = () => {
			if (jumpable.value) window.location.replace(target);
		};

		// JSONP 调用并捕获回调数据（IAM 回调名固定为 Token）
		const jsonp = (url: string, timeout = 8000): Promise<any> => {
			return new Promise((resolve) => {
				const callbackName = 'Token';
				let settled = false;
				const finish = (data: any) => {
					if (settled) return;
					settled = true;
					delete (window as any)[callbackName];
					resolve(data);
				};
				(window as any)[callbackName] = (data: any) => finish(data);
				const script = document.createElement('script');
				script.src = url;
				script.onerror = () => finish(null);
				document.head.appendChild(script);
				setTimeout(() => finish(null), timeout);
			});
		};

		onMounted(async () => {
			pushStep(`目标地址：${target}`);

			if (!jumpable.value) {
				statusText.value = '跳转地址无效，请返回门户重试';
				pushStep('跳转地址无效（非 http/https）');
				return;
			}

			let planted = false;

			// 1) 取浏览器直连 IAM 所需上下文
			let ctx: any = null;
			try {
				const res = await fetch('/api/iam/sso-browser-context/');
				const body = await res.json();
				if (body?.code === 2000 && body?.data?.iam_base_url) ctx = body.data;
				pushStep(`1. 上下文获取：${ctx ? `app=${ctx.app_id}，remoteIp=${ctx.remote_ip}` : '失败'}`);
			} catch (e) {
				pushStep('1. 上下文获取失败（sso-browser-context 不可达）');
			}

			// 2) 浏览器直连 IAM getIDPToken（自动携带 IDP Cookie）
			if (ctx) {
				try {
					const gurl = `${ctx.iam_base_url}/idp/restful/getIDPToken?appId=${encodeURIComponent(
						ctx.app_id
					)}&remoteIp=${encodeURIComponent(ctx.remote_ip)}&jsonpCallback=Token`;
					const rsp = await jsonp(gurl);
					const tokenid = rsp?.data?.tokenid || rsp?.data?.tokenId;
					pushStep(`2. IAM getIDPToken：isValid=${rsp?.data?.isValid}，tokenid=${tokenid ? '已获取' : '无'}`);
					if (rsp?.data?.isValid && tokenid) {
						const ok =
							(await jsonp(`/api/iam/setIDPCookie?tokenId=${encodeURIComponent(tokenid)}&jsonpCallback=Token`)) !==
							null;
						pushStep(`3. 新票种入 IAM Cookie：${ok ? '✅ 成功' : '❌ 失败/超时'}`);
						planted = ok;
						statusText.value = ok ? '已刷新单点登录凭证，正在进入目标系统…' : '新票种入失败，尝试旧票…';
					} else {
						pushStep('3. 票据已过期（16 分钟窗口外且未续期），无法种入新票');
					}
				} catch (e) {
					pushStep('2. getIDPToken 调用异常，回退旧票');
				}
			}

			// 3) 兜底：重放登录时保存的旧票地址
			if (!planted) {
				const setCookieUrl = Session.get('iamSetCookieUrl');
				if (setCookieUrl) {
					const ok = (await jsonp(String(setCookieUrl))) !== null;
					pushStep(`4. 旧票重放种入：${ok ? '✅ 已执行' : '❌ 失败/超时'}`);
					statusText.value = '已尝试刷新凭证，正在进入目标系统…';
				} else {
					pushStep('4. 无登录票据（iamSetCookieUrl 不存在），直接跳转');
					statusText.value = '未找到登录票据，直接进入目标系统…';
				}
			}

			// 调试模式驻留；否则自动跳转（种票是加固，不阻塞入口）
			if (hold) {
				pushStep('调试模式：已驻留，请点击按钮进入目标系统');
			} else {
				pushStep('即将自动跳转…');
				setTimeout(() => {
					window.location.replace(target);
				}, 800);
			}
		});

		return { statusText, steps, hold, targetName, safeTarget, jumpNow };
	},
};
</script>

<style scoped lang="scss">
.sso-jump-wrap {
	display: flex;
	align-items: center;
	justify-content: center;
	min-height: 100vh;
	background: #f0f2f5;
}
.sso-jump-card {
	width: 520px;
	padding: 40px 32px;
	background: #fff;
	border-radius: 8px;
	box-shadow: 0 4px 16px rgba(0, 0, 0, 0.08);
	text-align: center;
	.sso-jump-icon {
		color: var(--el-color-primary);
	}
	.sso-jump-title {
		margin: 16px 0 8px;
		font-size: 18px;
		font-weight: 600;
		color: #303133;
	}
	.sso-jump-status {
		margin: 0;
		font-size: 14px;
		color: #909399;
	}
	.sso-jump-steps {
		margin: 16px auto 0;
		padding: 12px 16px;
		max-width: 440px;
		background: #f7f8fa;
		border-radius: 6px;
		text-align: left;
		list-style: none;
		li {
			font-size: 13px;
			color: #606266;
			line-height: 1.9;
			word-break: break-all;
		}
	}
	.sso-jump-fallback {
		margin: 24px 0 0;
		font-size: 13px;
		color: #909399;
		a {
			color: var(--el-color-primary);
		}
	}
}
</style>
