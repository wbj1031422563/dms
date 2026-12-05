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
					<el-button plain :loading="ollamaLoading" @click="loadOllamaProbe">探测 Ollama</el-button>
					<el-button type="success" plain @click="openActionDialog">登记流程动作</el-button>
					<el-button type="primary" @click="openAgentDialog">登记 Agent</el-button>
				</div>
			</header>

			<div v-if="errorMessage" class="agent-center__error">
				<el-alert :title="errorMessage" type="error" show-icon :closable="false">
					<template #default><el-button link type="danger" @click="loadCatalog">重新加载</el-button></template>
				</el-alert>
			</div>
			<el-alert v-if="optionalEndpointWarning" class="agent-center__error" title="部分运维数据暂不可用" type="warning" show-icon :closable="false">
				<template #default>{{ optionalEndpointWarning }} 主目录和模型探测仍可正常使用。</template>
			</el-alert>

			<section class="agent-center__summary" aria-label="智能能力概览">
				<div v-for="card in summaryCards" :key="card.key" class="agent-center__summary-card">
					<div class="agent-center__summary-label">{{ card.label }}</div>
					<strong>{{ summary[card.key] || 0 }}</strong>
					<span>{{ card.hint }}</span>
				</div>
			</section>

			<section class="agent-center__integration-summary" aria-label="子系统 API 概览">
				<div><span>子系统 API 能力</span><strong>{{ subsystemApiSummary.runtime_ready || 0 }}<small> / {{ subsystemApiSummary.registered || 0 }} 已进入运行态</small></strong></div>
				<div><span>API 调用总量</span><strong>{{ subsystemApiSummary.invocations_total || 0 }}</strong></div>
				<div><span>执行中</span><strong class="is-warning">{{ subsystemApiSummary.invocations_running || 0 }}</strong></div>
				<div><span>失败 / 超时</span><strong class="is-danger">{{ subsystemApiSummary.invocations_failed || 0 }}</strong></div>
				<el-button link type="primary" @click="activeTab = 'subsystemInvocations'">查看 API 审计</el-button>
			</section>

			<el-alert class="agent-center__policy" type="info" :closable="false" show-icon>
				<template #title>安全边界</template>
				<template #default>页面只维护元数据、路由和风险等级；密钥由部署配置或密钥中心注入，业务写入工具必须经过人工确认、幂等校验和审计。</template>
			</el-alert>
			<el-alert v-if="catalogPolicy.mcp_allowed_hosts_configured === false" class="agent-center__policy" type="warning" :closable="false" show-icon>
				<template #title>MCP 出站白名单尚未配置</template>
				<template #default>当前所有远程 MCP 调用都会被阻断。请在部署环境设置 DMS_MCP_CLIENT_ALLOWED_HOSTS，并在登记服务后执行健康探测。</template>
			</el-alert>
			<el-alert v-if="catalogPolicy.health_summary?.unknown" class="agent-center__policy" type="warning" :closable="false" show-icon>
				<template #title>有 {{ catalogPolicy.health_summary.unknown }} 个启用中的 MCP 尚未探测</template>
				<template #default>待检查服务不会进入模型可发现路由，也不能被 Agent 或流程动作调用。请在“MCP 服务”页执行“探测并同步工具”。</template>
			</el-alert>

			<el-card shadow="never" class="agent-center__diagnostics-card">
				<div class="agent-center__tabbar">
					<div><h2>平台自检</h2><span>只读取本地运行状态与策略，不会自动调用远程 MCP 或 Ollama</span></div>
					<div class="agent-center__diagnostics-actions">
						<el-tag :type="diagnosticStatusType(diagnostics.status)" effect="plain">{{ diagnosticStatusLabel(diagnostics.status) }}</el-tag>
						<el-button plain :loading="diagnosticsLoading" @click="loadDiagnostics">重新自检</el-button>
					</div>
				</div>
				<el-alert v-if="diagnosticsWarning" class="agent-center__diagnostics-warning" :title="diagnosticsWarning" type="warning" show-icon :closable="false" />
				<div v-else class="agent-center__diagnostics-grid">
					<div v-for="check in diagnostics.checks" :key="check.key" class="agent-center__diagnostic-item">
						<div class="agent-center__diagnostic-head"><strong>{{ check.label }}</strong><el-tag size="small" :type="diagnosticStatusType(check.status)">{{ diagnosticStatusLabel(check.status) }}</el-tag></div>
						<p>{{ check.detail }}</p>
					</div>
				</div>
			</el-card>

			<el-card shadow="never" class="agent-center__recovery-card">
				<div class="agent-center__tabbar">
					<div><h2>运行回收控制</h2><span>先读取回收预览，再由管理员输入确认短语执行；不会探测远程服务</span></div>
					<div class="agent-center__diagnostics-actions">
						<el-tag v-if="recoveryLoaded" :type="recoveryPreview.total ? 'warning' : 'success'" effect="plain">{{ recoveryPreview.total ? `${recoveryPreview.total} 条待处理` : '当前无需回收' }}</el-tag>
						<el-button plain :loading="recoveryLoading" @click="loadRecoveryPreview">刷新预览</el-button>
						<el-button type="danger" plain :loading="recoveryExecuting" :disabled="!recoveryPreview.total" @click="executeRuntimeRecovery">确认回收</el-button>
					</div>
				</div>
				<el-alert v-if="recoveryWarning" :title="recoveryWarning" type="warning" show-icon :closable="false" />
				<template v-else>
					<div class="agent-center__recovery-summary">
						<div><span>Agent 运行</span><strong>{{ recoveryPreview.candidates.agent_runs }}</strong><small>心跳、租约或截止时间失效</small></div>
						<div><span>MCP 审计</span><strong>{{ recoveryPreview.candidates.mcp_invocations }}</strong><small>超过调用超时阈值</small></div>
						<div><span>子系统 API</span><strong>{{ recoveryPreview.candidates.subsystem_api_invocations }}</strong><small>超过调用超时阈值</small></div>
						<div><span>Agent 心跳阈值</span><strong>{{ recoveryPreview.thresholds.agent_runtime_stale_seconds }} 秒</strong><small>只读预览，不自动修改</small></div>
					</div>
					<div v-if="recovery.audits.length" class="agent-center__recovery-audits">
						<strong>最近维护审计</strong>
						<div v-for="audit in recovery.audits.slice(0, 3)" :key="audit.id" class="agent-center__recovery-audit"><el-tag size="small" :type="audit.status === 'completed' ? 'success' : audit.status === 'failed' ? 'danger' : 'warning'">{{ audit.status === 'completed' ? '已完成' : audit.status === 'failed' ? '失败' : '执行中' }}</el-tag><span>{{ audit.operator.name }}</span><code>{{ compactJson(audit.summary) }}</code><small>{{ formatTime(audit.completed_at || audit.created_at) }}</small></div>
					</div>
				</template>
			</el-card>

			<el-card shadow="never" class="agent-center__control-plane-card">
				<div class="agent-center__tabbar">
					<div><h2>控制面一致性</h2><span>对比 Git 中的脱敏基线与当前数据库，只读展示差异，不会自动改库</span></div>
					<div class="agent-center__diagnostics-actions">
						<el-tag :type="controlPlaneStatusType(controlPlane.status)" effect="plain">{{ controlPlaneStatusLabel(controlPlane.status) }}</el-tag>
						<el-button plain :loading="controlPlaneLoading" @click="loadControlPlane">重新校验</el-button>
					</div>
				</div>
				<el-alert v-if="controlPlane.status === 'unconfigured'" :title="controlPlane.baseline.reason || '尚未配置脱敏控制面清单'" type="info" show-icon :closable="false">
					<template #default>可通过 DMS_CONTROL_PLANE_MANIFEST_PATH 指定清单路径，或在仓库 docs/database 中放置脱敏快照。</template>
				</el-alert>
				<template v-else>
					<div class="agent-center__control-plane-summary">
						<div><span>基线清单</span><strong>{{ controlPlane.baseline.file_name || '—' }}</strong><small>{{ formatTime(controlPlane.baseline.generated_at || null) }}</small></div>
						<div><span>缺失记录</span><strong :class="{ 'is-danger': controlPlane.comparison?.missing.length }">{{ controlPlane.comparison?.missing.length || 0 }}</strong><small>Agent / MCP / 流程动作</small></div>
						<div><span>配置漂移</span><strong :class="{ 'is-warning': controlPlane.comparison?.drift.length }">{{ controlPlane.comparison?.drift.length || 0 }}</strong><small>字段不一致</small></div>
						<div><span>额外记录</span><strong>{{ controlPlane.comparison?.extra.length || 0 }}</strong><small>严格模式 {{ controlPlane.strict ? '已开启' : '已关闭' }}</small></div>
					</div>
					<el-alert v-if="controlPlane.status === 'drift'" class="agent-center__control-plane-alert" title="发现控制面差异" type="warning" show-icon :closable="false">
						<template #default>下面的同步计划仅用于人工复核和部署编排，不包含凭据，也不会自动创建、更新或删除记录。</template>
					</el-alert>
					<div v-if="controlPlane.comparison?.issues?.length" class="agent-center__control-plane-issues">
						<div v-for="(issue, index) in controlPlane.comparison.issues.slice(0, 20)" :key="`${issue.type}-${issue.collection}-${issue.item}-${index}`" class="agent-center__control-plane-issue">
							<el-tag size="small" :type="controlPlaneIssueType(issue.type)">{{ controlPlaneIssueLabel(issue.type) }}</el-tag>
							<strong>{{ controlPlaneCollectionLabel(issue.collection || 'schema') }}</strong>
							<code>{{ issue.item || issue.value || '—' }}</code>
							<span v-if="issue.fields?.length">{{ issue.fields.join('；') }}</span>
						</div>
						<p v-if="controlPlane.comparison.issues.length > 20" class="agent-center__control-plane-more">仅展示前 20 项，请下载或执行管理命令查看完整计划。</p>
					</div>
					<div v-else class="agent-center__control-plane-clean"><el-tag type="success" effect="plain">已一致</el-tag><span>当前数据库与脱敏基线一致。</span></div>
					<div class="agent-center__control-plane-plan">
						<div><strong>只读同步计划</strong><el-tag size="small" type="warning" effect="plain">不会自动写入</el-tag></div>
						<p v-if="!controlPlane.sync_plan.operations.length">当前没有待人工处理的同步操作。</p>
						<ol v-else><li v-for="operation in controlPlane.sync_plan.operations.slice(0, 8)" :key="`${operation.operation}-${operation.resource}-${operation.identity}`">{{ controlPlaneOperationLabel(operation.operation) }}：{{ operation.resource }} · {{ operation.identity }}<small>{{ operation.reason }}</small></li></ol>
					</div>
				</template>
			</el-card>

			<el-card shadow="never" class="agent-center__provider-card">
				<div class="agent-center__tabbar">
					<div><h2>本地模型提供方</h2><span>Ollama 只负责结构化规划提议，工具执行仍由 Agent Runtime 授权</span></div>
					<div class="agent-center__actions">
						<el-button plain :loading="ollamaLoading" @click="loadOllamaProbe">刷新模型</el-button>
						<el-button type="primary" plain :loading="ollamaTestLoading" :disabled="ollamaProbe.status !== 'healthy'" @click="testOllama">测试只读工具调用</el-button>
					</div>
				</div>
				<el-alert v-if="ollamaProbe.status === 'healthy'" :title="`Ollama ${ollamaProbe.version || ''} · 当前聊天模型 ${ollamaProbe.selected_chat_model || '未选择'}`" type="success" :closable="false" show-icon>
					<template #default>原生 tools：{{ ollamaProbe.native_tool_calling ? '可用' : '未确认' }} · 发现 {{ ollamaProbe.models?.length || 0 }} 个本地模型</template>
				</el-alert>
				<el-alert v-else :title="ollamaProbe.error?.message || 'Ollama 尚未完成探测'" type="warning" :closable="false" show-icon />
				<div v-if="ollamaProbe.planner" class="agent-center__planner-status">
					<span>意图规划：{{ ollamaProbe.planner.enabled ? '已启用' : '未启用' }}</span>
					<el-tag size="small" type="success">{{ ollamaProbe.planner.provider }}</el-tag>
					<el-tag size="small">{{ ollamaProbe.planner.model }}</el-tag>
					<el-tag size="small" effect="plain">{{ ollamaProbe.planner.mode }}</el-tag>
					<el-tag size="small" :type="ollamaProbe.planner.execution_mode === 'experimental' ? 'danger' : 'success'">执行模式：{{ ollamaProbe.planner.execution_mode || 'strict' }}</el-tag>
					<span class="agent-center__planner-fallback">工具白名单 {{ ollamaProbe.planner.tool_allowlist?.length || 0 }} 项 · 故障回退：DMS 规则路由</span>
				</div>
				<div v-if="ollamaProbe.models?.length" class="agent-center__model-tags"><el-tag v-for="model in ollamaProbe.models" :key="model" size="small" :type="model === ollamaProbe.selected_chat_model ? 'success' : undefined">{{ model }}</el-tag></div>
				<p v-if="ollamaToolCall" class="agent-center__tool-result">工具提议：<code>{{ ollamaToolCall.name || '未返回工具' }}</code> · 参数 <code>{{ JSON.stringify(ollamaToolCall.arguments || {}) }}</code></p>
			</el-card>

			<el-card shadow="never" class="agent-center__card">
				<el-tabs v-model="activeTab">
					<el-tab-pane label="助手路由" name="routes">
						<div class="agent-center__tabbar">
							<div><h2>助手路由目录</h2><span>按当前用户权限自动汇总内置能力、页面菜单、流程动作和只读 MCP</span></div>
							<el-button plain :loading="routesLoading" @click="loadRoutes">刷新路由</el-button>
						</div>
						<el-alert class="agent-center__route-note" type="info" :closable="false" show-icon>
							<template #default>新增已发布且已授权的流程动作、已授权菜单或“允许 Agent”的只读 MCP 后，路由会自动出现在这里；每次实际执行仍会重新校验权限。</template>
						</el-alert>
						<el-empty v-if="!assistantRoutes.length" description="暂无可发现的助手路由" :image-size="72" />
						<div v-else class="agent-center__grid">
							<article v-for="route in assistantRoutes" :key="route.code" class="agent-center__item">
								<div class="agent-center__item-head"><div><h3>{{ route.title }}</h3><code>{{ route.code }}</code></div><div class="agent-center__tool-actions"><el-tag size="small" :type="riskType(route.risk_level)">{{ riskLabel(route.risk_level) }}</el-tag><el-tag size="small" effect="plain" :type="routeHealthType(route.health_status)" :title="route.health_reason">{{ routeHealthLabel(route.health_status) }}</el-tag></div></div>
								<p>{{ route.description }}</p>
								<div class="agent-center__meta"><span>意图：{{ route.intent }}</span><span>执行器：{{ executorLabel(route.executor_type) }}</span><span>来源：{{ route.source }}</span></div>
								<div class="agent-center__route">工具 {{ route.tool_code || '—' }} <span>{{ route.target?.path || route.action_code || route.route_code || '由运行时解析' }}</span></div>
							</article>
						</div>
					</el-tab-pane>

					<el-tab-pane label="运行监控" name="runs">
						<div class="agent-center__tabbar">
							<div><h2>Agent Runtime 运行监控</h2><span>查看队列、运行、失败和超时状态；管理员取消会写入运行事件链</span><small v-if="lastRunRefreshAt" class="agent-center__refresh-note">自动刷新已开启 · 最近更新 {{ formatTime(lastRunRefreshAt) }} · 心跳阈值 {{ runSummary.stale_seconds || '—' }} 秒</small></div>
							<el-button plain :loading="runsLoading" @click="loadRuns">刷新运行</el-button>
						</div>
						<div class="agent-center__run-summary">
							<div><span>当前范围</span><strong>{{ runSummary.total }}</strong></div>
							<div><span>排队 / 运行</span><strong class="is-warning">{{ runSummary.active }}</strong></div>
							<div><span>失败</span><strong class="is-danger">{{ runSummary.failed }}</strong></div>
							<div><span>已超时</span><strong class="is-danger">{{ runSummary.overdue }}</strong></div>
							<div><span>待回收</span><strong :class="{ 'is-danger': runSummary.stale }">{{ runSummary.stale }}</strong><small>心跳/租约失效</small></div>
						</div>
						<div class="agent-center__run-filters">
							<el-select v-model="runStatusFilter" clearable placeholder="全部状态" @change="loadRuns"><el-option label="排队中" value="queued" /><el-option label="运行中" value="running" /><el-option label="已完成" value="completed" /><el-option label="已中断" value="interrupted" /><el-option label="已失败" value="failed" /></el-select>
							<el-input v-model="runSceneFilter" clearable placeholder="按场景筛选，例如 portal.assistant" @keyup.enter="loadRuns" />
							<el-input v-model="runTraceFilter" clearable placeholder="按 trace_id 筛选" @keyup.enter="loadRuns" />
							<el-button type="primary" plain @click="loadRuns">筛选</el-button>
						</div>
						<el-empty v-if="!runs.length" description="暂无匹配的 Agent Runtime 运行" :image-size="72" />
						<el-table v-else :data="runs" border class="agent-center__executions" size="small" @row-click="openRunDetail">
							<el-table-column label="状态" width="130"><template #default="{ row }"><el-tag size="small" :type="executionStatusType(row.status)">{{ executionStatusLabel(row.status) }}{{ row.is_overdue ? ' · 超时' : row.is_stale ? ' · 待回收' : '' }}</el-tag></template></el-table-column>
							<el-table-column label="运行" min-width="250"><template #default="{ row }"><strong>{{ row.title || row.scene }}</strong><small>{{ row.run_id }}</small></template></el-table-column>
							<el-table-column label="所属用户" width="150"><template #default="{ row }">{{ row.owner?.name || '—' }}<small>{{ row.owner?.username || '' }}</small></template></el-table-column>
							<el-table-column label="路由 / 场景" min-width="220"><template #default="{ row }"><code>{{ row.route?.code || '—' }}</code><small>{{ row.scene }}</small></template></el-table-column>
							<el-table-column label="截止时间" width="180"><template #default="{ row }">{{ formatTime(row.deadline_at) }}</template></el-table-column>
							<el-table-column label="最近心跳" width="180"><template #default="{ row }">{{ formatTime(row.last_heartbeat_at) }}</template></el-table-column>
							<el-table-column label="错误" min-width="190"><template #default="{ row }"><span v-if="row.error_code || row.termination_reason" class="agent-center__execution-error">{{ row.error_code || row.termination_reason }}</span><span v-else>—</span></template></el-table-column>
							<el-table-column label="操作" width="100" fixed="right"><template #default="{ row }"><el-button v-if="row.status === 'queued' || row.status === 'running'" link type="danger" @click="cancelRunAsAdmin(row)">中断</el-button><span v-else>—</span></template></el-table-column>
						</el-table>
					</el-tab-pane>

					<el-tab-pane label="链路审计" name="traceAudit">
						<div class="agent-center__tabbar">
							<div><h2>统一链路审计</h2><span>按 trace_id 聚合一次助手运行中的 Agent、流程动作、MCP 和子系统 API 调用</span></div>
							<el-button plain :loading="traceAuditLoading" :disabled="!traceAuditId.trim()" @click="loadTraceAudit">查询链路</el-button>
						</div>
						<div class="agent-center__run-filters">
							<el-input v-model="traceAuditId" clearable class="agent-center__trace-input" placeholder="粘贴 trace_id，例如 8ef567c6158f4b67a5a8efdd7c3c7c0d" @keyup.enter="loadTraceAudit" />
							<el-button type="primary" plain :disabled="!traceAuditId.trim()" @click="loadTraceAudit">查询</el-button>
						</div>
						<el-alert v-if="traceAudit" type="info" :closable="false" show-icon>
							<template #title>链路 {{ traceAudit.trace_id }} · 共 {{ traceAudit.summary.total }} 条记录</template>
							<template #default>Agent {{ traceAudit.sources.runs }} · 流程动作 {{ traceAudit.sources.actions }} · MCP {{ traceAudit.sources.mcp }} · 子系统 API {{ traceAudit.sources.subsystem }}</template>
						</el-alert>
						<el-empty v-if="!traceAuditLoading && traceAudit && !traceAudit.items.length" description="没有找到对应链路记录" :image-size="72" />
						<el-skeleton v-if="traceAuditLoading" :rows="5" animated />
						<el-timeline v-else-if="traceAudit?.items.length" class="agent-center__run-events">
							<el-timeline-item v-for="item in traceAudit.items" :key="`${item.kind}-${item.id}`" :timestamp="formatTime(item.timestamp)" placement="top" :type="traceAuditItemType(item.status)">
								<div class="agent-center__run-event-title"><span><el-tag size="small" effect="plain">{{ traceAuditKindLabel(item.kind) }}</el-tag> <code>{{ item.label }}</code></span><el-tag size="small" :type="executionStatusType(item.status)">{{ executionStatusLabel(item.status) }}</el-tag></div>
								<div class="agent-center__meta"><span v-if="item.run_id">run_id：<code>{{ item.run_id }}</code></span><span v-if="item.request_id">request_id：<code>{{ item.request_id }}</code></span></div>
								<pre v-if="Object.keys(item.detail || {}).length">{{ prettyJson(item.detail) }}</pre>
							</el-timeline-item>
						</el-timeline>
						<el-empty v-else-if="!traceAudit" description="输入 trace_id 后查看完整调用链" :image-size="72" />
					</el-tab-pane>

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
							<div class="agent-center__actions">
								<el-button plain :loading="bulkProbing" :disabled="!servers.length" @click="probeAllServers">批量健康探测</el-button>
								<el-button type="primary" plain @click="openServerDialog">登记 MCP</el-button>
							</div>
						</div>
						<el-alert v-if="lastBulkProbe" class="agent-center__bulk-probe" :type="lastBulkProbe.failed ? 'warning' : 'success'" :closable="false" show-icon>
							<template #title>最近批量探测：{{ lastBulkProbe.healthy }}/{{ lastBulkProbe.total }} 个服务正常</template>
							<template #default>{{ lastBulkProbe.failed ? `异常 ${lastBulkProbe.failed} 个，请查看服务卡片中的健康状态。` : '已完成 initialize 与 tools/list，未调用业务工具。' }}</template>
						</el-alert>
						<el-empty v-if="!servers.length" description="还没有登记 MCP 服务" :image-size="72" />
						<div v-else class="agent-center__grid">
							<article v-for="server in servers" :key="server.id" class="agent-center__item">
								<div class="agent-center__item-head">
									<div><h3>{{ server.name }}</h3><code>{{ server.server_code }}</code></div>
									<el-tag :type="statusType(server.status)" size="small">{{ statusLabel(server.status) }}</el-tag>
								</div>
								<p>{{ server.endpoint_host }} · {{ server.transport }} · {{ server.auth_mode }}</p>
								<div class="agent-center__meta"><span>工具 {{ server.tool_count }} 个</span><span>健康：{{ healthLabel(server.health_status) }}</span><span>{{ server.owner_department || '责任部门待登记' }}</span><el-tag v-if="server.circuit?.state === 'open'" size="small" type="danger">熔断中 · {{ server.circuit.retry_after_seconds }} 秒</el-tag></div>
								<div class="agent-center__tool-tags"><el-tag v-for="tool in server.tools" :key="tool.id" size="small" :type="riskType(tool.risk_level)">{{ tool.name }}</el-tag></div>
								<div class="agent-center__server-footer"><span>探测会执行 initialize 与 tools/list，不会调用业务工具</span><el-button link type="primary" :loading="probingServerId === server.id" @click="probeServer(server)">探测并同步工具</el-button></div>
							</article>
						</div>
					</el-tab-pane>

					<el-tab-pane label="工具目录" name="tools">
						<div class="agent-center__tabbar"><div><h2>工具目录</h2><span>工具风险是 Agent 路由和人工确认的前置条件</span></div></div>
						<el-empty v-if="!tools.length" description="还没有登记 MCP 工具" :image-size="72" />
						<div v-else class="agent-center__tools">
							<div v-for="tool in tools" :key="tool.id" class="agent-center__tool-row">
								<div class="agent-center__tool-main"><strong>{{ tool.name }}</strong><code>{{ tool.tool_code }}</code><p>{{ tool.description || '暂无工具说明' }}</p><div class="agent-center__tool-sync"><el-tag v-if="tool.remote_annotations?.readOnlyHint" size="small" type="success" effect="plain">远端只读声明</el-tag><el-tag v-if="tool.remote_annotations?.destructiveHint" size="small" type="danger" effect="plain">远端破坏性声明</el-tag><span v-if="tool.last_synced_at">最近同步：{{ formatTime(tool.last_synced_at) }}</span><span v-else>尚未完成远端同步</span></div></div>
								<div class="agent-center__tool-actions"><el-tag :type="riskType(tool.risk_level)" size="small">{{ riskLabel(tool.risk_level) }}</el-tag><el-tag :type="tool.status === 'enabled' ? 'success' : 'info'" size="small" effect="plain">{{ tool.status === 'enabled' ? '已启用' : '已停用' }}</el-tag><el-tag :type="tool.allow_agent ? 'success' : 'warning'" size="small" effect="plain">{{ tool.allow_agent ? 'Agent 可调用' : 'Agent 已禁止' }}</el-tag><el-button v-if="tool.risk_level === 'readonly' && tool.status === 'enabled'" link type="success" @click="openToolInvokeDialog(tool)">试调用</el-button><el-button link type="primary" @click="openToolPolicyDialog(tool)">编辑策略</el-button></div>
							</div>
						</div>
					</el-tab-pane>

					<el-tab-pane label="MCP 调用审计" name="mcpInvocations">
						<div class="agent-center__tabbar">
							<div><h2>MCP 调用审计</h2><span>记录 Agent、流程动作和管理员验证的脱敏调用，帮助定位拒绝、超时与上游异常</span></div>
							<el-button plain :loading="mcpInvocationsLoading" @click="loadMcpInvocations">刷新审计</el-button>
						</div>
						<div class="agent-center__audit-filters">
							<el-select v-model="mcpStatusFilter" clearable placeholder="全部状态" @change="loadMcpInvocations">
								<el-option label="执行中" value="running" /><el-option label="已完成" value="completed" /><el-option label="已失败" value="failed" /><el-option label="已拒绝" value="denied" /><el-option label="已超时" value="timeout" />
							</el-select>
							<el-select v-model="mcpSourceFilter" clearable placeholder="全部来源" @change="loadMcpInvocations">
								<el-option label="管理员验证" value="admin_invoke" /><el-option label="Agent Runtime" value="agent_runtime" /><el-option label="流程动作" value="process_action" />
							</el-select>
							<span class="agent-center__audit-count">当前显示 {{ mcpInvocations.length }} 条</span>
						</div>
						<el-empty v-if="!mcpInvocations.length" description="暂无 MCP 调用记录" :image-size="72" />
						<el-table v-else :data="mcpInvocations" border class="agent-center__executions" size="small">
							<el-table-column label="工具" min-width="220"><template #default="{ row }"><strong>{{ row.tool_name }}</strong><small>{{ row.server_code }} / {{ row.tool_code }}</small></template></el-table-column>
							<el-table-column label="状态" width="100"><template #default="{ row }"><el-tag size="small" :type="mcpInvocationStatusType(row.status)">{{ mcpInvocationStatusLabel(row.status) }}</el-tag></template></el-table-column>
							<el-table-column label="来源" width="130"><template #default="{ row }">{{ mcpInvocationSourceLabel(row.source) }}</template></el-table-column>
							<el-table-column label="链路" min-width="180"><template #default="{ row }"><code v-if="row.trace_id" class="agent-center__trace-link" :title="row.trace_id" @click.stop="openTraceAudit(row.trace_id)">{{ row.trace_id }}</code><span v-else>—</span></template></el-table-column>
							<el-table-column label="调用人" width="120"><template #default="{ row }">{{ row.actor_name }}</template></el-table-column>
							<el-table-column label="耗时" width="90"><template #default="{ row }">{{ row.duration_ms == null ? '—' : `${row.duration_ms} ms` }}</template></el-table-column>
							<el-table-column label="错误" min-width="190"><template #default="{ row }"><span v-if="row.error_message" class="agent-center__execution-error">{{ row.error_code }} · {{ row.error_message }}</span><code v-else>{{ compactJson(row.result) }}</code></template></el-table-column>
							<el-table-column label="开始时间" width="170"><template #default="{ row }">{{ formatTime(row.started_at) }}</template></el-table-column>
						</el-table>
					</el-tab-pane>

					<el-tab-pane label="子系统 API 审计" name="subsystemInvocations">
						<div class="agent-center__tabbar">
							<div><h2>子系统 API 调用审计</h2><span>查看已审核只读 API 的调用状态、目标系统和脱敏结果摘要</span></div>
							<el-button plain :loading="subsystemInvocationsLoading" @click="loadSubsystemInvocations">刷新审计</el-button>
						</div>
						<div class="agent-center__audit-filters">
							<el-select v-model="subsystemStatusFilter" clearable placeholder="全部状态" @change="loadSubsystemInvocations">
								<el-option label="执行中" value="running" /><el-option label="已完成" value="completed" /><el-option label="已失败" value="failed" /><el-option label="已超时" value="timeout" />
							</el-select>
							<el-input v-model="subsystemCapabilityFilter" clearable placeholder="按能力编码筛选" @keyup.enter="loadSubsystemInvocations" />
							<span class="agent-center__audit-count">当前显示 {{ subsystemInvocations.length }} 条</span>
						</div>
						<el-empty v-if="!subsystemInvocations.length" description="暂无子系统 API 调用记录" :image-size="72" />
						<el-table v-else :data="subsystemInvocations" border class="agent-center__executions" size="small" @row-click="openSubsystemInvocationDetail">
							<el-table-column label="能力 / 系统" min-width="250"><template #default="{ row }"><strong>{{ row.capability_name }}</strong><small>{{ row.system_code || row.app_name }} / {{ row.capability_code }}</small></template></el-table-column>
							<el-table-column label="状态" width="100"><template #default="{ row }"><el-tag size="small" :type="subsystemInvocationStatusType(row.status)">{{ subsystemInvocationStatusLabel(row.status) }}</el-tag></template></el-table-column>
							<el-table-column label="来源 / 调用人" width="160"><template #default="{ row }"><div>{{ subsystemInvocationSourceLabel(row.source) }}</div><small>{{ row.actor_name || '系统调用' }}</small></template></el-table-column>
							<el-table-column label="链路" min-width="180"><template #default="{ row }"><code v-if="row.trace_id" class="agent-center__trace-link" :title="row.trace_id" @click.stop="openTraceAudit(row.trace_id)">{{ row.trace_id }}</code><span v-else>—</span></template></el-table-column>
							<el-table-column label="HTTP / 耗时" width="120"><template #default="{ row }">{{ row.result?.status_code || '—' }} / {{ row.duration_ms == null ? '—' : `${row.duration_ms} ms` }}</template></el-table-column>
							<el-table-column label="结果 / 错误" min-width="220"><template #default="{ row }"><span v-if="row.error_message" class="agent-center__execution-error">{{ row.error_code }} · {{ row.error_message }}</span><code v-else>{{ compactJson(row.result) }}</code></template></el-table-column>
							<el-table-column label="开始时间" width="170"><template #default="{ row }">{{ formatTime(row.started_at || row.create_datetime) }}</template></el-table-column>
							<el-table-column label="操作" width="90" fixed="right"><template #default="{ row }"><el-button link type="primary" @click.stop="openSubsystemInvocationDetail(row)">详情</el-button></template></el-table-column>
						</el-table>
					</el-tab-pane>

					<el-tab-pane label="流程动作" name="actions">
						<div class="agent-center__tabbar">
							<div><h2>流程动作与授权</h2><span>把子系统、子流程和可执行动作登记成统一策略单元</span></div>
							<el-button type="success" plain @click="openActionDialog">登记流程动作</el-button>
						</div>
						<el-empty v-if="!actions.length" description="还没有登记流程动作" :image-size="72" />
						<div v-else class="agent-center__grant-management">
							<div class="agent-center__grant-overview">
								<div><span>生效中</span><strong>{{ grantOverview.enabled }}</strong></div>
								<div><span>已过期</span><strong class="is-warning">{{ grantOverview.expired }}</strong></div>
								<div><span>已停用</span><strong class="is-muted">{{ grantOverview.disabled }}</strong></div>
								<div><span>无生效授权</span><strong class="is-danger">{{ grantOverview.ungrantedActions }}</strong></div>
							</div>
							<div class="agent-center__grant-filters">
								<el-input v-model="actionGrantSearch" clearable placeholder="搜索动作名称、标识或子系统" />
								<el-select v-model="actionGrantFilter" placeholder="授权状态">
									<el-option label="全部动作" value="all" /><el-option label="有生效授权" value="enabled" /><el-option label="含已过期授权" value="expired" /><el-option label="含已停用授权" value="disabled" /><el-option label="无生效授权" value="ungranted" />
								</el-select>
								<span>显示 {{ filteredActions.length }} / {{ actions.length }} 个动作</span>
							</div>
							<div class="agent-center__grant-bulkbar">
								<span>已选 {{ selectedGrantIds.length }} 条授权；批量启用不会修改原有有效期。</span>
								<div><el-button size="small" type="success" plain :disabled="!selectedGrantIds.length" :loading="saving" @click="bulkUpdateGrantStatus('enabled')">启用选中</el-button><el-button size="small" type="danger" plain :disabled="!selectedGrantIds.length" :loading="saving" @click="bulkUpdateGrantStatus('disabled')">停用选中</el-button></div>
							</div>
							<el-empty v-if="!filteredActions.length" description="没有匹配的流程动作或授权状态" :image-size="64" />
							<div v-else class="agent-center__grid">
							<article v-for="action in filteredActions" :key="action.id" class="agent-center__item">
								<div class="agent-center__item-head">
									<div><h3>{{ action.name }}</h3><code>{{ action.action_code }}</code></div>
									<el-tag :type="statusType(action.status)" size="small">{{ statusLabel(action.status) }}</el-tag>
								</div>
								<p>{{ action.description || '暂无动作说明' }}</p>
								<div class="agent-center__meta"><span>动作阶段：{{ actionKindLabel(action.action_kind) }}</span><span>子系统：{{ action.system_code }}</span><span>子流程：{{ action.flow_code || '未绑定' }}</span><span>路由：{{ action.route_code || '运行时默认' }}</span><span>授权 {{ action.grant_count }} 条</span></div>
								<div class="agent-center__tool-tags"><el-tag size="small" :type="riskType(action.risk_level)">{{ riskLabel(action.risk_level) }}</el-tag><el-tag size="small" type="info">{{ executorLabel(action.executor_type) }}</el-tag><el-tag v-if="action.agent_name" size="small" type="success">Agent：{{ action.agent_name }}</el-tag><el-tag v-if="action.mcp_tool_name" size="small" type="warning">MCP：{{ action.mcp_tool_name }}</el-tag><el-tag v-else-if="action.allow_agent" size="small" type="success">Agent 可调用</el-tag></div>
								<div class="agent-center__grant-tags">
									<div v-for="grant in action.grants" :key="grant.id" class="agent-center__grant-row">
										<el-checkbox :model-value="selectedGrantIds.includes(grant.id)" @click.stop @change="toggleGrantSelection(grant.id, $event)" />
										<el-tag size="small" effect="plain" :type="grantTagType(grant)">{{ grant.effect === 'allow' ? '允许' : '禁止' }} · {{ grant.subject_label }} {{ grant.subject_key }} · {{ grantStatusLabel(grant) }}</el-tag>
										<el-button link type="primary" size="small" @click.stop="openGrantEditDialog(action, grant)">编辑</el-button>
						<el-button link type="info" size="small" @click.stop="openGrantAuditDialog(grant)">审计</el-button>
										<el-button v-if="grant.status === 'enabled'" link type="danger" size="small" @click.stop="disableGrant(grant)">停用</el-button>
									</div>
									<span v-if="!action.grants?.length" class="agent-center__grant-empty">暂无授权</span>
								</div>
								<div class="agent-center__action-footer"><span>确认：{{ action.confirmation_policy?.phrase || '按策略确认' }}</span><div><el-button v-if="action.status === 'published' && action.is_enabled" link type="success" @click="openActionPreview(action)">动作预检</el-button><el-button link type="primary" @click="openGrantDialog(action)">添加授权</el-button></div></div>
							</article>
							</div>
						</div>
					</el-tab-pane>

					<el-tab-pane label="授权审计" name="grantAudits">
						<div class="agent-center__tabbar">
							<div><h2>流程动作授权审计</h2><span>统一查看授权新增、编辑、启用和停用记录</span></div>
							<el-button plain :loading="grantAuditHistoryLoading" @click="loadGrantAuditHistory">刷新审计</el-button>
						</div>
						<div class="agent-center__audit-filters">
							<el-select v-model="grantAuditEventFilter" clearable placeholder="全部事件" @change="loadGrantAuditHistory">
								<el-option label="新增" value="created" /><el-option label="编辑" value="updated" /><el-option label="启用" value="enabled" /><el-option label="停用" value="disabled" />
							</el-select>
							<el-select v-model="grantAuditActionFilter" clearable filterable placeholder="全部流程动作" @change="loadGrantAuditHistory">
								<el-option v-for="action in actions" :key="action.id" :label="action.name" :value="String(action.id)"><span>{{ action.name }}</span><code>{{ action.action_code }}</code></el-option>
							</el-select>
							<span class="agent-center__audit-count">当前显示 {{ grantAuditHistory.length }} 条</span>
						</div>
						<el-empty v-if="!grantAuditHistory.length" description="暂无授权变更记录" :image-size="72" />
						<el-table v-else :data="grantAuditHistory" border class="agent-center__executions" size="small">
							<el-table-column label="事件" width="90"><template #default="{ row }"><el-tag size="small" :type="grantAuditType(row.event)">{{ row.event_label }}</el-tag></template></el-table-column>
							<el-table-column label="流程动作" min-width="220"><template #default="{ row }"><strong>{{ row.action_name || row.snapshot?.action_name || '已删除动作' }}</strong><small>{{ row.action_code || row.snapshot?.action_code || '—' }}</small></template></el-table-column>
							<el-table-column label="授权主体" min-width="180"><template #default="{ row }">{{ row.snapshot?.subject_type || '—' }} · {{ row.snapshot?.subject_key || '—' }}<small>{{ row.snapshot?.effect === 'deny' ? '禁止' : '允许' }}</small></template></el-table-column>
							<el-table-column label="操作者" width="120"><template #default="{ row }">{{ row.actor_name }}</template></el-table-column>
							<el-table-column label="状态变化" width="130"><template #default="{ row }">{{ row.status_before || '—' }} → {{ row.status_after || '—' }}</template></el-table-column>
							<el-table-column label="时间" width="170"><template #default="{ row }">{{ formatTime(row.create_datetime) }}</template></el-table-column>
							<el-table-column label="操作" width="80" fixed="right"><template #default="{ row }"><el-button link type="primary" @click.stop="openGrantAuditHistoryDetail(row)">详情</el-button></template></el-table-column>
						</el-table>
					</el-tab-pane>

					<el-tab-pane label="执行记录" name="executions">
						<div class="agent-center__tabbar">
							<div><h2>动作执行记录</h2><span>查看模型或用户触发的流程动作，支持状态追踪、幂等核对和失败定位</span></div>
							<el-button plain :loading="executionsLoading" @click="loadExecutions">刷新记录</el-button>
						</div>
						<div class="agent-center__audit-filters">
							<el-select v-model="executionStatusFilter" clearable placeholder="全部状态" @change="loadExecutions">
								<el-option label="排队中" value="queued" /><el-option label="执行中" value="running" /><el-option label="已完成" value="completed" /><el-option label="已中断" value="interrupted" /><el-option label="已失败" value="failed" />
							</el-select>
							<el-select v-model="executionActionFilter" clearable filterable placeholder="全部动作" @change="loadExecutions">
								<el-option v-for="action in actions" :key="action.action_code" :label="action.name" :value="action.action_code"><span>{{ action.name }}</span><code>{{ action.action_code }}</code></el-option>
							</el-select>
							<span class="agent-center__audit-count">当前显示 {{ executions.length }} 条</span>
						</div>
						<el-empty v-if="!executions.length" description="暂无动作执行记录" :image-size="72" />
						<el-table v-else :data="executions" border class="agent-center__executions" size="small" @row-click="openExecutionDetail">
							<el-table-column label="动作" min-width="220">
								<template #default="{ row }"><strong>{{ row.action_code }}</strong><small>{{ row.execution_id }}</small></template>
							</el-table-column>
							<el-table-column label="状态" width="100"><template #default="{ row }"><el-tag size="small" :type="executionStatusType(row.status)">{{ executionStatusLabel(row.status) }}</el-tag></template></el-table-column>
							<el-table-column label="执行器" width="130"><template #default="{ row }">{{ executorLabel(row.executor_type) }}</template></el-table-column>
							<el-table-column label="风险" width="90"><template #default="{ row }"><el-tag size="small" :type="riskType(row.risk_level)">{{ riskLabel(row.risk_level) }}</el-tag></template></el-table-column>
							<el-table-column label="链路" min-width="180"><template #default="{ row }"><code v-if="row.trace_id" class="agent-center__trace-link" :title="row.trace_id" @click.stop="openTraceAudit(row.trace_id)">{{ row.trace_id }}</code><span v-else>—</span></template></el-table-column>
							<el-table-column label="幂等键" min-width="180"><template #default="{ row }"><code>{{ row.idempotency_key || '—' }}</code></template></el-table-column>
							<el-table-column label="结果" min-width="190"><template #default="{ row }"><span v-if="row.error_message" class="agent-center__execution-error">{{ row.error_message }}</span><code v-else>{{ compactJson(row.output) }}</code></template></el-table-column>
							<el-table-column label="完成时间" width="170"><template #default="{ row }">{{ formatTime(row.completed_at || row.started_at) }}</template></el-table-column>
							<el-table-column label="操作" width="130" fixed="right"><template #default="{ row }"><el-button link type="primary" @click.stop="openExecutionDetail(row)">详情</el-button><el-button v-if="row.status === 'failed'" link type="danger" :loading="retryingExecutionId === row.execution_id" @click.stop="retryExecution(row)">重试</el-button></template></el-table-column>
						</el-table>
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

		<el-dialog v-model="actionDialogVisible" title="登记流程动作" width="600px" destroy-on-close>
			<el-form ref="actionFormRef" :model="actionForm" :rules="actionRules" label-width="112px">
				<el-form-item label="动作标识" prop="action_code"><el-input v-model="actionForm.action_code" placeholder="例如 vehicle.request.submit" /></el-form-item>
				<el-form-item label="动作名称" prop="name"><el-input v-model="actionForm.name" /></el-form-item>
				<el-form-item label="业务场景" prop="scene"><el-input v-model="actionForm.scene" placeholder="例如 vehicle" /></el-form-item>
				<el-form-item label="子系统标识" prop="system_code"><el-input v-model="actionForm.system_code" placeholder="例如 vehicle" /></el-form-item>
				<el-form-item label="子流程标识"><el-input v-model="actionForm.flow_code" placeholder="例如 vehicle.request" /></el-form-item>
				<el-form-item label="动作阶段"><el-select v-model="actionForm.action_kind" class="agent-center__full"><el-option label="发起流程" value="start" /><el-option label="创建草稿" value="draft" /><el-option label="提交审批" value="submit" /><el-option label="审批通过" value="approve" /><el-option label="审批驳回" value="reject" /><el-option label="撤销流程" value="cancel" /><el-option label="查询" value="query" /></el-select></el-form-item>
				<el-form-item label="执行方式"><el-select v-model="actionForm.executor_type" class="agent-center__full"><el-option label="DMS 领域服务" value="domain_service" /><el-option label="DMS REST API" value="rest_api" /><el-option label="MCP 工具" value="mcp_tool" /><el-option label="Agent 路由" value="agent_route" /></el-select></el-form-item>
				<el-form-item label="执行适配器"><el-input v-model="actionForm.executor_ref" placeholder="例如 domain.module.service" /></el-form-item>
				<el-form-item label="路由标识"><el-input v-model="actionForm.route_code" placeholder="例如 vehicle.request.submit" /></el-form-item>
				<el-form-item label="路由版本"><el-input v-model="actionForm.route_version" placeholder="例如 1" /></el-form-item>
				<el-form-item label="绑定 Agent"><el-select v-model="actionForm.agent" clearable class="agent-center__full" placeholder="可选，绑定负责编排的 Agent"><el-option v-for="agent in agents" :key="agent.id" :label="`${agent.name} · ${agent.code}`" :value="agent.id" /></el-select></el-form-item>
				<el-form-item label="绑定 MCP 工具"><el-select v-model="actionForm.mcp_tool" clearable class="agent-center__full" placeholder="MCP 工具执行方式下必须选择"><el-option v-for="tool in tools" :key="tool.id" :label="`${tool.name} · ${tool.tool_code}`" :value="tool.id" /></el-select></el-form-item>
				<el-form-item label="风险等级"><el-select v-model="actionForm.risk_level" class="agent-center__full"><el-option label="只读" value="readonly" /><el-option label="需确认" value="confirm" /><el-option label="业务写入" value="write" /></el-select></el-form-item>
				<el-form-item label="确认口令"><el-input v-model="actionForm.confirmation_phrase" placeholder="例如 确认提交用车申请" /></el-form-item>
				<el-form-item label="输入 Schema"><el-input v-model="actionForm.input_schema_json" type="textarea" :rows="5" spellcheck="false" placeholder='例如 {"type":"object","required":["id"]}' /></el-form-item>
				<el-form-item label="输出 Schema"><el-input v-model="actionForm.output_schema_json" type="textarea" :rows="4" spellcheck="false" placeholder='例如 {"type":"object"}' /></el-form-item>
				<el-form-item label="状态"><el-select v-model="actionForm.status" class="agent-center__full"><el-option label="草稿" value="draft" /><el-option label="测试中" value="testing" /><el-option label="已发布" value="published" /></el-select></el-form-item>
				<el-form-item label="允许 Agent"><el-switch v-model="actionForm.allow_agent" /></el-form-item>
			</el-form>
			<template #footer><el-button @click="actionDialogVisible = false">取消</el-button><el-button type="success" :loading="saving" @click="submitAction">保存动作</el-button></template>
		</el-dialog>

		<el-dialog v-model="grantDialogVisible" :title="grantForm.id ? '编辑流程动作授权' : '添加流程动作授权'" width="480px" destroy-on-close>
			<el-form ref="grantFormRef" :model="grantForm" :rules="grantRules" label-width="100px">
				<el-form-item label="流程动作"><el-input v-model="grantForm.action_name" disabled /></el-form-item>
				<el-form-item label="授权主体"><el-select v-model="grantForm.subject_type" class="agent-center__full" :disabled="Boolean(grantForm.id)" @change="handleGrantSubjectTypeChange"><el-option label="所有登录用户" value="all" /><el-option label="用户" value="user" /><el-option label="角色" value="role" /><el-option label="部门" value="dept" /></el-select></el-form-item>
				<el-form-item v-if="grantForm.subject_type !== 'all'" label="主体标识" prop="subject_key">
					<el-select v-if="grantForm.subject_type === 'role'" v-model="grantForm.subject_key" class="agent-center__full" filterable :disabled="Boolean(grantForm.id)" placeholder="选择本地角色">
						<el-option v-for="role in localRoles" :key="role.key" :label="`${role.name} · ${role.key}`" :value="role.key" />
					</el-select>
					<el-tree-select v-else-if="grantForm.subject_type === 'dept'" v-model="grantForm.subject_key" class="agent-center__full" :data="localDepts" node-key="id" filterable check-strictly :disabled="Boolean(grantForm.id)" :props="{ label: 'name', value: 'id', children: 'children' }" placeholder="选择本地部门" @change="handleGrantDeptChange" />
					<el-input v-else v-model="grantForm.subject_key" :disabled="Boolean(grantForm.id)" placeholder="填写用户 ID" />
				</el-form-item>
				<el-alert v-if="grantForm.subject_type === 'dept'" class="agent-center__grant-hint" type="info" :closable="false" show-icon title="部门授权包含下级部门" description="授权给父部门后，子部门用户也会命中；拒绝规则仍然优先。" />
				<el-form-item label="授权效果"><el-select v-model="grantForm.effect" class="agent-center__full" :disabled="Boolean(grantForm.id)"><el-option label="允许" value="allow" /><el-option label="禁止" value="deny" /></el-select></el-form-item>
				<el-form-item v-if="grantForm.id" label="状态"><el-select v-model="grantForm.status" class="agent-center__full"><el-option label="生效中" value="enabled" /><el-option label="已停用" value="disabled" /></el-select></el-form-item>
				<el-form-item label="有效期"><el-date-picker v-model="grantForm.expires_at" class="agent-center__full" type="datetime" value-format="YYYY-MM-DD HH:mm:ss" format="YYYY-MM-DD HH:mm:ss" clearable placeholder="不设置则长期有效" /></el-form-item>
				<el-form-item label="说明"><el-input v-model="grantForm.description" type="textarea" :rows="2" /></el-form-item>
			</el-form>
			<template #footer><el-button @click="grantDialogVisible = false">取消</el-button><el-button type="primary" :loading="saving" @click="submitGrant">{{ grantForm.id ? '保存修改' : '保存授权' }}</el-button></template>
		</el-dialog>

		<el-dialog v-model="grantAuditDialogVisible" title="流程动作授权审计" width="760px" destroy-on-close>
			<el-alert v-if="grantAuditGrant" type="info" :closable="false" show-icon>
				{{ grantAuditGrant.subject_label }} {{ grantAuditGrant.subject_key }} · {{ grantAuditGrant.effect === 'allow' ? '允许' : '禁止' }}
			</el-alert>
			<el-skeleton v-if="grantAuditLoading" :rows="4" animated />
			<el-empty v-else-if="!grantAudits.length" description="暂无授权变更记录" :image-size="64" />
			<el-timeline v-else class="agent-center__grant-audit-timeline">
				<el-timeline-item v-for="audit in grantAudits" :key="audit.id" :timestamp="formatTime(audit.create_datetime)" :type="grantAuditType(audit.event)" placement="top">
					<div class="agent-center__grant-audit-head"><strong>{{ audit.event_label }}</strong><span>{{ audit.actor_name }}</span></div>
					<div class="agent-center__grant-audit-status">{{ audit.status_before || '—' }} → {{ audit.status_after || '—' }}</div>
					<pre v-if="Object.keys(audit.changes || {}).length">{{ prettyJson(audit.changes) }}</pre>
				</el-timeline-item>
			</el-timeline>
			<template #footer><el-button @click="grantAuditDialogVisible = false">关闭</el-button></template>
		</el-dialog>

		<el-dialog v-model="toolPolicyDialogVisible" title="编辑 MCP 工具策略" width="520px" destroy-on-close>
			<template v-if="toolPolicyForm.tool_id">
				<el-alert type="info" :closable="false" show-icon>
					<template #title>工具权限由服务状态、工具状态和风险等级共同决定</template>
					<template #default>只读工具可以在登录用户权限范围内调用；“允许 Agent 调用”只控制模型是否可以使用该工具，不会扩大 RAGFlow Token 或用户本身的数据范围。需确认或业务写入工具必须绑定流程动作，并通过授权和确认链路执行。</template>
				</el-alert>
				<el-form class="agent-center__tool-policy-form" label-width="96px">
					<el-form-item label="工具名称"><el-input :model-value="toolPolicyForm.tool_name" disabled /></el-form-item>
					<el-form-item label="工具标识"><el-input :model-value="toolPolicyForm.tool_code" disabled /></el-form-item>
					<el-form-item label="风险等级"><el-select v-model="toolPolicyForm.risk_level" class="agent-center__full"><el-option label="只读 · 可直接查询" value="readonly" /><el-option label="需确认 · 需人工确认" value="confirm" /><el-option label="业务写入 · 必须绑定动作" value="write" /></el-select></el-form-item>
					<el-form-item label="工具状态"><el-select v-model="toolPolicyForm.status" class="agent-center__full"><el-option label="已启用" value="enabled" /><el-option label="已停用" value="disabled" /></el-select></el-form-item>
					<el-form-item label="允许 Agent"><el-switch v-model="toolPolicyForm.allow_agent" active-text="允许模型调用" inactive-text="仅管理员验证" /></el-form-item>
				</el-form>
			</template>
			<template #footer><el-button @click="toolPolicyDialogVisible = false">取消</el-button><el-button type="primary" :loading="toolPolicySaving" @click="submitToolPolicy">保存策略</el-button></template>
		</el-dialog>

		<el-dialog v-model="toolInvokeDialogVisible" :title="`试调用只读 MCP · ${toolInvokeTool?.name || ''}`" width="760px" destroy-on-close>
			<template v-if="toolInvokeTool">
				<el-alert type="warning" :closable="false" show-icon>
					<template #title>只读验证入口</template>
					<template #default>本入口只允许调用已启用且标记为“只读”的 MCP 工具。参数会先经过服务端 Schema 校验，调用结果和错误会进入 MCP 调用审计。</template>
				</el-alert>
				<div class="agent-center__invoke-grid">
					<div><h4>输入参数 JSON</h4><el-input v-model="toolInvokeArguments" type="textarea" :rows="10" spellcheck="false" /></div>
					<div><h4>已登记输入结构</h4><pre>{{ prettyJson(toolInvokeTool.input_schema || {}) }}</pre></div>
				</div>
				<div v-if="toolInvokeResult" class="agent-center__invoke-result"><h4>最近一次结果</h4><pre>{{ prettyJson(toolInvokeResult) }}</pre></div>
			</template>
			<template #footer><el-button @click="toolInvokeDialogVisible = false">关闭</el-button><el-button type="success" :loading="toolInvokeLoading" @click="submitToolInvoke">执行只读验证</el-button></template>
		</el-dialog>

		<el-dialog v-model="actionPreviewDialogVisible" title="流程动作预检" width="820px" destroy-on-close>
			<template v-if="actionPreviewAction">
				<el-alert title="只做本地预检，不会调用远程接口或写入业务数据" description="预检会重新检查当前登录用户的动作授权、输入 Schema 和适配器配置，并展示确认策略；远程 REST、MCP 和领域服务均不会被执行。" type="info" :closable="false" show-icon />
				<el-descriptions :column="2" border size="small" class="agent-center__preview-meta">
					<el-descriptions-item label="动作"><strong>{{ actionPreviewAction.name }}</strong></el-descriptions-item>
					<el-descriptions-item label="风险"><el-tag size="small" :type="riskType(actionPreviewAction.risk_level)">{{ riskLabel(actionPreviewAction.risk_level) }}</el-tag></el-descriptions-item>
					<el-descriptions-item label="动作编码"><code>{{ actionPreviewAction.action_code }}</code></el-descriptions-item>
					<el-descriptions-item label="执行方式">{{ executorLabel(actionPreviewAction.executor_type) }}</el-descriptions-item>
					<el-descriptions-item label="确认策略" :span="2">{{ actionPreviewAction.confirmation_policy?.phrase || '只读动作无需确认，其他动作按 Runtime 策略确认' }}</el-descriptions-item>
				</el-descriptions>
				<el-row :gutter="16" class="agent-center__preview-grid">
					<el-col :span="14"><h4>预检输入 JSON</h4><el-input v-model="actionPreviewInputText" type="textarea" :rows="12" spellcheck="false" /></el-col>
					<el-col :span="10"><h4>登记的输入结构</h4><pre>{{ prettyJson(actionPreviewAction.input_schema || {}) }}</pre></el-col>
				</el-row>
				<div v-if="actionPreviewResult" class="agent-center__preview-result"><h4>预检结果</h4><pre>{{ prettyJson(actionPreviewResult) }}</pre></div>
			</template>
			<template #footer><el-button @click="actionPreviewDialogVisible = false">关闭</el-button><el-button type="success" :loading="actionPreviewLoading" @click="submitActionPreview">执行预检</el-button></template>
		</el-dialog>

		<el-dialog v-model="executionDialogVisible" title="动作执行详情" width="720px" destroy-on-close>
			<template v-if="executionDetail">
				<el-descriptions :column="2" border size="small">
					<el-descriptions-item label="动作标识"><code>{{ executionDetail.action_code }}</code></el-descriptions-item>
					<el-descriptions-item label="执行状态"><el-tag size="small" :type="executionStatusType(executionDetail.status)">{{ executionStatusLabel(executionDetail.status) }}</el-tag></el-descriptions-item>
					<el-descriptions-item label="执行器">{{ executorLabel(executionDetail.executor_type) }}</el-descriptions-item>
					<el-descriptions-item label="风险等级">{{ riskLabel(executionDetail.risk_level) }}</el-descriptions-item>
					<el-descriptions-item label="执行编号" :span="2"><code>{{ executionDetail.execution_id }}</code></el-descriptions-item>
					<el-descriptions-item label="链路追踪" :span="2"><code>{{ executionDetail.trace_id || '—' }}</code></el-descriptions-item>
					<el-descriptions-item label="幂等键" :span="2"><code>{{ executionDetail.idempotency_key || '—' }}</code></el-descriptions-item>
				</el-descriptions>
				<div class="agent-center__execution-detail-grid">
					<div><h4>输入参数</h4><pre>{{ prettyJson(executionDetail.input) }}</pre></div>
					<div><h4>输出结果</h4><pre>{{ prettyJson(executionDetail.output) }}</pre></div>
				</div>
				<el-alert v-if="executionDetail.error_message" :title="executionDetail.error_message" :description="executionDetail.error_code" type="error" show-icon :closable="false" />
			</template>
			<template #footer><el-button @click="executionDialogVisible = false">关闭</el-button><el-button v-if="executionDetail?.status === 'failed'" type="danger" :loading="retryingExecutionId === executionDetail.execution_id" @click="retryExecution(executionDetail)">使用新幂等键重试</el-button></template>
		</el-dialog>

		<el-dialog v-model="subsystemInvocationDialogVisible" title="子系统 API 调用详情" width="780px" destroy-on-close>
			<template v-if="subsystemInvocationDetail">
				<el-descriptions :column="2" border size="small">
					<el-descriptions-item label="能力"><strong>{{ subsystemInvocationDetail.capability_name }}</strong></el-descriptions-item>
					<el-descriptions-item label="状态"><el-tag size="small" :type="subsystemInvocationStatusType(subsystemInvocationDetail.status)">{{ subsystemInvocationStatusLabel(subsystemInvocationDetail.status) }}</el-tag></el-descriptions-item>
					<el-descriptions-item label="能力编码"><code>{{ subsystemInvocationDetail.capability_code }}</code></el-descriptions-item>
					<el-descriptions-item label="目标系统">{{ subsystemInvocationDetail.app_name }}（{{ subsystemInvocationDetail.system_code || '未登记编码' }}）</el-descriptions-item>
					<el-descriptions-item label="调用标识" :span="2"><code>{{ subsystemInvocationDetail.invocation_id }}</code></el-descriptions-item>
					<el-descriptions-item label="Agent 运行标识" :span="2"><code>{{ subsystemInvocationDetail.run_id || '—' }}</code></el-descriptions-item>
					<el-descriptions-item label="HTTP 状态">{{ subsystemInvocationDetail.result?.status_code || '—' }}</el-descriptions-item>
					<el-descriptions-item label="耗时">{{ subsystemInvocationDetail.duration_ms == null ? '—' : `${subsystemInvocationDetail.duration_ms} ms` }}</el-descriptions-item>
				</el-descriptions>
				<el-alert v-if="subsystemInvocationDetail.error_message" class="agent-center__detail-alert" :title="subsystemInvocationDetail.error_message" :description="subsystemInvocationDetail.error_code" type="error" show-icon :closable="false" />
				<div class="agent-center__execution-detail-grid">
					<div><h4>脱敏输入</h4><pre>{{ prettyJson(subsystemInvocationDetail.arguments) }}</pre></div>
					<div><h4>结果摘要</h4><pre>{{ prettyJson(subsystemInvocationDetail.result) }}</pre></div>
				</div>
			</template>
			<template #footer><el-button @click="subsystemInvocationDialogVisible = false">关闭</el-button></template>
		</el-dialog>

		<el-dialog v-model="runDialogVisible" title="Agent Runtime 运行详情" width="820px" destroy-on-close>
			<template v-if="runDetail">
				<el-descriptions :column="3" border size="small">
					<el-descriptions-item label="运行标题" :span="2">{{ runDetail.title || runDetail.scene }}</el-descriptions-item>
					<el-descriptions-item label="状态"><el-tag size="small" :type="executionStatusType(runDetail.status)">{{ executionStatusLabel(runDetail.status) }}</el-tag></el-descriptions-item>
					<el-descriptions-item label="运行编号"><code>{{ runDetail.run_id }}</code></el-descriptions-item>
					<el-descriptions-item label="链路追踪"><code>{{ runDetail.trace_id || '—' }}</code></el-descriptions-item>
					<el-descriptions-item label="所属用户">{{ runDetail.owner?.name || '—' }}</el-descriptions-item>
					<el-descriptions-item label="场景">{{ runDetail.scene }}</el-descriptions-item>
					<el-descriptions-item label="路由"><code>{{ runDetail.route?.code || '—' }}</code></el-descriptions-item>
					<el-descriptions-item label="错误码" :span="3">{{ runDetail.error_code || runDetail.termination_reason || '—' }}</el-descriptions-item>
				</el-descriptions>
				<div class="agent-center__run-events-head"><h3>事件链</h3><el-tag size="small" effect="plain">{{ runEvents.length }} 条</el-tag></div>
				<el-skeleton v-if="runEventsLoading" :rows="5" animated />
				<el-empty v-else-if="!runEvents.length" description="暂无事件" :image-size="56" />
				<el-timeline v-else class="agent-center__run-events">
					<el-timeline-item v-for="event in runEvents" :key="event.event_id" :timestamp="formatTime(event.occurred_at)" placement="top">
						<div class="agent-center__run-event-title"><code>#{{ event.seq }} · {{ event.event_type }}</code><el-tag size="small" effect="plain">{{ executionStatusLabel(event.status) }}</el-tag></div>
						<pre>{{ prettyJson(event.payload) }}</pre>
					</el-timeline-item>
				</el-timeline>
			</template>
			<template #footer><el-button @click="runDialogVisible = false">关闭</el-button></template>
		</el-dialog>
	</div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue';
