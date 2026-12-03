import { RouteRecordRaw } from 'vue-router';

export const AGENT_CENTER_PATH = '/agent-center';

/**
 * 智能能力中心的前端兜底入口。
 * 后端菜单尚未提供该路由时，仍然允许用户进入已授权助手列表；
 * 真正的 Agent/MCP runtime 仍需由后端能力目录和执行服务提供。
 */
export const agentCenterFallbackRoute: RouteRecordRaw = {
	path: AGENT_CENTER_PATH,
	name: 'agentCenterFallback',
	component: () => import('/@/views/aiKnowledge/aiChat/index.vue'),
	meta: {
		title: '智能能力中心',
		isHide: false,
		isKeepAlive: true,
		isLink: '',
		isIframe: false,
		icon: 'iconfont icon-aixin',
	},
};
