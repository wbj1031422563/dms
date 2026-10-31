<template>
	<div class="sso-ticket-wrap">
		<div class="sso-ticket-card">
			<h3 class="sso-ticket-title">正在完成单点登录…</h3>
			<p class="sso-ticket-status">{{ statusText }}</p>
			<ul class="sso-ticket-steps">
				<li v-for="(s, i) in steps" :key="i">{{ s }}</li>
			</ul>
			<p class="sso-ticket-fallback">
				<a href="#/login">返回登录页</a>
			</p>
		</div>
	</div>
</template>

<script setup lang="ts" name="ssoTicket">
import { onMounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import Cookies from 'js-cookie';
import { storeToRefs } from 'pinia';
import { Session } from '/@/utils/storage';
import { request } from '/@/utils/service';
import { useThemeConfig } from '/@/stores/themeConfig';
import { initFrontEndControlRoutes } from '/@/router/frontEnd';
import { initBackEndControlRoutes } from '/@/router/backEnd';
import { DictionaryStore } from '/@/stores/dictionary';
import { NextLoading } from '/@/utils/loading';

/**
 * 内部多系统 SSO 入站落地页。
 *
 * 兄弟系统 302 到 DMS /sso-ticket?ticket=…&target=sys_x 后，
 * 本页调 sso-ticket-exchange：DMS 向兄弟系统 introspect 换身份 → 建 DMS 会话 → 进首页。
 * 设计：docs/统一认证框架设计/05-内部多系统SSO.md
 */
const route = useRoute();
const router = useRouter();
const storesThemeConfig = useThemeConfig();
const { themeConfig } = storeToRefs(storesThemeConfig);
const statusText = ref('正在完成单点登录…');
const steps = ref<string[]>([]);

onMounted(async () => {
	const ticket = String(route.query.ticket || '');
	const target = String(route.query.target || '');
	steps.value.push(`来源系统：${target || '未知'}，票据：${ticket ? '已获取' : '缺失'}`);
	if (!ticket || !target) {
		statusText.value = '缺少单点参数，请从来源系统重新进入';
		return;
	}
	try {
		const res: any = await request({
			url: '/api/internal-sso/sso-ticket-exchange/',
			method: 'post',
			data: { ticket, target },
		});
		if (res.code === 2000 && res.data?.access) {
			Cookies.set('username', res.data.user.username);
			Session.set('token', res.data.access);
			statusText.value = '登录成功，正在进入系统…';
			steps.value.push('身份交换成功');
			DictionaryStore().getSystemDictionarys();
			if (!themeConfig.value.isRequestRoutes) {
				await initFrontEndControlRoutes();
			} else {
				await initBackEndControlRoutes();
			}
			if (!window.nextLoading) NextLoading.start();
			router.replace('/');
			return;
		}
		statusText.value = res.msg || '单点登录失败';
		steps.value.push(`失败：${res.msg || '未知原因'}`);
	} catch (err: any) {
		statusText.value = '单点登录失败，请从来源系统重新进入';
		steps.value.push(`失败：${err.msg || err.message || err}`);
	}
});
</script>

<style scoped lang="scss">
.sso-ticket-wrap {
	display: flex;
	align-items: center;
	justify-content: center;
	min-height: 100vh;
	background: #f0f2f5;
}
.sso-ticket-card {
	width: 520px;
	padding: 40px 32px;
	background: #fff;
	border-radius: 8px;
	box-shadow: 0 4px 16px rgba(0, 0, 0, 0.08);
	text-align: center;
	.sso-ticket-title {
		margin: 0 0 8px;
		font-size: 18px;
		font-weight: 600;
		color: #303133;
	}
	.sso-ticket-status {
		margin: 0;
		font-size: 14px;
		color: #909399;
	}
	.sso-ticket-steps {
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
	.sso-ticket-fallback {
		margin: 24px 0 0;
		font-size: 13px;
		color: #909399;
		a {
			color: var(--el-color-primary);
		}
	}
}
</style>