import { ElMessage, ElMessageBox, type FormInstance, type FormRules } from 'element-plus';
import { Refresh } from '@element-plus/icons-vue';
import { createAgentDefinition, createMcpServer, createProcessAction, createProcessActionGrant, disableProcessActionGrant, getAgentRegistryCatalog, getControlPlaneStatus, getMcpInvocations, getProcessActionAuthorizationOptions, getProcessActionGrantAudits, getSubsystemApiInvocations, invokeReadonlyMcpTool, probeAllMcpServers, probeMcpServer, updateMcpTool, updateProcessActionGrant, type AgentDefinition, type ControlPlaneStatus, type McpInvocation, type McpServer, type McpTool, type ProcessAction, type ProcessActionGrant, type ProcessActionGrantAudit, type SubsystemApiInvocation } from '/@/api/agentRegistry';
import { cancelAgentRunAsAdmin, executeAgentAction, executeAgentRuntimeRecovery, getAgentActionExecutions, getAgentRunEventsAsAdmin, getAgentRunMonitor, getAgentTraceAudit, getAssistantRouteCatalog, getAgentRuntimeDiagnostics, getAgentRuntimeRecovery, getOllamaProbe, retryAgentActionExecution, testOllamaToolCall, type AgentActionExecution, type AgentRun, type AgentRunEvent, type AgentTraceAudit, type AssistantRoute, type AgentRuntimeDiagnostics, type AgentRuntimeRecovery, type AgentRuntimeRecoveryPreview, type OllamaProbe } from '/@/api/agentRuntime';

