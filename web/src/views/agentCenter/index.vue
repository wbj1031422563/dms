<template>
	<div class="agent-center layout-padding">
		<div class="agent-center__shell layout-padding-auto layout-padding-view">
			<header class="agent-center__header">
				<div>
					<p class="agent-center__eyebrow">平台治理 · Agent & MCP</p>
					<h1>智能能力中心</h1>
					<p class="agent-center__intro">统一登记 Agent、MCP 服务与工具风险，让流式运行、组织权限和业务路由有据可查。</p>
				</div>
				<div class="agent-center__actions">
					<el-button :icon="Refresh" :loading="loading" @click="loadCatalog">刷新状态</el-button>
					<el-button type="primary" @click="openAgentDialog">登记 Agent</el-button>
				</div>
			</header>

			<div v-if="errorMessage" class="agent-center__error">
				<el-alert :title="errorMessage" type="error" show-icon :closable="false">
					<template #default><el-button link type="danger" @click="loadCatalog">重新加载</el-button></template>
				</el-alert>
			</div>

			<section class="agent-center__summary" aria-label="智能能力概览">
				<div v-for="card in summaryCards" :key="card.key" class="agent-center__summary-card">
					<div class="agent-center__summary-label">{{ card.label }}</div>
					<strong>{{ summary[card.key] || 0 }}</strong>
					<span>{{ card.hint }}</span>
				</div>
			</section>

			<el-alert class="agent-center__policy" type="info" :closable="false" show-icon>
				<template #title>安全边界</template>
				<template #default>页面只维护元数据、路由和风险等级；密钥由部署配置或密钥中心注入，业务写入工具必须经过人工确认、幂等校验和审计。</template>
			</el-alert>

			<el-card shadow="never" class="agent-center__card">
				<el-tabs v-model="activeTab">
					<el-tab-pane label="Agent 定义" name="agents">
						<div class="agent-center__tabbar">
							<div><h2>Agent 定义</h2><span>先登记能力，再绑定 Agent Runtime 路由</span></div>
							<el-button type="primary" plain @click="openAgentDialog">登记 Agent</el-button>
						</div>
						<el-skeleton v-if="loading" :rows="4" animated />
						<el-empty v-else-if="!agents.length" description="还没有登记 Agent" :image-size="72" />
						<div v-else class="agent-center__grid">
							<article v-for="agent in agents" :key="agent.id" class="agent-center__item">
								<div class="agent-center__item-head">
									<div><h3>{{ agent.name }}</h3><code>{{ agent.code }}</code></div>
									<el-tag :type="statusType(agent.status)" size="small">{{ statusLabel(agent.status) }}</el-tag>
								</div>
								<p>{{ agent.description || '暂无能力说明' }}</p>
								<div class="agent-center__meta"><span>场景：{{ agent.scene }}</span><span>协议：{{ agent.stream_protocol.toUpperCase() }}</span><span>超时：{{ agent.default_timeout_seconds }} 秒</span></div>
								<div class="agent-center__route">路由 {{ agent.route_code || '待绑定' }} <span>{{ agent.provider || '提供方待登记' }}</span></div>
							</article>
						</div>
					</el-tab-pane>

					<el-tab-pane label="MCP 服务" name="servers">
						<div class="agent-center__tabbar">
							<div><h2>MCP 服务</h2><span>连接配置只展示主机摘要，不在页面回显 Token 或 OAuth 密钥</span></div>
							<el-button type="primary" plain @click="openServerDialog">登记 MCP</el-button>
						</div>
						<el-empty v-if="!servers.length" description="还没有登记 MCP 服务" :image-size="72" />
						<div v-else class="agent-center__grid">
							<article v-for="server in servers" :key="server.id" class="agent-center__item">
								<div class="agent-center__item-head">
									<div><h3>{{ server.name }}</h3><code>{{ server.server_code }}</code></div>
									<el-tag :type="statusType(server.status)" size="small">{{ statusLabel(server.status) }}</el-tag>
								</div>
								<p>{{ server.endpoint_host }} · {{ server.transport }} · {{ server.auth_mode }}</p>
								<div class="agent-center__meta"><span>工具 {{ server.tool_count }} 个</span><span>健康：{{ healthLabel(server.health_status) }}</span><span>{{ server.owner_department || '责任部门待登记' }}</span></div>
								<div class="agent-center__tool-tags"><el-tag v-for="tool in server.tools" :key="tool.id" size="small" :type="riskType(tool.risk_level)">{{ tool.name }}</el-tag></div>
							</article>
						</div>
					</el-tab-pane>

					<el-tab-pane label="工具目录" name="tools">
						<div class="agent-center__tabbar"><div><h2>工具目录</h2><span>工具风险是 Agent 路由和人工确认的前置条件</span></div></div>
						<el-empty v-if="!tools.length" description="还没有登记 MCP 工具" :image-size="72" />
						<div v-else class="agent-center__tools">
							<div v-for="tool in tools" :key="tool.id" class="agent-center__tool-row">
								<div><strong>{{ tool.name }}</strong><code>{{ tool.tool_code }}</code><p>{{ tool.description || '暂无工具说明' }}</p></div>
								<el-tag :type="riskType(tool.risk_level)" size="small">{{ riskLabel(tool.risk_level) }}</el-tag>
							</div>
						</div>
					</el-tab-pane>
				</el-tabs>
			</el-card>
		</div>

		<el-dialog v-model="agentDialogVisible" title="登记 Agent" width="520px" destroy-on-close>
			<el-form ref="agentFormRef" :model="agentForm" :rules="agentRules" label-width="104px">
				<el-form-item label="Agent 标识" prop="code"><el-input v-model="agentForm.code" placeholder="例如 portal.search" /></el-form-item>
				<el-form-item label="名称" prop="name"><el-input v-model="agentForm.name" /></el-form-item>
				<el-form-item label="业务场景" prop="scene"><el-input v-model="agentForm.scene" placeholder="例如 portal.search" /></el-form-item>
				<el-form-item label="路由标识"><el-input v-model="agentForm.route_code" placeholder="后续绑定 Agent Runtime 路由" /></el-form-item>
				<el-form-item label="上游提供方"><el-input v-model="agentForm.provider" placeholder="例如 internal / openai-compatible" /></el-form-item>
				<el-form-item label="流式协议"><el-select v-model="agentForm.stream_protocol" class="agent-center__full"><el-option label="SSE" value="sse" /><el-option label="NDJSON" value="ndjson" /><el-option label="WebSocket" value="websocket" /><el-option label="内部事件" value="internal" /></el-select></el-form-item>
				<el-form-item label="状态"><el-select v-model="agentForm.status" class="agent-center__full"><el-option label="草稿" value="draft" /><el-option label="测试中" value="testing" /><el-option label="已发布" value="published" /></el-select></el-form-item>
			</el-form>
			<template #footer><el-button @click="agentDialogVisible = false">取消</el-button><el-button type="primary" :loading="saving" @click="submitAgent">保存登记</el-button></template>
		</el-dialog>

		<el-dialog v-model="serverDialogVisible" title="登记 MCP 服务" width="520px" destroy-on-close>
			<el-form ref="serverFormRef" :model="serverForm" :rules="serverRules" label-width="104px">
				<el-form-item label="MCP 标识" prop="server_code"><el-input v-model="serverForm.server_code" placeholder="例如 portal-tools" /></el-form-item>
				<el-form-item label="服务名称" prop="name"><el-input v-model="serverForm.name" /></el-form-item>
				<el-form-item label="传输方式"><el-select v-model="serverForm.transport" class="agent-center__full"><el-option label="Streamable HTTP" value="streamable_http" /><el-option label="SSE" value="sse" /><el-option label="STDIO" value="stdio" /></el-select></el-form-item>
				<el-form-item label="服务地址"><el-input v-model="serverForm.endpoint_url" placeholder="只登记地址，不填写 Token" /></el-form-item>
				<el-form-item label="认证方式"><el-select v-model="serverForm.auth_mode" class="agent-center__full"><el-option label="无认证" value="none" /><el-option label="Token" value="token" /><el-option label="OAuth2" value="oauth2" /><el-option label="统一身份认证" value="iam" /></el-select></el-form-item>
				<el-form-item label="状态"><el-select v-model="serverForm.status" class="agent-center__full"><el-option label="草稿" value="draft" /><el-option label="测试中" value="testing" /><el-option label="已启用" value="active" /></el-select></el-form-item>
			</el-form>
			<template #footer><el-button @click="serverDialogVisible = false">取消</el-button><el-button type="primary" :loading="saving" @click="submitServer">保存登记</el-button></template>
		</el-dialog>
	</div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue';
