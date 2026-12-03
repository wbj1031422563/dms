<template>
	<div class="internal-jump-wrap">
		<div class="internal-jump-card">
			<h3 class="internal-jump-title">{{ standalone ? '子系统登录' : '正在跳转到目标系统' }}</h3>
			<p class="internal-jump-status">{{ statusText }}</p>
			<ul class="internal-jump-steps">
				<li v-for="(s, i) in steps" :key="i">{{ s }}</li>
			</ul>
			<p class="internal-jump-fallback">
				<a href="#/">返回门户首页</a>
			</p>
		</div>
	</div>
</template>

<script setup lang="ts" name="internalJump">
import { onMounted, ref } from 'vue';
import { useRoute } from 'vue-router';
import { request } from '/@/utils/service';
import { parsePortalLaunchContext } from '/@/utils/launchContext';
import { NextLoading } from '/@/utils/loading';

/**
 * 内部多系统 SSO 出站中转页。
 *
 * 卡片带 target（兄弟系统标识）跳到这里 → 带 DMS 登录态 JWT 调
 * issue-ticket 签发一次性内部票据 → 浏览器直达兄弟系统 /sso-ticket 落地页。
 * 设计：docs/统一认证框架设计/05-内部多系统SSO.md
 */
const route = useRoute();
const standalone = route.name === 'internalAuthorize';
const statusText = ref('正在申请内部单点凭证…');
const steps = ref<string[]>([]);

onMounted(async () => {
	NextLoading.done();
	const target = typeof route.query.target === 'string' ? route.query.target : '';
	steps.value.push(`目标系统标识：${target || '（缺失）'}`);
	if (!/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$/.test(target)) {
		statusText.value = '目标系统标识无效，请从应用入口重试';
		return;
	}
	const state = typeof route.query.state === 'string' ? route.query.state : '';
	if (standalone && !/^[A-Za-z0-9_-]{32,128}$/.test(state)) {
		statusText.value = '登录请求无效，请从子系统重新发起登录';
		return;
	}
	try {
		const launchContext = parsePortalLaunchContext(route.query.launch_context);
		const res: any = await request({
			url: standalone ? '/api/internal-sso/authorize/' : '/api/internal-sso/issue-ticket/',
			method: 'post',
			data: standalone ? { target, state } : { target, launch_context: launchContext },
		});
		if (res.code === 2000 && res.data?.url) {
			statusText.value = '凭证签发成功，正在进入目标系统…';
			steps.value.push('内部票据签发成功');
			window.location.replace(res.data.url);
			return;
		}
		statusText.value = res.msg || '内部单点凭证签发失败';
		steps.value.push(`签发失败：${res.msg || '未知原因'}`);
	} catch (err: any) {
		statusText.value = '请求失败，请检查登录状态后重试';
		steps.value.push(`请求失败：${err.msg || err.message || err}`);
	}
});
</script>

<style scoped lang="scss">
.internal-jump-wrap {
	display: flex;
	align-items: center;
	justify-content: center;
	min-height: 100vh;
	background: #f0f2f5;
}
.internal-jump-card {
	width: 520px;
	padding: 40px 32px;
	background: #fff;
	border-radius: 8px;
	box-shadow: 0 4px 16px rgba(0, 0, 0, 0.08);
	text-align: center;
	.internal-jump-title {
		margin: 0 0 8px;
		font-size: 18px;
		font-weight: 600;
		color: #303133;
	}
	.internal-jump-status {
		margin: 0;
		font-size: 14px;
		color: #909399;
	}
	.internal-jump-steps {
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
	.internal-jump-fallback {
		margin: 24px 0 0;
		font-size: 13px;
		color: #909399;
		a {
			color: var(--el-color-primary);
		}
	}
}
</style>