const loading = ref(false);
const saving = ref(false);
const errorMessage = ref('');
const optionalEndpointWarning = ref('');
const optionalEndpointWarnings = reactive<Record<string, string>>({});
const diagnosticsLoading = ref(false);
const diagnosticsWarning = ref('');
const diagnostics = reactive<AgentRuntimeDiagnostics>({ status: 'unknown', checked_at: '', checks: [], summary: {}, policy: { remote_probe_on_load: false, write_actions_in_diagnostics: false } });
const recoveryLoading = ref(false);
const recoveryExecuting = ref(false);
const recoveryLoaded = ref(false);
const recoveryWarning = ref('');
const recovery = reactive<AgentRuntimeRecovery>({ preview: { checked_at: '', thresholds: { agent_runtime_stale_seconds: 0, invocation_stale_seconds: 0 }, candidates: { agent_runs: 0, mcp_invocations: 0, subsystem_api_invocations: 0 }, total: 0 }, audits: [], policy: { requires_confirmation: true, confirmation_phrase: '确认回收', remote_probe: false } });
const controlPlaneLoading = ref(false);
const controlPlane = reactive<ControlPlaneStatus>({ status: 'unconfigured', strict: true, baseline: { available: false }, current: { generated_at: '', counts: {}, missing_tables: [] }, comparison: null, sync_plan: { schema_version: '1.0', mode: 'dry_run', write_enabled: false, requires_admin_confirmation: true, operations: [] } });
const ollamaLoading = ref(false);
const ollamaTestLoading = ref(false);
const probingServerId = ref<number | null>(null);
const bulkProbing = ref(false);
const lastBulkProbe = ref<{ total: number; healthy: number; failed: number } | null>(null);
const ollamaProbe = reactive<OllamaProbe>({ provider: 'ollama', enabled: false, base_url: '', status: 'unavailable' });
const ollamaToolCall = ref<Record<string, any> | null>(null);
const activeTab = ref('agents');
const agents = ref<AgentDefinition[]>([]);
const localRoles = ref<any[]>([]);
const localDepts = ref<any[]>([]);
const authorizationOptionsLoaded = ref(false);
const assistantRoutes = ref<AssistantRoute[]>([]);
const routesLoading = ref(false);
const servers = ref<McpServer[]>([]);
const tools = ref<McpTool[]>([]);
const actions = ref<ProcessAction[]>([]);
const actionGrantSearch = ref('');
const actionGrantFilter = ref('all');
const selectedGrantIds = ref<number[]>([]);
const executions = ref<AgentActionExecution[]>([]);
const runs = ref<AgentRun[]>([]);
const mcpInvocations = ref<McpInvocation[]>([]);
const subsystemInvocations = ref<SubsystemApiInvocation[]>([]);
const executionsLoading = ref(false);
const executionStatusFilter = ref('');
const executionActionFilter = ref('');
const runsLoading = ref(false);
const runStatusFilter = ref('');
const runSceneFilter = ref('');
const runTraceFilter = ref('');
const runSummary = reactive({ total: 0, active: 0, failed: 0, overdue: 0, stale: 0, stale_seconds: 0, by_status: {} as Record<string, number> });
const recoveryPreview = computed<AgentRuntimeRecoveryPreview>(() => recovery.preview);
const runDetail = ref<AgentRun | null>(null);
const runEvents = ref<AgentRunEvent[]>([]);
const runEventsLoading = ref(false);
const runDialogVisible = ref(false);
const lastRunRefreshAt = ref<string | null>(null);
const mcpInvocationsLoading = ref(false);
const mcpStatusFilter = ref('');
const mcpSourceFilter = ref('');
const subsystemInvocationsLoading = ref(false);
const subsystemStatusFilter = ref('');
const subsystemCapabilityFilter = ref('');
const executionDetail = ref<AgentActionExecution | null>(null);
const executionDialogVisible = ref(false);
const retryingExecutionId = ref('');
const subsystemInvocationDetail = ref<SubsystemApiInvocation | null>(null);
const subsystemInvocationDialogVisible = ref(false);
const traceAuditId = ref('');
const traceAuditLoading = ref(false);
const traceAudit = ref<AgentTraceAudit | null>(null);
const summary = reactive({ agents: 0, published_agents: 0, mcp_servers: 0, enabled_tools: 0, process_actions: 0, published_actions: 0, running_runs: 0 });
const subsystemApiSummary = reactive({ registered: 0, runtime_ready: 0, invocations_total: 0, invocations_running: 0, invocations_failed: 0 });
const catalogPolicy = reactive<Record<string, any>>({ health_summary: {} });
const agentDialogVisible = ref(false);
const serverDialogVisible = ref(false);
const actionDialogVisible = ref(false);
const grantDialogVisible = ref(false);
const grantAuditDialogVisible = ref(false);
const grantAuditLoading = ref(false);
const grantAuditGrant = ref<ProcessActionGrant | null>(null);
const grantAudits = ref<ProcessActionGrantAudit[]>([]);
const grantAuditHistoryLoading = ref(false);
const grantAuditHistory = ref<ProcessActionGrantAudit[]>([]);
const grantAuditEventFilter = ref('');
const grantAuditActionFilter = ref('');
const toolPolicyDialogVisible = ref(false);
const toolPolicySaving = ref(false);
const toolInvokeDialogVisible = ref(false);
const toolInvokeLoading = ref(false);
const toolInvokeResult = ref<Record<string, unknown> | null>(null);
const toolInvokeArguments = ref('{}');
const toolInvokeTool = ref<McpTool | null>(null);
const actionPreviewAction = ref<ProcessAction | null>(null);
const actionPreviewDialogVisible = ref(false);
const actionPreviewLoading = ref(false);
const actionPreviewInputText = ref('{}');
const actionPreviewResult = ref<Record<string, unknown> | null>(null);
const agentFormRef = ref<FormInstance>();
const serverFormRef = ref<FormInstance>();
const actionFormRef = ref<FormInstance>();
const grantFormRef = ref<FormInstance>();
const agentForm = reactive<Record<string, any>>({ code: '', name: '', scene: '', route_code: '', provider: '', stream_protocol: 'sse', status: 'draft' });
const serverForm = reactive<Record<string, any>>({ server_code: '', name: '', transport: 'streamable_http', endpoint_url: '', auth_mode: 'none', status: 'draft' });
const actionForm = reactive<Record<string, any>>({ action_code: '', name: '', scene: '', system_code: '', flow_code: '', action_kind: 'submit', status: 'draft', risk_level: 'confirm', executor_type: 'domain_service', executor_ref: '', route_code: '', route_version: '1', input_schema_json: '{}', output_schema_json: '{}', agent: null, mcp_tool: null, confirmation_phrase: '', allow_agent: true });
const grantForm = reactive<Record<string, any>>({ id: 0, action_id: 0, action_name: '', subject_type: 'all', subject_key: '*', effect: 'allow', status: 'enabled', expires_at: null, description: '' });
const toolPolicyForm = reactive<Record<string, any>>({ tool_id: 0, tool_name: '', tool_code: '', risk_level: 'readonly', status: 'enabled', allow_agent: true });
const agentRules: FormRules = { code: [{ required: true, message: '请输入 Agent 标识', trigger: 'blur' }], name: [{ required: true, message: '请输入 Agent 名称', trigger: 'blur' }], scene: [{ required: true, message: '请输入业务场景', trigger: 'blur' }] };
const serverRules: FormRules = { server_code: [{ required: true, message: '请输入 MCP 标识', trigger: 'blur' }], name: [{ required: true, message: '请输入服务名称', trigger: 'blur' }] };
const actionRules: FormRules = { action_code: [{ required: true, message: '请输入动作标识', trigger: 'blur' }], name: [{ required: true, message: '请输入动作名称', trigger: 'blur' }], scene: [{ required: true, message: '请输入业务场景', trigger: 'blur' }], system_code: [{ required: true, message: '请输入子系统标识', trigger: 'blur' }] };
const grantRules: FormRules = { subject_key: [{ required: true, message: '请输入主体标识', trigger: 'blur' }] };
let runtimeRefreshTimer: number | undefined;
const summaryCards = [
	{ key: 'agents', label: 'Agent 定义', hint: '已登记能力' },
	{ key: 'published_agents', label: '已发布 Agent', hint: '可参与路由' },
	{ key: 'mcp_servers', label: 'MCP 服务', hint: '已登记连接' },
	{ key: 'enabled_tools', label: '启用工具', hint: '可进入策略评估' },
	{ key: 'process_actions', label: '流程动作', hint: '统一策略单元' },
	{ key: 'published_actions', label: '已发布动作', hint: '可授权调用' },
	{ key: 'running_runs', label: '运行中', hint: 'Agent Runtime 任务' },
] as const;