import { ElMessage, type FormInstance, type FormRules } from 'element-plus';
import { Refresh } from '@element-plus/icons-vue';
import { createAgentDefinition, createMcpServer, getAgentRegistryCatalog, type AgentDefinition, type McpServer, type McpTool } from '/@/api/agentRegistry';

const loading = ref(false);
const saving = ref(false);
const errorMessage = ref('');
const activeTab = ref('agents');
const agents = ref<AgentDefinition[]>([]);
const servers = ref<McpServer[]>([]);
const tools = ref<McpTool[]>([]);
const summary = reactive({ agents: 0, published_agents: 0, mcp_servers: 0, enabled_tools: 0, running_runs: 0 });
const agentDialogVisible = ref(false);
const serverDialogVisible = ref(false);
const agentFormRef = ref<FormInstance>();
const serverFormRef = ref<FormInstance>();
const agentForm = reactive<Record<string, any>>({ code: '', name: '', scene: '', route_code: '', provider: '', stream_protocol: 'sse', status: 'draft' });
const serverForm = reactive<Record<string, any>>({ server_code: '', name: '', transport: 'streamable_http', endpoint_url: '', auth_mode: 'none', status: 'draft' });
const agentRules: FormRules = { code: [{ required: true, message: '请输入 Agent 标识', trigger: 'blur' }], name: [{ required: true, message: '请输入 Agent 名称', trigger: 'blur' }], scene: [{ required: true, message: '请输入业务场景', trigger: 'blur' }] };
const serverRules: FormRules = { server_code: [{ required: true, message: '请输入 MCP 标识', trigger: 'blur' }], name: [{ required: true, message: '请输入服务名称', trigger: 'blur' }] };
const summaryCards = [
	{ key: 'agents', label: 'Agent 定义', hint: '已登记能力' },
	{ key: 'published_agents', label: '已发布 Agent', hint: '可参与路由' },
	{ key: 'mcp_servers', label: 'MCP 服务', hint: '已登记连接' },
	{ key: 'enabled_tools', label: '启用工具', hint: '可进入策略评估' },
	{ key: 'running_runs', label: '运行中', hint: 'Agent Runtime 任务' },
] as const;

