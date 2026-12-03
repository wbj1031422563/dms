import { RouteRecordRaw } from 'vue-router';

/**
 * 路由meta对象参数说明
 * meta: {
 *      title:          菜单栏及 tagsView 栏、菜单搜索名称（国际化）
 *      isLink：        是否超链接菜单，开启外链条件，`1、isLink: 链接地址不为空`
 *      isHide：        是否隐藏此路由
 *      isKeepAlive：   是否缓存组件状态
 *      isAffix：       是否固定在 tagsView 栏上
 *      isIframe：      是否内嵌窗口，开启条件，`1、isIframe:true 2、isLink：链接地址不为空`
 *      roles：         当前路由权限标识，取角色管理。控制路由显示、隐藏。超级管理员：admin 普通角色：common
 *      icon：          菜单、tagsView 图标，阿里：加 `iconfont xxx`，fontawesome：加 `fa xxx`
 * }
 */

/**
 * 定义动态路由
 * 前端添加路由，请在顶级节点的 `children 数组` 里添加
 * @description 未开启 isRequestRoutes 为 true 时使用（前端控制路由），开启时第一个顶级 children 的路由将被替换成接口请求回来的路由数据
 * @description 各字段请查看 `/@/views/system/menu/component/addMenu.vue 下的 ruleForm`
 * @returns 返回路由菜单数据
 */
export const dynamicRoutes: Array<RouteRecordRaw> = [
	{
		path: '/',
		name: '/',
		component: () => import('/@/layout/index.vue'),
		redirect: '/home',
		meta: {
			isKeepAlive: true,
		},
		children: [],
	},
	{
		path: '/personal',
		name: 'personal',
		component: () => import('/@/views/system/personal/index.vue'),
		meta: {
			title: 'message.router.personal',
			isLink: '',
			isHide: false,
			isKeepAlive: true,
			isAffix: false,
			isIframe: false,
			icon: 'iconfont icon-gerenzhongxin',
		},
	}
];

/**
 * 定义404、401界面
 * @link 参考：https://next.router.vuejs.org/zh/guide/essentials/history-mode.html#netlify
 */
export const notFoundAndNoPower = [
	{
		path: '/:path(.*)*',
		name: 'notFound',
		component: () => import('/@/views/system/error/404.vue'),
		meta: {
			title: 'message.staticRoutes.notFound',
			isHide: true,
		},
	},
	{
		path: '/401',
		name: 'noPower',
		component: () => import('/@/views/system/error/401.vue'),
		meta: {
			title: 'message.staticRoutes.noPower',
			isHide: true,
		},
	},
];

/**
 * 定义静态路由（默认路由）
 * 此路由不要动，前端添加路由的话，请在 `dynamicRoutes 数组` 中添加
 * @description 前端控制直接改 dynamicRoutes 中的路由，后端控制不需要修改，请求接口路由数据时，会覆盖 dynamicRoutes 第一个顶级 children 的内容（全屏，不包含 layout 中的路由出口）
 * @returns 返回路由菜单数据
 */