function isGrantExpiredForFilter(grant: ProcessActionGrant) { return Boolean(grant.expires_at && new Date(grant.expires_at).getTime() <= Date.now()); }
function isGrantEffectiveForFilter(grant: ProcessActionGrant) { return grant.status === 'enabled' && !isGrantExpiredForFilter(grant); }
const grantOverview = computed(() => actions.value.reduce((result, action) => {
	const grants = action.grants || [];
	result.enabled += grants.filter(isGrantEffectiveForFilter).length;
	result.expired += grants.filter((grant) => grant.status === 'enabled' && isGrantExpiredForFilter(grant)).length;
	result.disabled += grants.filter((grant) => grant.status === 'disabled').length;
	if (!grants.some(isGrantEffectiveForFilter)) result.ungrantedActions += 1;
	return result;
}, { enabled: 0, expired: 0, disabled: 0, ungrantedActions: 0 }));
const filteredActions = computed(() => {
	const query = actionGrantSearch.value.trim().toLowerCase();
	return actions.value.filter((action) => {
		const matchesQuery = !query || [action.name, action.action_code, action.system_code, action.flow_code].some((value) => String(value || '').toLowerCase().includes(query));
		if (!matchesQuery) return false;
		const grants = action.grants || [];
		if (actionGrantFilter.value === 'enabled') return grants.some(isGrantEffectiveForFilter);
		if (actionGrantFilter.value === 'expired') return grants.some((grant) => grant.status === 'enabled' && isGrantExpiredForFilter(grant));
		if (actionGrantFilter.value === 'disabled') return grants.some((grant) => grant.status === 'disabled');
		if (actionGrantFilter.value === 'ungranted') return !grants.some(isGrantEffectiveForFilter);
		return true;
	});
});