function statusLabel(status: string) { return ({ draft: '草稿', testing: '测试中', published: '已发布', active: '已启用', disabled: '已停用' } as Record<string, string>)[status] || status; }
function statusType(status: string) { return status === 'published' || status === 'active' ? 'success' : status === 'disabled' ? 'info' : status === 'testing' ? 'warning' : ''; }
function healthLabel(status: string) { return ({ unknown: '待检查', healthy: '正常', unhealthy: '异常' } as Record<string, string>)[status] || status; }
function riskLabel(level: string) { return ({ readonly: '只读', confirm: '需确认', write: '业务写入' } as Record<string, string>)[level] || level; }
function riskType(level: string) { return level === 'readonly' ? 'success' : level === 'confirm' ? 'warning' : 'danger'; }

async function loadCatalog() {
	loading.value = true;
	errorMessage.value = '';
	try {
		const response = await getAgentRegistryCatalog();
		Object.assign(summary, response.data?.summary || {});
		agents.value = response.data?.agents || [];
		servers.value = response.data?.servers || [];
		tools.value = response.data?.tools || [];
	} catch (error: any) {
		errorMessage.value = error?.msg || '智能能力目录加载失败，请稍后重试';
	} finally { loading.value = false; }
}

function openAgentDialog() { Object.assign(agentForm, { code: '', name: '', scene: '', route_code: '', provider: '', stream_protocol: 'sse', status: 'draft' }); agentDialogVisible.value = true; }
function openServerDialog() { Object.assign(serverForm, { server_code: '', name: '', transport: 'streamable_http', endpoint_url: '', auth_mode: 'none', status: 'draft' }); serverDialogVisible.value = true; }

async function submitAgent() {
	if (!(await agentFormRef.value?.validate())) return;
	saving.value = true;
	try { await createAgentDefinition({ ...agentForm }); ElMessage.success('Agent 已登记'); agentDialogVisible.value = false; await loadCatalog(); } finally { saving.value = false; }
}