export const staticRoutes: Array<RouteRecordRaw> = [
	{
		path: '/login',
		name: 'login',
		component: () => import('/@/views/system/login/index.vue'),
		meta: {
			title: '登录',
		},
	},
	{
		path: '/demo',
		name: 'demo',
		component: () => import('/@/views/system/demo/index.vue'),
		meta: {
			title: 'message.router.personal'
		},
	},
	{
		// 出站 SSO 中转页：点卡片后先刷新 IAM 域 SSO 票，再跳目标系统
		path: '/sso-jump',
		name: 'ssoJump',
		component: () => import('/@/views/sso/ssoJump/index.vue'),
		meta: {
			title: 'SSO跳转中',
		},
	},
	{
		// 内部 SSO 出站中转页：带 JWT 调 issue-ticket 换内部票据后跳兄弟系统
		path: '/internal-jump',
		name: 'internalJump',
		component: () => import('/@/views/sso/internalJump/index.vue'),
		meta: {
			title: '内部SSO跳转中',
		},
	},
	{
		path: '/internal-authorize',
		name: 'internalAuthorize',
		component: () => import('/@/views/sso/internalJump/index.vue'),
		meta: { title: '子系统登录' },
	},
	{
		// 内部 SSO 入站落地页：兄弟系统 302 带 ticket 回来，换 DMS 会话
		path: '/sso-ticket',
		name: 'ssoTicket',
		component: () => import('/@/views/sso/ssoTicket/index.vue'),
		meta: {
			title: '单点登录中',
		},
	},
	{
		// 泛微组件 → element-plus 替代 Demo（右键菜单/水印/Cron/裁剪/滚动分页等）
		path: '/wea-demo',
		name: 'weaDemo',
		component: () => import('/@/views/weaDemo/index.vue'),
		meta: {
			title: '组件替代Demo',
		},
	},
	{
		// 门户引擎编辑态 Demo：轻量档（三栏拖排序）+ 完整档（栅格拖拽缩放），验证"拖动只改布局字段"
		path: '/portal-drag-demo',
		name: 'portalDragDemo',
		component: () => import('/@/views/portalDragDemo/index.vue'),
		meta: {
			title: '门户拖拽Demo',
		},
	},
	{
		// 兼容旧书签：正式首页必须走 /home，才能进入顶部导航布局。
		// /home 由后端菜单挂载 portalHome/index.vue；这里不再重复注册一份框架外页面。
		path: '/portal-home',
		name: 'portalHomeLegacyEntry',
		redirect: '/home',
		meta: {
			title: '门户首页',
			isHide: true,
		},
	},
	{
		path: '/portal-page/:code',
		name: 'portalTopic',
		component: () => import('/@/views/portalHome/index.vue'),
		meta: { title: '专题门户' },
	},
	{
		path: '/agent-assistant',
		name: 'agentAssistant',
		component: () => import('/@/views/agentAssistant/index.vue'),
		meta: { title: '智能助手' },
	},
	{
		path: '/agent-center',
		name: 'agentCenter',
		component: () => import('/@/views/agentCenter/index.vue'),
		meta: { title: '智能能力中心', requiresAgentRegistryAdmin: true },
	},
	{
		// 门户管理中心：管理员维护全员默认模板；用户个性化配置仍在 portal-home 内完成
		// 保留下划线路径以兼容现有菜单与工作日志中的入口约定。
		path: '/portal_admin',
		name: 'portalAdmin',
		alias: '/portal-admin',
		component: () => import('/@/views/portalAdmin/index.vue'),
		meta: {
			title: '门户管理中心',
		},
	},
	{
		// 统一任务中心：先聚合现有流程引擎，后续逐步接入外部系统待办与 Agent 任务
		path: '/task-center',
		name: 'taskCenter',
		component: () => import('/@/views/taskCenter/index.vue'),
		meta: {
			title: '任务中心',
		},
	},
	{
		// 面向门户用户的 Agent 交互入口；治理配置仍在 agent-center
		path: '/agent-assistant',
		name: 'agentAssistant',
		component: () => import('/@/views/agentAssistant/index.vue'),
		meta: {
			title: '智能助手',
		},
	},
	{
		// 智能能力治理中心：管理 Agent、MCP 服务和工具风险，不承载业务密钥
		path: '/agent-center',
		name: 'agentCenter',
		component: () => import('/@/views/agentCenter/index.vue'),
		meta: {
			title: '智能能力中心',
			requiresAgentRegistryAdmin: true,
		},
	},
	// 注意：「页面引导管理」已改为后端菜单驱动（帮助中心 → 页面引导，dvadmin_system_menu），
	// 这里不再注册静态路由，避免与动态路由重复（component: pageGuide/index）
];