function toggleGrantSelection(grantId: number, checked: boolean | string | number) {
	if (checked === true && !selectedGrantIds.value.includes(grantId)) selectedGrantIds.value = [...selectedGrantIds.value, grantId];
	if (checked !== true) selectedGrantIds.value = selectedGrantIds.value.filter((id) => id !== grantId);
}

async function bulkUpdateGrantStatus(status: ProcessActionGrant['status']) {
	const grantIds = [...selectedGrantIds.value];
	if (!grantIds.length) return;
	const actionLabel = status === 'enabled' ? '启用' : '停用';
	try {
		await ElMessageBox.confirm(`确定${actionLabel}选中的 ${grantIds.length} 条流程动作授权吗？`, `批量${actionLabel}授权`, { type: status === 'disabled' ? 'warning' : 'info', confirmButtonText: `确认${actionLabel}`, cancelButtonText: '取消' });
	} catch {
		return;
	}
	saving.value = true;
	try {
		const results = await Promise.allSettled(grantIds.map((grantId) => updateProcessActionGrant(grantId, { status })));
		const failed = results.filter((result) => result.status === 'rejected').length;
		if (failed) ElMessage.warning(`${grantIds.length - failed} 条授权已${actionLabel}，${failed} 条处理失败`);
		else ElMessage.success(`已${actionLabel} ${grantIds.length} 条授权`);
		await loadCatalog();
	} finally {
		saving.value = false;
	}
}