async function submitServer() {
	if (!(await serverFormRef.value?.validate())) return;
	saving.value = true;
	try { await createMcpServer({ ...serverForm }); ElMessage.success('MCP 服务已登记'); serverDialogVisible.value = false; await loadCatalog(); } finally { saving.value = false; }
}

onMounted(() => void loadCatalog());
</script>

<style scoped>
.agent-center { min-height: 100%; background: var(--dms-page-bg, #f4f7fb); }
.agent-center__shell { max-width: 1280px; margin: 0 auto; }
.agent-center__header, .agent-center__tabbar { display: flex; align-items: flex-end; justify-content: space-between; gap: 24px; }
.agent-center__header { margin-bottom: 20px; }
.agent-center__eyebrow { margin: 0 0 8px; color: var(--el-color-primary); font-size: 12px; font-weight: 700; letter-spacing: .14em; text-transform: uppercase; }
.agent-center h1 { margin: 0; color: var(--el-text-color-primary); font-size: 30px; }
.agent-center__intro, .agent-center__tabbar span { margin: 8px 0 0; color: var(--el-text-color-secondary); font-size: 13px; }
.agent-center__actions { display: flex; gap: 10px; }
.agent-center__error { margin-bottom: 16px; }
.agent-center__summary { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px; margin-bottom: 16px; }
.agent-center__summary-card { padding: 16px; border: 1px solid var(--el-border-color-light); border-radius: 14px; background: var(--el-bg-color); }
.agent-center__summary-label { color: var(--el-text-color-secondary); font-size: 13px; }
.agent-center__summary-card strong { display: block; margin: 9px 0 4px; color: var(--el-color-primary); font-size: 28px; }
.agent-center__summary-card span { color: var(--el-text-color-placeholder); font-size: 12px; }
.agent-center__policy { margin-bottom: 16px; }
.agent-center__card { border-radius: 14px; }
.agent-center__tabbar { align-items: center; margin-bottom: 16px; }
.agent-center__tabbar h2 { margin: 0; color: var(--el-text-color-primary); font-size: 18px; }
.agent-center__grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.agent-center__item { min-width: 0; padding: 16px; border: 1px solid var(--el-border-color-lighter); border-radius: 12px; background: var(--el-fill-color-lighter); }
.agent-center__item-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
.agent-center__item h3 { margin: 0 0 6px; color: var(--el-text-color-primary); font-size: 16px; }
.agent-center code { color: var(--el-text-color-secondary); font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 12px; overflow-wrap: anywhere; }
.agent-center__item p { min-height: 20px; margin: 14px 0 10px; color: var(--el-text-color-secondary); font-size: 13px; line-height: 1.6; }
.agent-center__meta { display: flex; flex-wrap: wrap; gap: 10px 16px; color: var(--el-text-color-placeholder); font-size: 12px; }
.agent-center__route { margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--el-border-color-lighter); color: var(--el-text-color-regular); font-size: 12px; }
.agent-center__route span { float: right; color: var(--el-text-color-placeholder); }
.agent-center__tool-tags { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 12px; }
.agent-center__tools { display: grid; gap: 8px; }
.agent-center__tool-row { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 13px 14px; border: 1px solid var(--el-border-color-lighter); border-radius: 10px; }
.agent-center__tool-row strong, .agent-center__tool-row code, .agent-center__tool-row p { display: block; }
.agent-center__tool-row p { margin: 5px 0 0; color: var(--el-text-color-secondary); font-size: 12px; }
.agent-center__full { width: 100%; }
@media (max-width: 1000px) { .agent-center__summary { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (max-width: 760px) { .agent-center__header, .agent-center__tabbar { align-items: stretch; flex-direction: column; } .agent-center__actions { width: 100%; } .agent-center__actions .el-button { flex: 1; } .agent-center__summary, .agent-center__grid { grid-template-columns: 1fr; } }
@media (max-width: 480px) { .agent-center__summary { grid-template-columns: 1fr 1fr; } .agent-center__summary-card:last-child { grid-column: 1 / -1; } .agent-center h1 { font-size: 25px; } .agent-center__tool-row { align-items: flex-start; flex-direction: column; } }
</style>