function statusLabel(status: string) { return ({ draft: '草稿', testing: '测试中', published: '已发布', active: '已启用', disabled: '已停用' } as Record<string, string>)[status] || status; }
function statusType(status: string) { return status === 'published' || status === 'active' ? 'success' : status === 'disabled' ? 'info' : status === 'testing' ? 'warning' : ''; }
function healthLabel(status: string) { return ({ unknown: '待检查', healthy: '正常', unhealthy: '异常' } as Record<string, string>)[status] || status; }
function riskLabel(level: string) { return ({ readonly: '只读', confirm: '需确认', write: '业务写入' } as Record<string, string>)[level] || level; }
function riskType(level: string) { return level === 'readonly' ? 'success' : level === 'confirm' ? 'warning' : 'danger'; }
function routeHealthLabel(status: string) { return ({ ready: '可用', registered: '已登记', unknown: '待检查', unavailable: '不可用' } as Record<string, string>)[status] || status; }
function routeHealthType(status: string) { return status === 'ready' || status === 'registered' ? 'success' : status === 'unavailable' ? 'danger' : 'warning'; }
function executorLabel(type: string) { return ({ domain_service: 'DMS 领域服务', rest_api: 'DMS REST API', mcp_tool: 'MCP 工具', agent_route: 'Agent 路由' } as Record<string, string>)[type] || type; }
function actionKindLabel(kind: string) { return ({ start: '发起流程', draft: '创建草稿', submit: '提交审批', approve: '审批通过', reject: '审批驳回', cancel: '撤销流程', query: '查询' } as Record<string, string>)[kind] || kind; }
function executionStatusLabel(status: string) { return ({ queued: '排队中', running: '执行中', completed: '已完成', interrupted: '已中断', failed: '已失败' } as Record<string, string>)[status] || status; }
function executionStatusType(status: string) { return status === 'completed' ? 'success' : status === 'failed' ? 'danger' : status === 'interrupted' ? 'info' : 'warning'; }
function mcpInvocationStatusLabel(status: string) { return ({ running: '执行中', completed: '已完成', failed: '已失败', denied: '已拒绝', timeout: '已超时' } as Record<string, string>)[status] || status; }
function mcpInvocationStatusType(status: string) { return status === 'completed' ? 'success' : status === 'denied' ? 'warning' : status === 'timeout' || status === 'failed' ? 'danger' : 'info'; }
function mcpInvocationSourceLabel(source: string) { return ({ admin_invoke: '管理员验证', agent_runtime: 'Agent Runtime', process_action: '流程动作' } as Record<string, string>)[source] || source; }
function subsystemInvocationStatusLabel(status: string) { return ({ running: '执行中', completed: '已完成', failed: '已失败', timeout: '已超时' } as Record<string, string>)[status] || status; }
function subsystemInvocationStatusType(status: string) { return status === 'completed' ? 'success' : status === 'timeout' || status === 'failed' ? 'danger' : 'warning'; }
function subsystemInvocationSourceLabel(source: string) { return ({ agent_runtime: 'Agent Runtime', admin_probe: '管理员验证', process_action: '流程动作' } as Record<string, string>)[source] || source; }
function traceAuditKindLabel(kind: string) { return ({ agent_run: 'Agent 运行', action_execution: '流程动作', mcp_invocation: 'MCP 调用', subsystem_invocation: '子系统 API' } as Record<string, string>)[kind] || kind; }
function traceAuditItemType(status: string) { return status === 'completed' ? 'success' : status === 'failed' || status === 'timeout' ? 'danger' : status === 'denied' ? 'warning' : 'primary'; }
function compactJson(value: Record<string, unknown>) { const text = JSON.stringify(value || {}); return text.length > 180 ? `${text.slice(0, 177)}...` : text; }
function prettyJson(value: Record<string, unknown>) { return JSON.stringify(value || {}, null, 2); }
function formatTime(value: string | null) { return value ? new Date(value).toLocaleString('zh-CN', { hour12: false }) : '—'; }
function diagnosticStatusLabel(status: string) { return ({ healthy: '正常', warning: '需关注', error: '异常', info: '已配置', disabled: '未启用', unknown: '待检查' } as Record<string, string>)[status] || status; }
function diagnosticStatusType(status: string) { return status === 'healthy' ? 'success' : status === 'warning' ? 'warning' : status === 'error' ? 'danger' : status === 'disabled' ? 'info' : ''; }
function controlPlaneStatusLabel(status: string) { return ({ healthy: '已一致', drift: '存在差异', unconfigured: '未配置基线' } as Record<string, string>)[status] || status; }
function controlPlaneStatusType(status: string) { return status === 'healthy' ? 'success' : status === 'drift' ? 'warning' : 'info'; }
function controlPlaneIssueLabel(type: string) { return ({ missing: '缺失', drift: '漂移', extra: '额外', missing_table: '缺表' } as Record<string, string>)[type] || type; }
function controlPlaneIssueType(type: string) { return type === 'missing_table' || type === 'missing' ? 'danger' : type === 'drift' ? 'warning' : 'info'; }
function controlPlaneCollectionLabel(collection: string) { return ({ mcp_servers: 'MCP 服务', mcp_tools: 'MCP 工具', agents: 'Agent', process_actions: '流程动作', authorization_summary: '授权摘要', counts: '数量统计', database_table: '数据库表', schema: '结构' } as Record<string, string>)[collection] || collection; }
function controlPlaneOperationLabel(operation: string) { return ({ migrate_or_repair: '迁移/修复', register_or_restore: '登记/恢复', review_update: '复核更新', review_extra: '复核额外记录' } as Record<string, string>)[operation] || operation; }
function setOptionalEndpointWarning(key: string, label: string, error: any) {
	const status = Number(error?.response?.status || error?.status || 0);
	optionalEndpointWarnings[key] = status === 404 ? `${label}接口未在当前后端版本中注册，请重启 Django 服务。` : `${label}暂时不可用（${error?.msg || error?.message || '服务异常'}）。`;
	optionalEndpointWarning.value = Object.values(optionalEndpointWarnings).join(' ');
}
function clearOptionalEndpointWarning(key: string) {
	delete optionalEndpointWarnings[key];
	optionalEndpointWarning.value = Object.values(optionalEndpointWarnings).join(' ');
}

function openActionPreview(action: ProcessAction) {
	actionPreviewAction.value = action;
	actionPreviewInputText.value = '{}';
	actionPreviewResult.value = null;
	actionPreviewDialogVisible.value = true;
}

async function submitActionPreview() {
	if (!actionPreviewAction.value) return;
	let input: Record<string, unknown>;
	try {
		const parsed = JSON.parse(actionPreviewInputText.value || '{}');
		if (!parsed || Array.isArray(parsed) || typeof parsed !== 'object') throw new Error('not-object');
		input = parsed;
	} catch {
		ElMessage.warning('预检输入必须是 JSON 对象');
		return;
	}
	actionPreviewLoading.value = true;
	try {
		const response = await executeAgentAction({ action_code: actionPreviewAction.value.action_code, input, dry_run: true });
		actionPreviewResult.value = response.data || {};
		ElMessage.success('动作预检完成，未执行实际动作');
	} catch (error: any) {
		ElMessage.error(error?.msg || '动作预检失败');
	} finally { actionPreviewLoading.value = false; }
}

async function loadDiagnostics() {
	diagnosticsLoading.value = true;
	diagnosticsWarning.value = '';
	try {
		const response = await getAgentRuntimeDiagnostics({ notifyError: false });
		Object.assign(diagnostics, response.data || {});
	} catch (error: any) {
		diagnosticsWarning.value = error?.msg || error?.message || '平台自检暂时不可用，请确认后端已加载最新 Agent Runtime 路由。';
	} finally { diagnosticsLoading.value = false; }
}

async function loadRecoveryPreview() {
	recoveryLoading.value = true;
	recoveryWarning.value = '';
	try {
		const response = await getAgentRuntimeRecovery({ notifyError: false });
		Object.assign(recovery, response.data || {});
		recoveryLoaded.value = true;
	} catch (error: any) {
		recoveryWarning.value = error?.msg || error?.message || '运行回收预览暂时不可用，请确认当前用户具备智能能力管理员权限。';
	} finally { recoveryLoading.value = false; }
}

async function executeRuntimeRecovery() {
	if (!recoveryPreview.value.total) return;
	let value = '';
	try {
		const result = await ElMessageBox.prompt(`当前预览有 ${recoveryPreview.value.total} 条记录待回收。请输入“${recovery.policy.confirmation_phrase}”继续。`, '执行运行回收', { inputPlaceholder: recovery.policy.confirmation_phrase, inputValidator: (input) => input?.trim() === recovery.policy.confirmation_phrase ? true : `请输入“${recovery.policy.confirmation_phrase}”` });
		value = result.value;
	} catch { return; }
	recoveryExecuting.value = true;
	try {
		const response = await executeAgentRuntimeRecovery({ confirmed: true, confirmation_phrase: value });
		ElMessage.success('运行回收已完成，结果已写入维护审计');
		Object.assign(recovery.preview, response.data?.preview || {});
		await Promise.all([loadRecoveryPreview(), loadRuns(), loadDiagnostics()]);
	} catch (error: any) {
		ElMessage.error(error?.msg || '运行回收失败');
		await loadRecoveryPreview();
	} finally { recoveryExecuting.value = false; }
}

async function loadControlPlane() {
	controlPlaneLoading.value = true;
	try {
		const response = await getControlPlaneStatus({ strict: true, notifyError: false });
		Object.assign(controlPlane, response.data || {});
		clearOptionalEndpointWarning('controlPlane');
	} catch (error: any) {
		setOptionalEndpointWarning('controlPlane', '控制面一致性', error);
	} finally { controlPlaneLoading.value = false; }
}

async function loadCatalog() {
	loading.value = true;
	errorMessage.value = '';
	try {
		const response = await getAgentRegistryCatalog();
		Object.assign(summary, response.data?.summary || {});
		Object.assign(subsystemApiSummary, response.data?.subsystem_api || {});
		Object.assign(catalogPolicy, response.data?.policy || {});
		agents.value = response.data?.agents || [];
		servers.value = response.data?.servers || [];
		tools.value = response.data?.tools || [];
		actions.value = response.data?.actions || [];
		selectedGrantIds.value = [];
		await Promise.all([loadRoutes(), loadControlPlane()]);
	} catch (error: any) {
		errorMessage.value = error?.msg || '智能能力目录加载失败，请稍后重试';
	} finally { loading.value = false; }
}

async function loadRoutes() {
	routesLoading.value = true;
	try {
		const response = await getAssistantRouteCatalog({ limit: 200, notifyError: false });
		assistantRoutes.value = response.data?.routes || [];
		clearOptionalEndpointWarning('routes');
	} catch (error: any) {
		assistantRoutes.value = [];
		setOptionalEndpointWarning('routes', '助手路由目录', error);
	} finally { routesLoading.value = false; }
}

async function loadOllamaProbe() {
	ollamaLoading.value = true;
	try {
		const response = await getOllamaProbe();
		Object.assign(ollamaProbe, response.data || {});
		ollamaToolCall.value = null;
	} catch (error: any) {
		Object.assign(ollamaProbe, { status: 'unavailable', error: { message: error?.msg || 'Ollama 探测失败' } });
	} finally { ollamaLoading.value = false; }
}

async function loadExecutions() {
	executionsLoading.value = true;
	try {
		const response = await getAgentActionExecutions({ limit: 100, status: executionStatusFilter.value || undefined, action_code: executionActionFilter.value || undefined, trace_id: traceAuditId.value.trim() || undefined });
		executions.value = response.data?.items || [];
	} catch (error: any) {
		ElMessage.error(error?.msg || '执行记录加载失败');
	} finally { executionsLoading.value = false; }
}

async function loadSubsystemInvocations() {
	subsystemInvocationsLoading.value = true;
	try {
		const response = await getSubsystemApiInvocations({
			limit: 100,
			status: subsystemStatusFilter.value || undefined,
			capability_code: subsystemCapabilityFilter.value.trim() || undefined,
			notifyError: false,
		});
		subsystemInvocations.value = response.data?.items || [];
		clearOptionalEndpointWarning('subsystemInvocations');
	} catch (error: any) {
		subsystemInvocations.value = [];
		setOptionalEndpointWarning('subsystemInvocations', '子系统 API 审计', error);
	} finally { subsystemInvocationsLoading.value = false; }
}

function openSubsystemInvocationDetail(row: SubsystemApiInvocation) {
	subsystemInvocationDetail.value = row;
	subsystemInvocationDialogVisible.value = true;
}

async function loadRuns() {
	runsLoading.value = true;
	try {
		const response = await getAgentRunMonitor({ status: runStatusFilter.value || undefined, scene: runSceneFilter.value.trim() || undefined, trace_id: runTraceFilter.value.trim() || undefined, limit: 100, notifyError: false });
		runs.value = response.data?.items || [];
		Object.assign(runSummary, response.data?.summary || { total: 0, active: 0, failed: 0, overdue: 0, stale: 0, stale_seconds: 0, by_status: {} });
		lastRunRefreshAt.value = new Date().toISOString();
		clearOptionalEndpointWarning('runs');
	} catch (error: any) {
		runs.value = [];
		Object.assign(runSummary, { total: 0, active: 0, failed: 0, overdue: 0, stale: 0, stale_seconds: 0, by_status: {} });
		setOptionalEndpointWarning('runs', 'Agent 运行监控', error);
	} finally { runsLoading.value = false; }
}

async function loadTraceAudit() {
	const traceId = traceAuditId.value.trim();
	if (!traceId) {
		ElMessage.warning('请先输入 trace_id');
		return;
	}
	traceAuditLoading.value = true;
	try {
		const response = await getAgentTraceAudit(traceId);
		traceAudit.value = response.data || null;
	} catch (error: any) {
		traceAudit.value = null;
		ElMessage.error(error?.msg || '链路审计加载失败');
	} finally { traceAuditLoading.value = false; }
}

function openTraceAudit(traceId: string) {
	if (!traceId) return;
	traceAuditId.value = traceId;
	activeTab.value = 'traceAudit';
	void loadTraceAudit();
}

async function cancelRunAsAdmin(row: AgentRun) {
	try {
		await ElMessageBox.confirm(`确定中断“${row.title || row.scene}”吗？这会写入管理员中断事件。`, '中断 Agent 运行', { type: 'warning', confirmButtonText: '确认中断', cancelButtonText: '取消' });
		await cancelAgentRunAsAdmin(row.run_id, 'admin_cancelled_from_agent_center');
		ElMessage.success('运行已中断');
		await Promise.all([loadRuns(), loadCatalog()]);
	} catch (error: any) {
		if (error !== 'cancel' && error !== 'close') ElMessage.error(error?.msg || '中断运行失败');
	}
}

async function openRunDetail(row: AgentRun) {
	runDetail.value = row;
	runEvents.value = [];
	runDialogVisible.value = true;
	runEventsLoading.value = true;
	try {
		const response = await getAgentRunEventsAsAdmin(row.run_id);
		runDetail.value = response.data?.run || row;
		runEvents.value = response.data?.events || [];
	} catch (error: any) {
		ElMessage.error(error?.msg || '运行事件加载失败');
	} finally { runEventsLoading.value = false; }
}

async function loadMcpInvocations() {
	mcpInvocationsLoading.value = true;
	try {
		const response = await getMcpInvocations({ limit: 100, status: mcpStatusFilter.value || undefined, source: mcpSourceFilter.value || undefined, notifyError: false });
		mcpInvocations.value = response.data?.items || [];
		clearOptionalEndpointWarning('mcpInvocations');
	} catch (error: any) {
		mcpInvocations.value = [];
		setOptionalEndpointWarning('mcpInvocations', 'MCP 调用审计', error);
	} finally { mcpInvocationsLoading.value = false; }
}

function openExecutionDetail(row: AgentActionExecution) {
	executionDetail.value = row;
	executionDialogVisible.value = true;
}

async function retryExecution(row: AgentActionExecution) {
	try {
		await ElMessageBox.confirm('重试会使用新的幂等键重新调用该动作。请确认目标业务没有已经成功但未回传的可能。', '确认重试动作', { type: 'warning', confirmButtonText: '确认重试', cancelButtonText: '取消' });
	} catch { return; }
	retryingExecutionId.value = row.execution_id;
	try {
		const response = await retryAgentActionExecution(row.execution_id, { idempotency_key: `retry:${row.execution_id}:${Date.now()}`, confirmed: true });
		ElMessage.success(response.data?.execution?.status === 'completed' ? '动作重试完成' : '动作重试已提交');
		executionDialogVisible.value = false;
		await loadExecutions();
	} catch (error: any) {
		ElMessage.error(error?.msg || '动作重试失败');
	} finally { retryingExecutionId.value = ''; }
}

async function testOllama() {
	ollamaTestLoading.value = true;
	try {
		const response = await testOllamaToolCall();
		ollamaToolCall.value = response.data?.tool_call || null;
		ElMessage.success(ollamaToolCall.value ? '模型已返回只读工具调用提议' : '模型已响应，但未返回工具调用');
	} catch (error: any) {
		ElMessage.error(error?.msg || 'Ollama 工具调用测试失败');
	} finally { ollamaTestLoading.value = false; }
}

async function probeServer(server: McpServer) {
	probingServerId.value = server.id;
	try {
		const response = await probeMcpServer(server.id);
		ElMessage.success(`MCP 已连接，发现 ${response.data?.remote_tools?.length || 0} 个工具，已同步 ${response.data?.synced_tools?.length || 0} 个`);
		await loadCatalog();
	} catch (error: any) {
		ElMessage.error(error?.msg || `${server.name} 探测失败`);
		await loadCatalog();
	} finally { probingServerId.value = null; }
}

async function probeAllServers() {
	bulkProbing.value = true;
	try {
		const response = await probeAllMcpServers(true);
		const result = response.data?.summary || { total: 0, healthy: 0, failed: 0 };
		lastBulkProbe.value = { total: result.total, healthy: result.healthy, failed: result.failed };
		if (result.failed) ElMessage.warning(`批量探测完成：${result.healthy}/${result.total} 个服务正常`);
		else ElMessage.success(`批量探测完成：${result.total} 个服务正常`);
		await loadCatalog();
	} catch (error: any) {
		ElMessage.error(error?.msg || '批量 MCP 健康探测失败');
	} finally { bulkProbing.value = false; }
}

function openAgentDialog() { Object.assign(agentForm, { code: '', name: '', scene: '', route_code: '', provider: '', stream_protocol: 'sse', status: 'draft' }); agentDialogVisible.value = true; }
function openServerDialog() { Object.assign(serverForm, { server_code: '', name: '', transport: 'streamable_http', endpoint_url: '', auth_mode: 'none', status: 'draft' }); serverDialogVisible.value = true; }
function openActionDialog() { Object.assign(actionForm, { action_code: '', name: '', scene: '', system_code: '', flow_code: '', action_kind: 'submit', status: 'draft', risk_level: 'confirm', executor_type: 'domain_service', executor_ref: '', route_code: '', route_version: '1', input_schema_json: '{}', output_schema_json: '{}', agent: null, mcp_tool: null, confirmation_phrase: '', allow_agent: true }); actionDialogVisible.value = true; }
function buildDeptTree(items: any[]) {
	const nodes = items.map((item) => ({ ...item, children: [] as any[] }));
	const byId = new Map(nodes.map((item) => [item.id, item]));
	const roots: any[] = [];
	nodes.forEach((node) => {
		const parent = byId.get(node.parent);
		if (parent) parent.children.push(node);
		else roots.push(node);
	});
	return roots;
}

async function loadAuthorizationOptions() {
	if (authorizationOptionsLoaded.value) return;
	try {
		const responses: any[] = await getProcessActionAuthorizationOptions();
		const roles = responses?.[0]?.data;
		const depts = responses?.[1]?.data;
		localRoles.value = Array.isArray(roles) ? roles : roles?.results || [];
		const deptItems = Array.isArray(depts) ? depts : depts?.results || [];
		localDepts.value = buildDeptTree(deptItems);
		authorizationOptionsLoaded.value = true;
	} catch (error: any) {
		ElMessage.warning(error?.msg || '角色和部门选项加载失败，可暂时手工填写主体标识');
	}
}

function handleGrantSubjectTypeChange(value: string) {
	grantForm.subject_key = value === 'all' ? '*' : '';
	if (value === 'role' || value === 'dept') void loadAuthorizationOptions();
}

function handleGrantDeptChange(value: number | string | null) {
	grantForm.subject_key = value == null ? '' : String(value);
}

function isGrantExpired(grant: ProcessActionGrant) { return Boolean(grant.expires_at && new Date(grant.expires_at).getTime() <= Date.now()); }
function grantStatusLabel(grant: ProcessActionGrant) { if (grant.status === 'disabled') return '已停用'; return isGrantExpired(grant) ? '已过期' : '生效中'; }
function grantTagType(grant: ProcessActionGrant) { if (grant.status === 'disabled' || isGrantExpired(grant)) return 'info'; return grant.effect === 'allow' ? 'success' : 'danger'; }
function grantAuditType(event: ProcessActionGrantAudit['event']) { return event === 'created' || event === 'enabled' ? 'success' : event === 'disabled' ? 'warning' : 'primary'; }
function formatGrantDateTime(value?: string | null) {
	if (!value) return null;
	const date = new Date(value);
	if (Number.isNaN(date.getTime())) return null;
	const pad = (part: number) => String(part).padStart(2, '0');
	return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
}

async function openGrantAuditDialog(grant: ProcessActionGrant) {
	grantAuditGrant.value = grant;
	grantAudits.value = [];
	grantAuditDialogVisible.value = true;
	grantAuditLoading.value = true;
	try {
		const response = await getProcessActionGrantAudits({ grant_id: grant.id, limit: 100 });
		grantAudits.value = response.data?.items || [];
	} catch (error: any) {
		ElMessage.error(error?.msg || '授权审计记录加载失败');
	} finally {
		grantAuditLoading.value = false;
	}
}

async function loadGrantAuditHistory() {
	grantAuditHistoryLoading.value = true;
	try {
		const response = await getProcessActionGrantAudits({
			action_id: grantAuditActionFilter.value ? Number(grantAuditActionFilter.value) : undefined,
			event: grantAuditEventFilter.value || undefined,
			limit: 200,
		});
		grantAuditHistory.value = response.data?.items || [];
	} catch (error: any) {
		grantAuditHistory.value = [];
		ElMessage.error(error?.msg || '授权审计记录加载失败');
	} finally {
		grantAuditHistoryLoading.value = false;
	}
}

async function openGrantAuditHistoryDetail(audit: ProcessActionGrantAudit) {
	const snapshot = audit.snapshot || {};
	const subjectType = String(snapshot.subject_type || 'all') as ProcessActionGrant['subject_type'];
	const subjectLabels: Record<string, string> = { all: '所有登录用户', user: '用户', role: '角色', dept: '部门' };
	grantAuditGrant.value = {
		id: Number(audit.grant_id || 0),
		action_id: Number(audit.action_id || 0),
		subject_type: subjectType,
		subject_key: String(snapshot.subject_key || '*'),
		subject_label: subjectLabels[subjectType] || subjectType,
		effect: snapshot.effect === 'deny' ? 'deny' : 'allow',
		status: audit.status_after === 'disabled' ? 'disabled' : 'enabled',
		expires_at: typeof snapshot.expires_at === 'string' ? snapshot.expires_at : null,
		description: typeof snapshot.description === 'string' ? snapshot.description : '',
		scope: (snapshot.scope && typeof snapshot.scope === 'object' ? snapshot.scope : {}) as Record<string, unknown>,
	};
	grantAuditDialogVisible.value = true;
	grantAuditLoading.value = true;
	try {
		if (audit.grant_id) {
			const response = await getProcessActionGrantAudits({ grant_id: audit.grant_id, limit: 100 });
			grantAudits.value = response.data?.items || [];
		} else {
			grantAudits.value = [audit];
		}
	} catch (error: any) {
		grantAudits.value = [];
		ElMessage.error(error?.msg || '授权审计详情加载失败');
	} finally {
		grantAuditLoading.value = false;
	}
}

async function disableGrant(grant: ProcessActionGrant) {
	try {
		await ElMessageBox.confirm(`确定停用“${grant.subject_label || grant.subject_type} ${grant.subject_key}”这条授权吗？停用后不会再命中，但会保留审计记录。`, '停用流程动作授权', {
			type: 'warning',
			confirmButtonText: '确认停用',
			cancelButtonText: '取消',
		});
	} catch {
		return;
	}
	saving.value = true;
	try {
		await disableProcessActionGrant(Number(grant.id));
		ElMessage.success('授权已停用');
		await loadCatalog();
	} catch (error: any) {
		ElMessage.error(error?.msg || '授权停用失败');
	} finally {
		saving.value = false;
	}
}

function openGrantDialog(action: ProcessAction) { Object.assign(grantForm, { id: 0, action_id: action.id, action_name: action.name, subject_type: 'all', subject_key: '*', effect: 'allow', status: 'enabled', expires_at: null, description: '' }); grantDialogVisible.value = true; }
function openGrantEditDialog(action: ProcessAction, grant: ProcessActionGrant) { Object.assign(grantForm, { id: grant.id, action_id: action.id, action_name: action.name, subject_type: grant.subject_type, subject_key: grant.subject_key, effect: grant.effect, status: grant.status, expires_at: formatGrantDateTime(grant.expires_at), description: grant.description || '' }); grantDialogVisible.value = true; }
function openToolPolicyDialog(tool: McpTool) {
	Object.assign(toolPolicyForm, { tool_id: tool.id, tool_name: tool.name, tool_code: tool.tool_code, risk_level: tool.risk_level, status: tool.status, allow_agent: tool.allow_agent !== false });
	toolPolicyDialogVisible.value = true;
}

function openToolInvokeDialog(tool: McpTool) {
	toolInvokeTool.value = tool;
	toolInvokeArguments.value = '{}';
	toolInvokeResult.value = null;
	toolInvokeDialogVisible.value = true;
}

async function submitToolInvoke() {
	if (!toolInvokeTool.value) return;
	let argumentsValue: Record<string, unknown>;
	try {
		const parsed = JSON.parse(toolInvokeArguments.value || '{}');
		if (!parsed || Array.isArray(parsed) || typeof parsed !== 'object') throw new Error('参数必须是 JSON 对象');
		argumentsValue = parsed as Record<string, unknown>;
	} catch (error: any) {
		ElMessage.error(error?.message || '输入参数不是有效的 JSON 对象');
		return;
	}
	toolInvokeLoading.value = true;
	try {
		const response = await invokeReadonlyMcpTool(toolInvokeTool.value.id, argumentsValue);
		toolInvokeResult.value = response.data?.result || {};
		ElMessage.success('只读 MCP 验证调用成功');
		await loadMcpInvocations();
	} catch (error: any) {
		ElMessage.error(error?.msg || '只读 MCP 验证调用失败');
		await loadMcpInvocations();
	} finally { toolInvokeLoading.value = false; }
}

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

async function submitAction() {
	if (!(await actionFormRef.value?.validate())) return;
	let inputSchema: Record<string, unknown>;
	let outputSchema: Record<string, unknown>;
	try {
		inputSchema = JSON.parse(actionForm.input_schema_json || '{}');
		outputSchema = JSON.parse(actionForm.output_schema_json || '{}');
		if (!inputSchema || Array.isArray(inputSchema) || typeof inputSchema !== 'object') throw new Error('输入 Schema 必须是 JSON 对象');
		if (!outputSchema || Array.isArray(outputSchema) || typeof outputSchema !== 'object') throw new Error('输出 Schema 必须是 JSON 对象');
	} catch (error: any) {
		ElMessage.error(error?.message || 'Schema 不是有效的 JSON 对象');
		return;
	}
	saving.value = true;
	try {
		const { confirmation_phrase, input_schema_json: _input_schema_json, output_schema_json: _output_schema_json, ...payload } = actionForm;
		payload.confirmation_policy = confirmation_phrase ? { mode: 'explicit_phrase', phrase: confirmation_phrase, two_step: true } : {};
		payload.input_schema = inputSchema;
		payload.output_schema = outputSchema;
		await createProcessAction(payload);
		ElMessage.success('流程动作已登记');
		actionDialogVisible.value = false;
		await loadCatalog();
	} finally { saving.value = false; }
}

async function submitGrant() {
	if (!(await grantFormRef.value?.validate())) return;
	saving.value = true;
	try {
		const payload = {
			subject_type: grantForm.subject_type,
			subject_key: grantForm.subject_type === 'all' ? '*' : grantForm.subject_key,
			effect: grantForm.effect,
			status: grantForm.status,
			expires_at: grantForm.expires_at || null,
			description: grantForm.description,
		};
		if (grantForm.id) await updateProcessActionGrant(Number(grantForm.id), payload);
		else await createProcessActionGrant(Number(grantForm.action_id), payload);
		ElMessage.success(grantForm.id ? '流程动作授权已更新' : '流程动作授权已保存');
		grantDialogVisible.value = false;
		await loadCatalog();
	} finally { saving.value = false; }
}

async function submitToolPolicy() {
	if (!toolPolicyForm.tool_id) return;
	toolPolicySaving.value = true;
	try {
		await updateMcpTool(Number(toolPolicyForm.tool_id), {
			risk_level: toolPolicyForm.risk_level,
			status: toolPolicyForm.status,
			allow_agent: toolPolicyForm.allow_agent,
		});
		ElMessage.success('MCP 工具策略已更新');
		toolPolicyDialogVisible.value = false;
		await loadCatalog();
	} catch (error: any) {
		ElMessage.error(error?.msg || 'MCP 工具策略更新失败');
	} finally { toolPolicySaving.value = false; }
}

onMounted(() => {
	void loadCatalog(); void loadDiagnostics(); void loadRecoveryPreview(); void loadOllamaProbe(); void loadExecutions(); void loadMcpInvocations(); void loadSubsystemInvocations(); void loadRuns(); void loadAuthorizationOptions(); void loadGrantAuditHistory();
	runtimeRefreshTimer = window.setInterval(() => {
		if (activeTab.value === 'runs' && !runsLoading.value) void loadRuns();
	}, 30000);
});
onBeforeUnmount(() => { if (runtimeRefreshTimer) window.clearInterval(runtimeRefreshTimer); });
</script>

<style scoped>
.agent-center {
	width: 100%;
	height: 100%;
	min-height: 0;
	padding: 24px 24px 40px;
	overflow-x: hidden;
	overflow-y: auto;
	background: var(--dms-page-bg, #f4f7fb);
}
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
.agent-center__integration-summary { display: flex; align-items: center; gap: 12px; margin: -4px 0 16px; padding: 12px 14px; overflow-x: auto; border: 1px solid var(--el-border-color-light); border-radius: 12px; background: var(--el-bg-color); }
.agent-center__integration-summary > div { min-width: 150px; padding-right: 14px; border-right: 1px solid var(--el-border-color-lighter); }
.agent-center__integration-summary span { display: block; color: var(--el-text-color-secondary); font-size: 12px; }
.agent-center__integration-summary strong { display: block; margin-top: 4px; color: var(--el-text-color-primary); font-size: 20px; }
.agent-center__integration-summary strong small { color: var(--el-text-color-placeholder); font-size: 11px; font-weight: 400; }
.agent-center__integration-summary strong.is-warning { color: var(--el-color-warning); }
.agent-center__integration-summary strong.is-danger { color: var(--el-color-danger); }
.agent-center__policy { margin-bottom: 16px; }
.agent-center__grant-hint { margin-bottom: 16px; }
.agent-center__diagnostics-card { margin-bottom: 16px; border-radius: 14px; }
.agent-center__diagnostics-actions { display: flex; align-items: center; gap: 10px; }
.agent-center__diagnostics-warning { margin-bottom: 0; }
.agent-center__recovery-card { margin-bottom: 16px; border-radius: 14px; }
.agent-center__recovery-summary { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin-top: 14px; }
.agent-center__recovery-summary > div { min-width: 0; padding: 12px 14px; border: 1px solid var(--el-border-color-lighter); border-radius: 10px; background: var(--el-fill-color-lighter); }
.agent-center__recovery-summary span, .agent-center__recovery-summary small { display: block; color: var(--el-text-color-secondary); font-size: 12px; }
.agent-center__recovery-summary strong { display: block; margin: 6px 0 3px; color: var(--el-text-color-primary); font-size: 19px; }
.agent-center__recovery-summary small { color: var(--el-text-color-placeholder); font-size: 11px; }
.agent-center__recovery-audits { display: grid; gap: 7px; margin-top: 14px; color: var(--el-text-color-secondary); font-size: 12px; }
.agent-center__recovery-audit { display: grid; grid-template-columns: auto 90px minmax(0, 1fr) 150px; align-items: center; gap: 9px; padding: 8px 10px; border: 1px solid var(--el-border-color-lighter); border-radius: 9px; background: var(--el-bg-color); }
.agent-center__recovery-audit code { overflow: hidden; color: var(--el-text-color-placeholder); text-overflow: ellipsis; white-space: nowrap; }
.agent-center__recovery-audit small { color: var(--el-text-color-placeholder); text-align: right; }
.agent-center__diagnostics-grid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 10px; }
.agent-center__diagnostic-item { min-width: 0; padding: 12px; border: 1px solid var(--el-border-color-lighter); border-radius: 10px; background: var(--el-fill-color-lighter); }
.agent-center__diagnostic-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.agent-center__diagnostic-item p { min-height: 38px; margin: 9px 0 0; color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.55; }
.agent-center__control-plane-card { margin-bottom: 16px; border-radius: 14px; }
.agent-center__control-plane-summary { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin-bottom: 14px; }
.agent-center__control-plane-summary > div { min-width: 0; padding: 12px 14px; border: 1px solid var(--el-border-color-lighter); border-radius: 10px; background: var(--el-fill-color-lighter); }
.agent-center__control-plane-summary span, .agent-center__control-plane-summary small { display: block; color: var(--el-text-color-secondary); font-size: 12px; }
.agent-center__control-plane-summary strong { display: block; margin: 6px 0 3px; overflow: hidden; color: var(--el-text-color-primary); font-size: 19px; text-overflow: ellipsis; white-space: nowrap; }
.agent-center__control-plane-summary strong.is-danger { color: var(--el-color-danger); }
.agent-center__control-plane-summary strong.is-warning { color: var(--el-color-warning); }
.agent-center__control-plane-summary small { color: var(--el-text-color-placeholder); font-size: 11px; }
.agent-center__control-plane-alert { margin-bottom: 12px; }
.agent-center__control-plane-issues { display: grid; gap: 7px; max-height: 260px; padding-right: 4px; overflow: auto; }
.agent-center__control-plane-issue { display: grid; grid-template-columns: auto 90px minmax(130px, .8fr) minmax(0, 2fr); align-items: center; gap: 9px; min-width: 0; padding: 8px 10px; border: 1px solid var(--el-border-color-lighter); border-radius: 9px; background: var(--el-bg-color); color: var(--el-text-color-secondary); font-size: 12px; }
.agent-center__control-plane-issue code { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.agent-center__control-plane-issue span { overflow: hidden; color: var(--el-text-color-placeholder); text-overflow: ellipsis; white-space: nowrap; }
.agent-center__control-plane-more { margin: 4px 0 0; color: var(--el-text-color-placeholder); font-size: 11px; }
.agent-center__control-plane-clean { display: flex; align-items: center; gap: 8px; padding: 12px; border: 1px solid var(--el-color-success-light-5); border-radius: 9px; background: var(--el-color-success-light-9); color: var(--el-color-success-dark-2); font-size: 12px; }
.agent-center__control-plane-plan { margin-top: 14px; padding: 12px 14px; border: 1px dashed var(--el-border-color); border-radius: 10px; background: var(--el-fill-color-extra-light); }
.agent-center__control-plane-plan > div { display: flex; align-items: center; gap: 8px; color: var(--el-text-color-primary); font-size: 13px; }
.agent-center__control-plane-plan p, .agent-center__control-plane-plan ol { margin: 9px 0 0; color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.6; }
.agent-center__control-plane-plan ol { padding-left: 22px; }
.agent-center__control-plane-plan li { padding: 2px 0; }
.agent-center__control-plane-plan li small { display: block; color: var(--el-text-color-placeholder); }
.agent-center__provider-card { margin-bottom: 16px; border-radius: 14px; }
.agent-center__planner-status { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-top: 12px; color: var(--el-text-color-regular); font-size: 12px; }
.agent-center__planner-fallback { color: var(--el-text-color-placeholder); }
.agent-center__model-tags { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 12px; }
.agent-center__tool-result { margin: 12px 0 0; color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.6; }
.agent-center__card { border-radius: 14px; }
.agent-center__tabbar { align-items: center; margin-bottom: 16px; }
.agent-center__tabbar h2 { margin: 0; color: var(--el-text-color-primary); font-size: 18px; }
.agent-center__refresh-note { display: block; margin-top: 6px; color: var(--el-text-color-placeholder); font-size: 11px; }
.agent-center__grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.agent-center__grant-management { display: grid; gap: 14px; }
.agent-center__grant-overview { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }
.agent-center__grant-overview > div { padding: 11px 13px; border: 1px solid var(--el-border-color-lighter); border-radius: 10px; background: var(--el-fill-color-lighter); }
.agent-center__grant-overview span { display: block; color: var(--el-text-color-secondary); font-size: 12px; }
.agent-center__grant-overview strong { display: block; margin-top: 5px; color: var(--el-color-success); font-size: 20px; }
.agent-center__grant-overview strong.is-warning { color: var(--el-color-warning); }
.agent-center__grant-overview strong.is-muted { color: var(--el-text-color-secondary); }
.agent-center__grant-overview strong.is-danger { color: var(--el-color-danger); }
.agent-center__grant-filters { display: flex; align-items: center; gap: 10px; }
.agent-center__grant-filters .el-input { max-width: 330px; }
.agent-center__grant-filters .el-select { width: 170px; }
.agent-center__grant-filters > span { color: var(--el-text-color-placeholder); font-size: 12px; }
.agent-center__grant-bulkbar { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 9px 12px; border: 1px dashed var(--el-border-color); border-radius: 9px; background: var(--el-fill-color-extra-light); }
.agent-center__grant-bulkbar > span { color: var(--el-text-color-secondary); font-size: 12px; }
.agent-center__item { min-width: 0; padding: 16px; border: 1px solid var(--el-border-color-lighter); border-radius: 12px; background: var(--el-fill-color-lighter); }
.agent-center__item-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
.agent-center__item h3 { margin: 0 0 6px; color: var(--el-text-color-primary); font-size: 16px; }
.agent-center code { color: var(--el-text-color-secondary); font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 12px; overflow-wrap: anywhere; }
.agent-center__item p { min-height: 20px; margin: 14px 0 10px; color: var(--el-text-color-secondary); font-size: 13px; line-height: 1.6; }
.agent-center__meta { display: flex; flex-wrap: wrap; gap: 10px 16px; color: var(--el-text-color-placeholder); font-size: 12px; }
.agent-center__trace-link { cursor: pointer; color: var(--el-color-primary); text-decoration: underline; text-underline-offset: 2px; }
.agent-center__route { margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--el-border-color-lighter); color: var(--el-text-color-regular); font-size: 12px; }
.agent-center__route span { float: right; color: var(--el-text-color-placeholder); }
.agent-center__tool-tags, .agent-center__grant-tags { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 12px; }
.agent-center__route-note { margin: 4px 0 16px; }
.agent-center__run-filters { display: flex; align-items: center; gap: 10px; margin: 4px 0 16px; }
.agent-center__run-filters .el-select { width: 150px; }
.agent-center__run-filters .el-input { max-width: 320px; }
.agent-center__audit-filters { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin: 4px 0 16px; }
.agent-center__audit-filters .el-select { width: 160px; }
.agent-center__audit-count { color: var(--el-text-color-placeholder); font-size: 12px; }
.agent-center__run-summary { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin: 4px 0 14px; }
.agent-center__run-summary > div { padding: 12px 14px; border: 1px solid var(--el-border-color-lighter); border-radius: 10px; background: var(--el-fill-color-lighter); }
.agent-center__run-summary span { display: block; color: var(--el-text-color-secondary); font-size: 12px; }
.agent-center__run-summary strong { display: block; margin-top: 5px; color: var(--el-text-color-primary); font-size: 22px; }
.agent-center__run-summary strong.is-warning { color: var(--el-color-warning); }
.agent-center__run-summary strong.is-danger { color: var(--el-color-danger); }
.agent-center__preview-meta { margin: 16px 0; }
.agent-center__preview-grid h4, .agent-center__preview-result h4 { margin: 0 0 8px; color: var(--el-text-color-primary); font-size: 14px; }
.agent-center__preview-grid pre, .agent-center__preview-result pre { min-height: 160px; max-height: 320px; margin: 0; padding: 12px; overflow: auto; border: 1px solid var(--el-border-color-lighter); border-radius: 8px; background: var(--el-fill-color-lighter); color: var(--el-text-color-regular); font-family: Consolas, monospace; font-size: 12px; white-space: pre-wrap; word-break: break-word; }
.agent-center__preview-result { margin-top: 16px; }
.agent-center__grant-tags { display: grid; min-height: 24px; gap: 5px; }
.agent-center__grant-row { display: flex; align-items: center; gap: 6px; min-width: 0; }
.agent-center__grant-row .el-checkbox { flex: 0 0 auto; margin-right: 0; }
.agent-center__grant-row .el-tag { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.agent-center__grant-empty { color: var(--el-text-color-placeholder); font-size: 12px; }
.agent-center__grant-audit-timeline { max-height: 460px; margin-top: 18px; overflow-y: auto; }
.agent-center__grant-audit-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.agent-center__grant-audit-head span, .agent-center__grant-audit-status { color: var(--el-text-color-secondary); font-size: 12px; }
.agent-center__grant-audit-status { margin-top: 5px; }
.agent-center__grant-audit-timeline pre { max-height: 180px; margin: 8px 0 0; padding: 8px; overflow: auto; border: 1px solid var(--el-border-color-lighter); border-radius: 6px; background: var(--el-fill-color-lighter); color: var(--el-text-color-secondary); font-family: Consolas, monospace; font-size: 11px; white-space: pre-wrap; word-break: break-word; }
.agent-center__action-footer { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--el-border-color-lighter); color: var(--el-text-color-placeholder); font-size: 12px; }
.agent-center__server-footer { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--el-border-color-lighter); color: var(--el-text-color-placeholder); font-size: 12px; }
.agent-center__tools { display: grid; gap: 8px; }
.agent-center__tool-row { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 13px 14px; border: 1px solid var(--el-border-color-lighter); border-radius: 10px; }
.agent-center__tool-main { min-width: 0; }
.agent-center__tool-row strong, .agent-center__tool-row code, .agent-center__tool-row p { display: block; }
.agent-center__tool-row p { margin: 5px 0 0; color: var(--el-text-color-secondary); font-size: 12px; }
.agent-center__tool-sync { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-top: 8px; color: var(--el-text-color-placeholder); font-size: 11px; }
.agent-center__tool-actions { display: flex; align-items: center; flex-wrap: wrap; justify-content: flex-end; gap: 6px; }
.agent-center__tool-policy-form { margin-top: 18px; }
.agent-center__executions :deep(.cell) { line-height: 1.45; }
.agent-center__executions strong, .agent-center__executions small { display: block; }
.agent-center__executions small { margin-top: 4px; color: var(--el-text-color-placeholder); font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 11px; }
.agent-center__execution-error { color: var(--el-color-danger); font-size: 12px; }
.agent-center__execution-detail-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin-top: 16px; }
.agent-center__execution-detail-grid h4 { margin: 0 0 8px; color: var(--el-text-color-primary); font-size: 13px; }
.agent-center__execution-detail-grid pre { min-height: 120px; max-height: 260px; margin: 0; padding: 12px; overflow: auto; border: 1px solid var(--el-border-color-lighter); border-radius: 8px; background: var(--el-fill-color-lighter); color: var(--el-text-color-regular); font: 12px/1.55 ui-monospace, SFMono-Regular, Consolas, monospace; white-space: pre-wrap; word-break: break-word; }
.agent-center__run-events-head { display: flex; align-items: center; gap: 10px; margin: 18px 0 10px; }
.agent-center__run-events-head h3 { margin: 0; color: var(--el-text-color-primary); font-size: 15px; }
.agent-center__run-events { max-height: 430px; padding: 6px 12px 0 4px; overflow: auto; }
.agent-center__run-event-title { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.agent-center__run-events pre { max-height: 180px; margin: 8px 0 0; padding: 10px; overflow: auto; border: 1px solid var(--el-border-color-lighter); border-radius: 8px; background: var(--el-fill-color-lighter); color: var(--el-text-color-regular); font: 12px/1.5 ui-monospace, SFMono-Regular, Consolas, monospace; white-space: pre-wrap; word-break: break-word; }
.agent-center__invoke-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; margin-top: 16px; }
.agent-center__invoke-grid h4, .agent-center__invoke-result h4 { margin: 0 0 8px; color: var(--el-text-color-primary); font-size: 13px; }
.agent-center__invoke-grid pre, .agent-center__invoke-result pre { min-height: 220px; max-height: 360px; margin: 0; padding: 12px; overflow: auto; border: 1px solid var(--el-border-color-lighter); border-radius: 8px; background: var(--el-fill-color-lighter); color: var(--el-text-color-regular); font: 12px/1.55 ui-monospace, SFMono-Regular, Consolas, monospace; white-space: pre-wrap; word-break: break-word; }
.agent-center__invoke-result { margin-top: 16px; }
.agent-center__full { width: 100%; }
@media (max-width: 1100px) { .agent-center__diagnostics-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } .agent-center__recovery-summary { grid-template-columns: repeat(2, minmax(0, 1fr)); } .agent-center__control-plane-summary { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 1000px) { .agent-center__summary { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (max-width: 760px) { .agent-center__header, .agent-center__tabbar { align-items: stretch; flex-direction: column; } .agent-center__actions, .agent-center__diagnostics-actions { width: 100%; } .agent-center__actions .el-button { flex: 1; } .agent-center__summary, .agent-center__grid, .agent-center__run-summary, .agent-center__diagnostics-grid, .agent-center__recovery-summary, .agent-center__control-plane-summary, .agent-center__grant-overview { grid-template-columns: 1fr; } .agent-center__control-plane-issue { grid-template-columns: auto 1fr; } .agent-center__control-plane-issue code, .agent-center__control-plane-issue span { grid-column: 1 / -1; } .agent-center__recovery-audit { grid-template-columns: auto 1fr; } .agent-center__recovery-audit code, .agent-center__recovery-audit small { grid-column: 1 / -1; text-align: left; } .agent-center__run-filters, .agent-center__grant-filters, .agent-center__grant-bulkbar { align-items: stretch; flex-direction: column; } .agent-center__run-filters .el-select, .agent-center__run-filters .el-input, .agent-center__grant-filters .el-select, .agent-center__grant-filters .el-input { width: 100%; max-width: none; } .agent-center__grant-filters > span { align-self: flex-start; } .agent-center__grant-bulkbar > div { display: flex; } .agent-center__grant-bulkbar .el-button { flex: 1; } }
@media (max-width: 480px) { .agent-center__summary { grid-template-columns: 1fr 1fr; } .agent-center__summary-card:last-child { grid-column: 1 / -1; } .agent-center h1 { font-size: 25px; } .agent-center__tool-row { align-items: flex-start; flex-direction: column; } .agent-center__execution-detail-grid, .agent-center__invoke-grid { grid-template-columns: 1fr; } }
</style>
