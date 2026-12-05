<template>
	<div class="assistant-page layout-padding dms-standalone-scroll">
		<div class="assistant-shell layout-padding-auto layout-padding-view">
			<header class="assistant-header">
				<div class="assistant-header__identity">
					<el-button class="assistant-header__back" text :icon="ArrowLeft" aria-label="返回门户首页" @click="router.push('/home')" />
					<div class="assistant-header__mark" aria-hidden="true"><el-icon><ChatDotRound /></el-icon></div>
					<div>
						<p class="assistant-header__eyebrow">DMS Copilot · Portal Assistant</p>
						<h1>智能助手</h1>
					<p class="assistant-header__intro">从门户出发，查询待办、搜索系统、检索制度文档、探测 Agent 能力，并按授权协助发起和管理业务流程。</p>
					</div>
				</div>
				<div class="assistant-header__actions">
					<el-tag :type="statusType" effect="light" round>{{ statusLabel }}</el-tag>
					<el-button text :icon="Refresh" @click="resetConversation">新会话</el-button>
				</div>
			</header>

			<main class="assistant-layout">
				<section class="assistant-chat" aria-label="智能助手对话">
					<div class="assistant-chat__bar">
						<div>
							<strong>{{ sessionId ? '当前会话' : '开始一个新会话' }}</strong>
							<span>{{ activityLabel }}</span>
						</div>
						<div class="assistant-chat__bar-actions">
							<el-tag v-if="knowledgeScope" size="small" type="success" effect="plain">{{ knowledgeScope.chat_id ? `助手：${knowledgeScope.chat_name || knowledgeScope.chat_id}` : knowledgeScope.document_id ? `文档：${knowledgeScope.document_name || knowledgeScope.document_id}` : `知识库：${knowledgeScope.dataset_name || knowledgeScope.dataset_id}` }}</el-tag>
							<el-tag v-if="activeRunId" size="small" effect="plain">运行 {{ activeRunId.slice(0, 8) }}</el-tag>
						</div>
					</div>

					<div ref="messageListRef" class="assistant-chat__messages" aria-live="polite">
						<div v-for="message in messages" :key="message.id" class="assistant-message" :class="`assistant-message--${message.role}`">
							<div class="assistant-message__avatar" aria-hidden="true">{{ message.role === 'assistant' ? 'AI' : '我' }}</div>
							<div class="assistant-message__body">
								<div class="assistant-message__meta">
									<strong>{{ message.role === 'assistant' ? 'DMS 智能助手' : '我' }}</strong>
									<time>{{ formatTime(message.createdAt) }}</time>
								</div>
								<div class="assistant-message__bubble" :class="{ 'is-loading': message.loading }">
									<span v-if="message.content">{{ message.content }}</span>
									<span v-else class="assistant-typing" aria-label="正在生成"><i></i><i></i><i></i></span>
								</div>
								<div v-if="message.toolCalls?.length" class="assistant-tool-trace">
									<div class="assistant-tool-trace__header"><strong>调用链</strong><small>本次运行的能力状态</small></div>
									<div v-for="call in message.toolCalls" :key="call.call_id || call.tool" class="assistant-tool-trace__item">
										<span class="assistant-tool-trace__dot" :class="`is-${call.status || 'completed'}`"></span>
										<span class="assistant-tool-trace__tool">{{ call.tool }}</span>
										<el-tag size="small" effect="plain" :type="toolStatusType(call.status)">{{ toolStatusLabel(call.status) }}</el-tag>
										<small v-if="call.duration_ms !== undefined">{{ call.duration_ms }} ms</small>
									</div>
								</div>
								<div v-if="message.cards?.length" class="assistant-card-list">
									<template v-for="card in message.cards" :key="`${card.kind}-${card.id || card.source_code || card.title}`">
										<button
												v-if="card.kind !== 'knowledge_source' && card.kind !== 'page_capability'"
											class="assistant-result-card"
											:class="{ 'is-actionable': isActionableCard(card) }"
											:disabled="!isActionableCard(card)"
											@click="openCard(card)"
										>
											<span class="assistant-result-card__icon">{{ cardIcon(card.kind) }}</span>
											<span class="assistant-result-card__content">
												<strong>{{ cardTitle(card) }}</strong>
												<small>{{ cardSubtitle(card) }}</small>
											</span>
											<el-icon v-if="isActionableCard(card)"><ArrowRight /></el-icon>
										</button>
									</template>
								</div>
								<div v-if="pageCapabilityCards(message.cards).length" class="assistant-page-capabilities">
									<div class="assistant-mcp-results__header"><strong>当前页面能力</strong><small>页面上下文 · 权限目录 · 只读说明</small></div>
									<article v-for="card in pageCapabilityCards(message.cards)" :key="`page-capability-${card.id || card.title}`" class="assistant-page-capabilities__card">
										<strong>{{ card.title }}</strong>
										<div class="assistant-page-capabilities__summary"><el-tag size="small" type="info">控件 {{ card.summary?.controls || 0 }}</el-tag><el-tag size="small" type="success">只读 {{ card.summary?.readonly_controls || 0 }}</el-tag><el-tag size="small" type="warning">需确认 {{ card.summary?.confirm_controls || 0 }}</el-tag><el-tag size="small" type="primary">能力 {{ card.summary?.capabilities || 0 }}</el-tag></div>
										<div v-if="card.routes?.length" class="assistant-page-capabilities__list"><button v-for="item in card.routes" :key="item.code" type="button" @click.stop="usePrompt(item.prompt || `查看${item.title}`)"><strong>{{ item.title }}</strong><small>{{ item.description }} · {{ item.risk_level === 'readonly' ? '查询' : '生成计划' }}</small><el-icon><ArrowRight /></el-icon></button></div>
										<div v-if="card.controls?.length" class="assistant-page-capabilities__list"><span v-for="item in card.controls" :key="item.key"><strong>{{ item.name }}</strong><small>{{ item.role }} · {{ item.disabled ? '已禁用' : item.risk_level === 'readonly' ? '可定位' : '需确认' }}</small></span></div>
									</article>
								</div>
								<div v-if="mcpCards(message.cards).length" class="assistant-mcp-results">
									<div class="assistant-mcp-results__header"><strong>页面 MCP 结果</strong><small>只读页面诊断内容</small></div>
									<article v-for="card in mcpCards(message.cards)" :key="`mcp-${card.id || card.route_code || card.tool_code}`" class="assistant-mcp-result">
										<div class="assistant-mcp-result__title"><strong>{{ cardTitle(card) === 'browser_snapshot' ? '当前页面结构快照' : cardTitle(card) }}</strong><el-tag size="small" type="success">只读</el-tag></div>
										<pre>{{ card.content || 'MCP 已返回，但没有可展示的页面内容。请确认页面 MCP 已打开目标页面。' }}</pre>
									</article>
								</div>
								<div v-if="subsystemApiCards(message.cards).length" class="assistant-mcp-results assistant-subsystem-results">
									<div class="assistant-mcp-results__header"><strong>子系统 API 结果</strong><small>已审核 · GET · 只读</small></div>
									<article v-for="card in subsystemApiCards(message.cards)" :key="'subsystem-' + (card.id || card.route_code || card.capability_code)" class="assistant-mcp-result">
										<div class="assistant-mcp-result__title"><div><strong>{{ cardTitle(card) }}</strong><small class="assistant-subsystem-result__meta">{{ card.source || '子系统' }} · {{ card.capability_code || '未标识能力' }}</small></div><el-tag size="small" type="success">只读</el-tag></div>
										<pre>{{ prettyJson(card.data || card.content || {}) }}</pre>
									</article>
								</div>
								<div v-if="executionCards(message.cards).length" class="assistant-execution-receipts">
									<div class="assistant-execution-receipts__header"><strong>流程执行回执</strong><small>已记录，可按执行编号追溯</small></div>
									<article v-for="card in executionCards(message.cards)" :key="`execution-${card.id || card.action_code}`" class="assistant-execution-receipt">
										<div class="assistant-execution-receipt__head"><div><strong>{{ card.title || card.action_code }}</strong><small>{{ card.action_code }} · {{ card.executor_type || '受控执行' }}</small></div><el-tag size="small" :type="card.status === 'completed' ? 'success' : 'warning'">{{ card.status === 'completed' ? '已完成' : card.status || '已记录' }}</el-tag></div>
										<div class="assistant-execution-receipt__id">执行编号：<code>{{ card.id || '—' }}</code></div>
										<pre>{{ prettyJson(card.output || {}) }}</pre>
									</article>
								</div>
								<div v-if="knowledgeCards(message.cards).length" class="assistant-knowledge-sources">
									<div class="assistant-knowledge-sources__header">
										<div><strong>RAGFlow 来源</strong><small>点击来源查看完整片段与引用定位</small></div>
								<div class="assistant-knowledge-sources__actions"><el-tag size="small" type="info">只读引用</el-tag><el-button link type="primary" size="small" @click="openKnowledgeSource(knowledgeCards(message.cards)[0], 1)">查看首条</el-button></div>
									</div>
										<button v-for="(card, index) in knowledgeCards(message.cards)" :key="`knowledge-${card.id || index}`" type="button" class="assistant-knowledge-source" :aria-label="`查看第 ${index + 1} 条 RAGFlow 引用：${card.title}`" @click="openKnowledgeSource(card, index + 1)">
										<span class="assistant-knowledge-source__index">{{ String(index + 1).padStart(2, '0') }}</span>
										<div class="assistant-knowledge-source__body">
											<strong>{{ card.title }}</strong>
											<small>{{ card.dataset_name || '知识库' }} · {{ card.source || 'RAGFlow' }}{{ card.score ? ` · 相似度 ${Number(card.score).toFixed(2)}` : '' }}</small>
											<p>{{ card.snippet || '未返回片段摘要' }}</p>
										</div>
										<el-icon class="assistant-knowledge-source__arrow" aria-hidden="true"><ArrowRight /></el-icon>
									</button>
								</div>
								<div v-if="message.actionPlan?.steps?.length" class="assistant-action-plan">
									<div class="assistant-action-plan__header">
										<strong>安全执行计划</strong>
										<el-tag size="small" :type="message.actionPlan.requires_confirmation ? 'warning' : 'success'">{{ message.actionPlan.requires_confirmation ? '需确认' : '只读' }}</el-tag>
									</div>
									<div class="assistant-action-plan__title">{{ message.actionPlan.title }}</div>
									<ol>
										<li v-for="step in message.actionPlan.steps" :key="step.id">
											<span>{{ step.label }}</span>
											<small>{{ stepModeLabel(step.mode) }}</small>
										</li>
									</ol>
									<small class="assistant-action-plan__write">写入动作：{{ message.actionPlan.write_operations?.join('、') || '待确认' }}</small>
									<div v-if="actionPlanHasFields(message.actionPlan)" class="assistant-action-plan__actions">
										<el-button size="small" type="warning" plain @click="openActionInput(message.actionPlan)">进入参数填写</el-button>
										<small>{{ message.actionPlan.requires_confirmation ? '提交参数后仍需确认口令，不会直接执行' : '提交参数后仅执行只读调用' }}</small>
									</div>
								</div>
								<div v-if="message.draftPreview?.status === 'ready'" class="assistant-draft-preview">
									<div class="assistant-draft-preview__header">
										<strong>提交前草稿预览</strong>
										<el-tag size="small" type="info">未提交</el-tag>
									</div>
									<div v-for="line in message.draftPreview.lines" :key="`${line.supply_id}-${line.qty}`" class="assistant-draft-preview__line">
										<span>{{ line.name }}{{ line.spec ? `（${line.spec}）` : '' }}</span>
										<strong>{{ line.qty }} {{ line.unit }}</strong>
									</div>
									<div class="assistant-draft-preview__meta">
										<span>部门：{{ message.draftPreview.dept?.name || '本人默认部门' }}</span>
										<span>用途：{{ message.draftPreview.purpose || '未填写' }}</span>
									</div>
								</div>
								<div v-if="message.capabilityProbe" class="assistant-probe">
									<div class="assistant-probe__header">
										<div><strong>Agent 能力探测</strong><small>Dry-run · 只盘点，不执行外部工具</small></div>
										<el-tag size="small" type="success">安全模拟</el-tag>
									</div>
									<div class="assistant-probe__metrics">
										<div><strong>{{ message.capabilityProbe.summary.total }}</strong><span>总能力</span></div>
										<div class="is-success"><strong>{{ message.capabilityProbe.summary.available }}</strong><span>已可用</span></div>
										<div class="is-warning"><strong>{{ message.capabilityProbe.summary.guarded }}</strong><span>受控</span></div>
										<div class="is-muted"><strong>{{ message.capabilityProbe.summary.planned }}</strong><span>规划中</span></div>
									</div>
									<div class="assistant-probe__layers">
										<div v-for="layer in message.capabilityProbe.layers" :key="layer.code" class="assistant-probe-layer">
											<div class="assistant-probe-layer__title"><strong>{{ layer.label }}</strong><el-tag size="small" effect="plain">{{ layer.capability_count }} 项</el-tag></div>
											<small>{{ layer.description }}</small>
										</div>
									</div>
									<div class="assistant-probe__list">
										<div v-for="capability in message.capabilityProbe.capabilities" :key="capability.code" class="assistant-probe-item">
											<div class="assistant-probe-item__main"><strong>{{ capability.name }}</strong><small>{{ capability.layer_label }} · {{ capability.interface }}</small></div>
											<el-tag size="small" :type="probeStatusType(capability.status)" effect="light">{{ capability.status_label }}</el-tag>
										</div>
									</div>
									<div class="assistant-probe__safe"><span>模拟结果</span><strong>写入 {{ message.capabilityProbe.simulation.writes }} · 外部请求 {{ message.capabilityProbe.simulation.external_requests }} · 记忆写入 {{ message.capabilityProbe.simulation.memory_writes }}</strong></div>
								</div>
							</div>
						</div>
						<div v-if="!messages.length" class="assistant-empty">开始向你的门户助手提问</div>
					</div>

					<div class="assistant-chat__composer">
						<div v-if="knowledgeScope" class="assistant-knowledge-scope">
							<span>{{ knowledgeScope.chat_id ? `后续问题将交给“${knowledgeScope.chat_name || knowledgeScope.chat_id}”对话助手回答` : knowledgeScope.document_id ? `后续问题将限定在“${knowledgeScope.document_name || knowledgeScope.document_id}”文档内检索` : `后续问题将限定在“${knowledgeScope.dataset_name || knowledgeScope.dataset_id}”知识库内检索` }}</span>
							<div class="assistant-knowledge-scope__actions"><el-button v-if="knowledgeScope.document_id" link type="primary" size="small" @click="prepareDocumentSearch">文档内搜索</el-button><el-button link type="primary" size="small" @click="clearKnowledgeScope">清除范围</el-button></div>
						</div>
						<div class="assistant-prompts" aria-label="快捷问题">
							<button v-for="prompt in quickPrompts" :key="prompt" type="button" @click="usePrompt(prompt)">{{ prompt }}</button>
						</div>
						<div class="assistant-input-wrap">
							<el-input
								v-model="draft"
								class="assistant-input"
								type="textarea"
								:autosize="{ minRows: 2, maxRows: 5 }"
								maxlength="2000"
								show-word-limit
								placeholder="例如：我有哪些待办？找一下耗材相关系统。"
								aria-label="输入问题"
								@keydown.enter.exact.prevent="send"
							/>
							<div class="assistant-input-wrap__footer">
								<span>Enter 发送 · Shift + Enter 换行</span>
								<div>
									<el-button v-if="sending" type="danger" plain :icon="VideoPause" @click="stopRun">停止</el-button>
									<el-button v-else type="primary" :icon="Promotion" :disabled="!draft.trim()" @click="send">发送</el-button>
								</div>
							</div>
						</div>
					</div>
				</section>

				<aside class="assistant-side">
					<el-card shadow="never" class="assistant-side__card">
						<template #header><div class="assistant-side__title"><span>运行状态</span><el-icon><Connection /></el-icon></div></template>
						<div class="assistant-status-track">
							<div v-for="step in runtimeSteps" :key="step.key" class="assistant-status-step" :class="{ 'is-active': step.key === status, 'is-done': step.done }">
								<span class="assistant-status-step__dot"></span>
								<div><strong>{{ step.label }}</strong><small>{{ step.hint }}</small></div>
							</div>
						</div>
					</el-card>

					<el-card shadow="never" class="assistant-side__card">
						<template #header><div class="assistant-side__title"><span>当前可用能力</span><el-tag size="small" type="warning">受控</el-tag></div></template>
						<ul class="assistant-capability-list">
							<li><span class="assistant-capability-list__icon">T</span><div><strong>任务中心</strong><small>查询待办、发起和已办事项</small></div></li>
							<li><span class="assistant-capability-list__icon">S</span><div><strong>门户搜索</strong><small>按当前用户权限搜索系统和公告</small></div></li>
							<li><span class="assistant-capability-list__icon">M</span><div><strong>能力目录</strong><small>查看 SSO、待办和健康状态</small></div></li>
							<li><span class="assistant-capability-list__icon">P</span><div><strong>能力探测</strong><small>盘点感知、提纯、记忆和规划链路</small></div></li>
							<li><span class="assistant-capability-list__icon">F</span><div><strong>流程动作</strong><small>查看当前账号可用动作，按授权进入流程</small></div></li>
							<li><span class="assistant-capability-list__icon">C</span><div><strong>耗材提交</strong><small>确认后提交当前会话草稿</small></div></li>
									<li><span class="assistant-capability-list__icon">R</span><div><strong>RAGFlow 知识能力</strong><small>检索制度、查看可访问知识库和对话助手，并展示原始来源片段</small></div></li>
						</ul>
					</el-card>

					<el-alert class="assistant-side__notice" type="info" :closable="false" show-icon>
						<template #title>安全边界</template>
						当前执行权限范围内的查询，也支持只读检索 RAGFlow 知识片段；只有明确输入“确认提交耗材申请”后才会提交审批，不会自动审批、删除或修改已提交数据。
					</el-alert>
				</aside>
			</main>

			<el-drawer v-model="knowledgeDrawerVisible" :title="selectedKnowledgeCard?.kind === 'knowledge_document' ? 'RAGFlow 文档详情' : 'RAGFlow 来源详情'" direction="rtl" size="min(680px, 92vw)" append-to-body>
				<template #header>
					<div class="assistant-knowledge-drawer__header">
						<div><strong>{{ selectedKnowledgeCard?.kind === 'knowledge_document' ? 'RAGFlow 文档详情' : 'RAGFlow 来源详情' }}</strong><small>只读信息 · 内容来自当前用户可访问的知识库</small></div>
						<el-tag size="small" type="info">{{ selectedKnowledgeCard ? `引用 ${selectedKnowledgeCard.citation?.rank || '—'}` : '引用' }}</el-tag>
					</div>
				</template>
				<div v-if="selectedKnowledgeCard" class="assistant-knowledge-drawer">
					<div class="assistant-knowledge-drawer__title-row"><div><h2>{{ selectedKnowledgeCard.title }}</h2><p>{{ selectedKnowledgeCard.dataset_name || '知识库' }} · {{ selectedKnowledgeCard.source || 'RAGFlow' }}</p></div><div class="assistant-knowledge-drawer__actions"><el-button v-if="selectedKnowledgeCard.kind === 'knowledge_document'" type="primary" plain size="small" @click="previewKnowledgeDocument">查看文档片段</el-button><el-button plain size="small" :icon="CopyDocument" @click="copyKnowledgeSource(selectedKnowledgeCard)">复制片段</el-button></div></div>
					<el-descriptions :column="1" border size="small" class="assistant-knowledge-drawer__meta">
							<el-descriptions-item v-if="selectedKnowledgeCard.kind !== 'knowledge_document'" label="相似度">{{ selectedKnowledgeCard.score !== null && selectedKnowledgeCard.score !== undefined ? Number(selectedKnowledgeCard.score).toFixed(4) : '未返回' }}</el-descriptions-item>
							<el-descriptions-item v-if="selectedKnowledgeCard.kind !== 'knowledge_document'" label="引用序号">{{ selectedKnowledgeCard.citation?.rank || '—' }}</el-descriptions-item>
						<el-descriptions-item v-if="selectedKnowledgeCard.citation?.page" label="页码">{{ selectedKnowledgeCard.citation.page }}</el-descriptions-item>
						<el-descriptions-item v-if="selectedKnowledgeCard.citation?.document_id" label="文档 ID"><code>{{ selectedKnowledgeCard.citation.document_id }}</code></el-descriptions-item>
						<el-descriptions-item v-if="selectedKnowledgeCard.citation?.chunk_id" label="片段 ID"><code>{{ selectedKnowledgeCard.citation.chunk_id }}</code></el-descriptions-item>
						<el-descriptions-item v-if="selectedKnowledgeCard.citation?.position" label="原文位置">{{ formatCitationPosition(selectedKnowledgeCard.citation.position) }}</el-descriptions-item>
							<template v-if="selectedKnowledgeCard.kind === 'knowledge_document'">
								<el-descriptions-item label="文档类型">{{ selectedKnowledgeCard.metadata?.type || '未返回' }}</el-descriptions-item>
								<el-descriptions-item label="解析状态">{{ selectedKnowledgeCard.metadata?.run || '未返回' }}{{ selectedKnowledgeCard.metadata?.progress !== undefined ? ` · ${selectedKnowledgeCard.metadata.progress}%` : '' }}</el-descriptions-item>
								<el-descriptions-item label="片段数量">{{ selectedKnowledgeCard.metadata?.chunk_count ?? '未返回' }}</el-descriptions-item>
							</template>
					</el-descriptions>
					<el-alert v-if="selectedKnowledgeCard.kind !== 'knowledge_document' && selectedKnowledgeCard.score !== null && selectedKnowledgeCard.score !== undefined && Number(selectedKnowledgeCard.score) < 0.5" title="当前片段相关性较低，请先核对原文" type="warning" :closable="false" show-icon>
						相似度仅用于检索排序；如果问题与来源标题或内容不一致，建议换关键词或缩小检索范围。
					</el-alert>
					<div class="assistant-knowledge-drawer__section-head"><div><h3>{{ selectedKnowledgeCard.kind === 'knowledge_document' ? '文档摘要' : '完整检索片段' }}</h3><small>{{ selectedKnowledgeCard.kind === 'knowledge_document' ? '当前 MCP 只读取文档元数据，不读取或修改原文件内容' : '这是 DMS 本次回答实际使用的 RAGFlow 内容' }}</small></div><el-tag size="small" type="success">只读</el-tag></div>
					<pre class="assistant-knowledge-drawer__content">{{ selectedKnowledgeCard.content || selectedKnowledgeCard.snippet || 'RAGFlow 未返回可预览内容' }}</pre>
					<el-alert v-if="selectedKnowledgeCard.content_truncated" title="片段较长，当前预览已截取前 12000 个字符" type="warning" :closable="false" show-icon />
					<div class="assistant-knowledge-drawer__citation"><span>{{ selectedKnowledgeCard.kind === 'knowledge_document' ? '权限说明' : '引用说明' }}</span><p>{{ selectedKnowledgeCard.kind === 'knowledge_document' ? '当前文档目录遵循 RAGFlow MCP Token 的可访问范围。上传、删除、重新解析等写入操作尚未开放。' : '回答仅依据该次 RAGFlow 检索结果整理；相似度用于排序参考，不代表业务结论的绝对正确性。需要正式执行流程时，仍需回到业务表单和权限校验。' }}</p></div>
				</div>
			</el-drawer>

			<el-dialog v-model="actionInputDialogVisible" title="流程动作参数填写" width="620px" destroy-on-close>
				<el-alert title="参数会先回到当前会话" description="参数会经过输入 Schema 校验；需要写入的动作仍需输入动作确认口令，只读动作不会修改业务数据。" type="warning" :closable="false" show-icon />
				<el-form label-width="128px" class="assistant-action-input-form">
					<el-form-item v-for="field in actionInputFields" :key="field.name" :label="field.title" :required="field.required">
						<el-select v-if="field.options.length" v-model="actionInputValues[field.name]" :placeholder="field.description || `请选择${field.title}`" clearable>
							<el-option v-for="option in field.options" :key="String(option.value)" :label="option.label" :value="option.value" />
						</el-select>
						<el-input-number v-else-if="field.type === 'integer' || field.type === 'number'" v-model="actionInputValues[field.name]" :min="field.minimum" :max="field.maximum" :precision="field.type === 'integer' ? 0 : undefined" controls-position="right" />
						<el-switch v-else-if="field.type === 'boolean'" v-model="actionInputValues[field.name]" active-text="是" inactive-text="否" />
						<el-input v-else v-model="actionInputValues[field.name]" :type="field.multiline ? 'textarea' : 'text'" :autosize="field.multiline ? { minRows: 3, maxRows: 7 } : undefined" :placeholder="field.description || `请输入${field.title}`" clearable />
						<small v-if="field.description" class="assistant-action-input-form__hint">{{ field.description }}</small>
						<small v-if="field.type === 'object' || field.type === 'array'" class="assistant-action-input-form__hint">请输入合法 JSON。</small>
					</el-form-item>
				</el-form>
				<template #footer>
					<el-button @click="actionInputDialogVisible = false">取消</el-button>
					<el-button type="warning" :loading="actionInputSubmitting" @click="submitActionInput">提交参数并预览</el-button>
				</template>
			</el-dialog>
		</div>
	</div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue';
import { ElMessage } from 'element-plus';
import { ArrowLeft, ArrowRight, ChatDotRound, Connection, CopyDocument, Promotion, Refresh, VideoPause } from '@element-plus/icons-vue';
import { useRoute, useRouter } from 'vue-router';
import { AgentRunStalledError, cancelAgentRun, getAssistantRun, heartbeatAgentRun, sendAssistantMessage, streamAgentRunEvents, type AssistantActionPlan, type AssistantCapabilityProbe, type AssistantCard, type AssistantDraftPreview } from '/@/api/agentAssistant';
import type { AgentRunEvent, AgentRunStatus } from '/@/api/agentRuntime';
import type { PortalAppLink } from '/@/types/portalWidget';
import { ensureDynamicRoutes } from '/@/router';
import { launchPortalApp } from '/@/views/portalHome/widgets/appLaunch';

type ChatMessage = { id: string; role: 'assistant' | 'user'; content: string; createdAt: Date; cards?: AssistantCard[]; actionPlan?: AssistantActionPlan; draftPreview?: AssistantDraftPreview; capabilityProbe?: AssistantCapabilityProbe; toolCalls?: Array<{ call_id?: string; tool: string; status?: string; duration_ms?: number; upstream_status?: string }>; loading?: boolean };

const route = useRoute();
const router = useRouter();
const draft = ref('');
const sessionId = ref('');
const activeRunId = ref('');
const status = ref<AgentRunStatus | 'idle'>('idle');
const sending = ref(false);
const knowledgeDrawerVisible = ref(false);
const selectedKnowledgeCard = ref<AssistantCard | null>(null);
const actionInputDialogVisible = ref(false);
const actionInputSubmitting = ref(false);
const actionInputPlan = ref<AssistantActionPlan | null>(null);
const actionInputValues = reactive<Record<string, any>>({});
const messages = ref<ChatMessage[]>([
	{ id: 'welcome', role: 'assistant', content: '你好，我是 DMS 智能助手。你可以让我查待办、找系统、看公告、检索制度文档，或者了解当前哪些系统已经接入统一能力。', createdAt: new Date() },
]);
const messageListRef = ref<HTMLElement>();
const abortController = ref<AbortController>();
let heartbeatTimer: number | undefined;
const knowledgeScope = ref<{ dataset_id?: string; dataset_name?: string; document_id?: string; document_name?: string; chat_id?: string; chat_name?: string } | null>(null);

const quickPrompts = ['打开任务中心', '打开耗材库存', '我有哪些待办？', '查知识库里的耗材领用规定', '我能发起哪些流程？', '探测当前 Agent 能力', '找一下耗材相关系统'];
const SAFE_INTERNAL_PATHS = new Set([
	'/home',
	'/task-center',
	'/agent-assistant',
	'/agent-center',
	'/office_supply',
	'/office_supply_catalog',
	'/office_supply_requisition',
	'/flowTodo',
	'/gallery',
	'/gallery/index',
	'/gallery/manage',
	'/daily_tips/center',
	'/inform_notic/informNoticManage',
]);
const runtimeSteps = computed(() => [
	{ key: 'queued', label: '已接收', hint: '创建可追踪运行', done: ['running', 'completed', 'interrupted', 'failed'].includes(status.value) },
	{ key: 'running', label: '处理中', hint: '调用权限范围内能力', done: ['completed', 'interrupted', 'failed'].includes(status.value) },
	{ key: 'completed', label: '已完成', hint: '结果已回放到会话', done: status.value === 'completed' },
]);
const statusLabel = computed(() => ({ idle: '待命', queued: '排队中', running: '处理中', completed: '已完成', interrupted: '已停止', failed: '执行失败' } as Record<string, string>)[status.value]);
const statusType = computed(() => ({ idle: 'info', queued: 'warning', running: 'warning', completed: 'success', interrupted: 'info', failed: 'danger' } as Record<string, any>)[status.value]);
const activityLabel = computed(() => {
	if (status.value === 'running' || status.value === 'queued') return '正在处理你的问题…';
	if (status.value === 'completed') return '最近一次运行已完成';
	if (status.value === 'failed') return '最近一次运行未完成';
	return '权限范围内的门户助手';
});

function sleep(milliseconds: number) { return new Promise((resolve) => window.setTimeout(resolve, milliseconds)); }
function formatTime(value: Date) { return value.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' }); }
function cardIcon(kind: string) { return ({ task: '待', app: '系', bulletin: '告', source: '能', draft: '草', supply: '库', requisition: '单', navigation: '↗', navigation_suggestion: '↗', page_capability: '能', page_control: '点', page_data: '数', process_action: '流', process_action_execution: '✓', mcp_result: '页', subsystem_api_result: 'API', knowledge_source: '知', knowledge_dataset: '库', knowledge_chat: '聊', knowledge_document: '文', gallery_album: '册', gallery_image: '图' } as Record<string, string>)[kind] || '•'; }
function probeStatusType(status: string) { return ({ available: 'success', guarded: 'warning', planned: 'info', blocked: 'danger' } as Record<string, any>)[status] || 'info'; }
function toolStatusLabel(status?: string) { return ({ completed: '已完成', denied: '已拒绝', failed: '失败', started: '进行中' } as Record<string, string>)[status || ''] || '已处理'; }
function toolStatusType(status?: string) { return ({ completed: 'success', denied: 'warning', failed: 'danger', started: 'info' } as Record<string, any>)[status || ''] || 'info'; }
function cardTitle(card: AssistantCard) { return card.title || card.name || card.source_code || '未命名结果'; }
function knowledgeCards(cards?: AssistantCard[]) { return (cards || []).filter((card) => card.kind === 'knowledge_source'); }
function executionCards(cards?: AssistantCard[]) { return (cards || []).filter((card) => card.kind === 'process_action_execution'); }
function mcpCards(cards?: AssistantCard[]) { return (cards || []).filter((card) => card.kind === 'mcp_result'); }
function subsystemApiCards(cards?: AssistantCard[]) { return (cards || []).filter((card) => card.kind === 'subsystem_api_result'); }
function pageCapabilityCards(cards?: AssistantCard[]) { return (cards || []).filter((card) => card.kind === 'page_capability'); }
function prettyJson(value: unknown) { const text = JSON.stringify(value || {}, null, 2); return text.length > 4000 ? `${text.slice(0, 3997)}...` : text; }
const actionInputFields = computed(() => {
	const schema = actionInputPlan.value?.input_schema;
	const properties = schema?.properties && typeof schema.properties === 'object' ? schema.properties : {};
	const required = new Set(Array.isArray(schema?.required) ? schema.required.map(String) : []);
	return Object.entries(properties).slice(0, 30).map(([name, raw]) => {
		const field = raw && typeof raw === 'object' ? raw as Record<string, any> : {};
		return {
			name,
			title: String(field.title || name),
			description: String(field.description || ''),
			required: required.has(name),
			type: String(field.type || 'string'),
			minimum: typeof field.minimum === 'number' ? field.minimum : undefined,
			maximum: typeof field.maximum === 'number' ? field.maximum : undefined,
			multiline: field.format === 'textarea' || field.multiline === true || field.type === 'object' || field.type === 'array',
			options: Array.isArray(field.enum) ? field.enum.slice(0, 50).map((value: unknown) => ({ label: String(value), value })) : [],
		};
	});
});
function actionPlanHasFields(plan?: AssistantActionPlan | null) {
	const properties = plan?.input_schema?.properties;
	return Boolean(properties && typeof properties === 'object' && Object.keys(properties).length);
}
function openActionInput(plan?: AssistantActionPlan | null) {
	if (!plan) return;
	actionInputPlan.value = plan;
	Object.keys(actionInputValues).forEach((key) => delete actionInputValues[key]);
	for (const field of actionInputFields.value) actionInputValues[field.name] = field.type === 'string' ? '' : undefined;
	actionInputDialogVisible.value = true;
}
function hasActionInputValue(value: unknown) {
	return value !== undefined && value !== null && (typeof value === 'boolean' || String(value).trim() !== '');
}
function parseActionInputValue(value: unknown, type: string): unknown {
	if (!hasActionInputValue(value)) return '';
	if (type === 'integer') return typeof value === 'number' ? Math.trunc(value) : Number.parseInt(String(value), 10);
	if (type === 'number') return typeof value === 'number' ? value : Number(value);
	if (type === 'boolean') return typeof value === 'boolean' ? value : ['true', '1', '是', '是的', 'yes'].includes(String(value).trim().toLowerCase());
	if (type === 'object' || type === 'array') {
		try { return JSON.parse(String(value)); } catch { return value; }
	}
	return value;
}
async function submitActionInput() {
	const plan = actionInputPlan.value;
	if (!plan) return;
	const missing = actionInputFields.value.filter((field) => field.required && !hasActionInputValue(actionInputValues[field.name]));
	if (missing.length) {
		ElMessage.warning(`请补充：${missing.map((item) => item.title).join('、')}`);
		return;
	}
	const input = Object.fromEntries(actionInputFields.value
		.filter((field) => hasActionInputValue(actionInputValues[field.name]))
		.map((field) => [field.name, parseActionInputValue(actionInputValues[field.name], field.type)]));
	actionInputSubmitting.value = true;
	actionInputDialogVisible.value = false;
	draft.value = `执行动作 ${plan.action_code} 参数：${JSON.stringify(input)}`;
	try { await send(); } finally { actionInputSubmitting.value = false; }
}
function formatCitationPosition(position: unknown) { return Array.isArray(position) ? position.join(', ') : String(position || '未返回'); }
function openKnowledgeSource(card: AssistantCard, fallbackRank?: number) {
	selectedKnowledgeCard.value = {
		...card,
		citation: {
			...(card.citation || {}),
			rank: card.citation?.rank || fallbackRank,
		},
	};
	knowledgeDrawerVisible.value = true;
}
async function copyKnowledgeSource(card: AssistantCard) {
	const content = String(card.content || card.snippet || '').trim();
	if (!content) return;
	try {
		await navigator.clipboard.writeText(content);
		ElMessage.success('引用片段已复制');
	} catch { ElMessage.warning('当前浏览器不允许直接复制，请手动选择文本'); }
}
function cardSubtitle(card: AssistantCard) {
	if (card.kind === 'task') return `${card.source || '任务'} · ${card.status_label || '状态未知'}`;
	if (card.kind === 'app') return `${card.system_code || '应用'} · ${card.verification_status || '待确认'}`;
	if (card.kind === 'bulletin') return card.publish_at ? new Date(card.publish_at).toLocaleDateString('zh-CN') : '公告';
	if (card.kind === 'draft') return `${card.status_label || '待提交'} · 可继续编辑`;
	if (card.kind === 'supply') return `${card.stock_status_label || '库存未知'} · ${card.quantity ?? 0} ${card.unit || ''}${card.spec ? ` · ${card.spec}` : ''}`;
	if (card.kind === 'requisition') return `${card.status_label || '状态未知'} · ${card.purpose || '耗材领用申请'}`;
	if (card.kind === 'navigation') return `${card.target?.path || 'DMS 页面'} · 点击进入`;
	if (card.kind === 'navigation_suggestion') return `智能匹配 · 相似度 ${Math.round(Number(card.match_score || 0) * 100)}% · 点击确认`;
	if (card.kind === 'page_control') return `${card.status === 'ready' ? '已定位' : '未执行'} · ${card.control_name || card.title || '页面控件'}`;
	if (card.kind === 'page_data') return `当前页面快照 · ${card.readonly ? '只读' : '页面数据'}`;
	if (card.kind === 'page_capability') return `当前页面能力 · 控件 ${card.summary?.controls || 0} · 已登记能力 ${card.summary?.capabilities || 0}`;
	if (card.kind === 'process_action') return `${card.action_kind || '流程动作'} · ${card.risk_level || '需授权'} · ${card.executor_type || '受控执行'}`;
	if (card.kind === 'process_action_execution') return `${card.status === 'completed' ? '已完成' : card.status || '已记录'} · ${card.executor_type || '受控执行'}`;
	if (card.kind === 'mcp_result') return `${card.source || '页面 MCP'} · 只读诊断结果`;
	if (card.kind === 'subsystem_api_result') return [card.source || '子系统', 'GET 只读结果'].join(' · ');
	if (card.kind === 'knowledge_dataset') {
		const documentCount = card.metadata?.document_count ?? card.metadata?.doc_count;
		return `${card.catalog_type || '知识库'} · ${documentCount !== undefined ? `${documentCount} 个文档 · ` : ''}${card.description || '点击后限定范围检索'}`;
	}
	if (card.kind === 'knowledge_chat') return `${card.catalog_type || '对话助手'} · ${card.description || '当前令牌可访问'}`;
	if (card.kind === 'knowledge_document') return `${card.metadata?.type || '文档'} · ${card.metadata?.chunk_count ?? 0} 个片段 · ${card.metadata?.run || '解析状态未知'}`;
	if (card.kind === 'gallery_album') return `图库相册 · ${card.metadata?.image_count ?? 0} 张图片 · 点击进入`;
	if (card.kind === 'gallery_image') return `图库图片 · ${card.album_name || '未命名相册'} · 点击查看`;
	const ready = (card.capabilities || []).filter((item: any) => item.status === 'ready').length;
	return `${ready} 项能力已就绪`;
}
function isActionableCard(card: AssistantCard) {
	if (card.kind === 'app') return Boolean(card.url || card.iam_target_system_id);
	if (card.kind === 'navigation' || card.kind === 'navigation_suggestion') return isSafeInternalTarget(card.target);
	if (card.kind === 'process_action') return Boolean(card.action_code);
	if (card.kind === 'knowledge_dataset') return Boolean(card.scope?.dataset_id || card.id);
	if (card.kind === 'knowledge_chat') return Boolean(card.id);
	if (card.kind === 'knowledge_document') return true;
	if (card.kind === 'gallery_album' || card.kind === 'gallery_image') return isSafeInternalTarget(card.target);
	return ['task', 'draft', 'supply', 'requisition'].includes(card.kind) && isSafeInternalTarget(card.target);
}
function isSafeInternalTarget(target: any) {
	const path = String(target?.path || '');
	// The backend route catalog is the source of truth for newly added menus.
	// Keep the local list only as a compatibility fallback for built-in aliases
	// returned by older backend versions that do not carry `authorized` yet.
	const isBackendAuthorized = target?.authorized === true;
	return (SAFE_INTERNAL_PATHS.has(path) || isBackendAuthorized) && path.startsWith('/') && !path.includes('://') && !path.startsWith('//');
}
function stepModeLabel(mode: string) {
	return ({ server_read: '权限查询', draft_only: '本地草稿', user_review: '用户预览', user_confirm: '等待确认', write_after_confirmation: '确认后写入', audit: '审计记录', clarify: '需要补充' } as Record<string, string>)[mode] || mode;
}

function usePrompt(prompt: string) { draft.value = prompt; void send(); }

function isQueueUnavailable(error: any) {
	const statusCode = Number(error?.response?.status || error?.status || 0);
	const apiCode = Number(error?.response?.data?.code || error?.code || 0);
	const detail = String(error?.response?.data?.msg || error?.msg || error?.message || '');
	return apiCode === 5030 || (statusCode === 503 && detail.includes('队列'));
}

function appendAssistantText(text: string) {
	const current = messages.value[messages.value.length - 1];
	if (!current || current.role !== 'assistant') return;
	current.content += text;
	current.loading = false;
}

async function createAssistantRun(message: string) {
	try {
		return (await sendAssistantMessage({
			message,
			session_id: sessionId.value || undefined,
			request_id: `portal-${Date.now()}`,
			deadline_seconds: 120,
			background: true,
			notifyError: false,
			knowledge_scope: knowledgeScope.value,
		})).data;
	} catch (error: any) {
		// 本机没有 Celery/Redis 时，后台入队会返回 5030。改走同一个
		// Agent Runtime 的同步路径，仍然会落库运行事件并支持 SSE 回放。
		if (!isQueueUnavailable(error)) throw error;
		status.value = 'running';
		return (await sendAssistantMessage({
			message,
			session_id: sessionId.value || undefined,
			request_id: `portal-sync-${Date.now()}`,
			deadline_seconds: 120,
			background: false,
			knowledge_scope: knowledgeScope.value,
		})).data;
	}
}

async function handleEvent(event: AgentRunEvent) {
	if (event.event_type === 'run.running') status.value = 'running';
	if (event.event_type === 'tool.call') status.value = 'running';
	if (event.event_type === 'output.delta') {
		appendAssistantText(String(event.payload?.text || ''));
		await nextTick();
		messageListRef.value?.scrollTo({ top: messageListRef.value.scrollHeight, behavior: 'smooth' });
		await sleep(28);
	}
	if (event.event_type === 'run.completed') status.value = 'completed';
	if (event.event_type === 'run.interrupted') status.value = 'interrupted';
	if (event.event_type === 'run.failed') status.value = 'failed';
}

async function send() {
	const message = draft.value.trim();
	if (!message || sending.value) return;
	draft.value = '';
	messages.value.push({ id: `user-${Date.now()}`, role: 'user', content: message, createdAt: new Date() });
	messages.value.push({ id: `assistant-${Date.now()}`, role: 'assistant', content: '', createdAt: new Date(), loading: true });
	sending.value = true;
	status.value = 'queued';
	abortController.value = new AbortController();
	try {
		let run = await createAssistantRun(message);
		sessionId.value = run.session_id || sessionId.value;
		activeRunId.value = run.run_id;
		status.value = run.status;
		window.clearInterval(heartbeatTimer);
		heartbeatTimer = window.setInterval(() => {
			if (activeRunId.value && status.value === 'running') void heartbeatAgentRun(activeRunId.value).catch(() => {});
		}, 25000);
		// 同步路径已经把完整结果和终态事件一并写入数据库，不再等待一次
		// SSE 长连接；后台队列路径仍然通过 SSE 增量回放。
		if (!['completed', 'interrupted', 'failed'].includes(String(run.status))) {
			try {
				await streamAgentRunEvents(run.run_id, 0, handleEvent, abortController.value.signal);
			} catch (error: any) {
				if (!(error instanceof AgentRunStalledError) && error?.code !== 'AGENT_RUN_STALLED') throw error;
				// A broker can accept a message even when no worker is consuming it.
				// Cancel the orphaned run before using the synchronous path so a late
				// worker cannot execute the same request twice.
				await cancelAgentRun(run.run_id, 'background_worker_unavailable');
				status.value = 'running';
				run = (await sendAssistantMessage({
					message,
					session_id: sessionId.value || undefined,
					request_id: `portal-sync-fallback-${Date.now()}`,
					deadline_seconds: 120,
					background: false,
					notifyError: false,
					knowledge_scope: knowledgeScope.value,
				})).data;
				activeRunId.value = run.run_id;
				status.value = run.status;
			}
		}
		const finalResponse = await getAssistantRun(run.run_id);
		const finalRun = finalResponse.data;
		status.value = finalRun.status;
		const current = messages.value[messages.value.length - 1];
		if (current && finalRun.result?.cards?.length) current.cards = finalRun.result.cards;
		if (current && finalRun.result?.action_plan) current.actionPlan = finalRun.result.action_plan;
		if (current && finalRun.result?.draft_preview) current.draftPreview = finalRun.result.draft_preview;
		if (current && finalRun.result?.capability_probe) current.capabilityProbe = finalRun.result.capability_probe;
		if (current && finalRun.result?.execution?.tool_calls?.length) current.toolCalls = finalRun.result.execution.tool_calls;
		if (current && !current.content) current.content = finalRun.result?.answer || '运行已结束，但没有返回可展示内容。';
		if (current) current.loading = false;
		const navigationCard = (finalRun.result?.cards || []).find((card: AssistantCard) => card.kind === 'navigation');
		if (navigationCard) await openCard(navigationCard);
	} catch (error: any) {
		if (error?.name === 'AbortError') return;
		status.value = 'failed';
		const current = messages.value[messages.value.length - 1];
		if (current) { current.loading = false; current.content = '这次查询没有完成，请稍后重试。'; }
		ElMessage.error(error?.message || '智能助手暂时不可用');
	} finally {
		sending.value = false;
		window.clearInterval(heartbeatTimer);
		heartbeatTimer = undefined;
		await nextTick();
		messageListRef.value?.scrollTo({ top: messageListRef.value.scrollHeight, behavior: 'smooth' });
	}
}

async function stopRun() {
	if (!activeRunId.value) return;
	abortController.value?.abort();
	try { await cancelAgentRun(activeRunId.value, 'user_cancelled'); } catch { /* The run may already be terminal. */ }
	status.value = 'interrupted';
	const current = messages.value[messages.value.length - 1];
	if (current) { current.loading = false; current.content = current.content || '已停止本次运行。'; }
	sending.value = false;
}

function resetConversation() {
	abortController.value?.abort();
	sessionId.value = '';
	activeRunId.value = '';
	status.value = 'idle';
	knowledgeScope.value = null;
	messages.value = [{ id: `welcome-${Date.now()}`, role: 'assistant', content: '已开启新会话。你可以问我待办、系统、公告、制度文档和统一能力。', createdAt: new Date() }];
	draft.value = '';
}

async function openCard(card: AssistantCard) {
	if (card.kind === 'process_action') {
		draft.value = card.prompt || `生成“${card.title || card.action_code}”的安全执行计划（动作编码：${card.action_code}）`;
		void send();
		return;
	}
	if (card.kind === 'knowledge_dataset') {
		knowledgeScope.value = {
			dataset_id: String(card.scope?.dataset_id || card.id),
			dataset_name: String(card.scope?.dataset_name || card.title || ''),
		};
		draft.value = '';
		ElMessage.success(`已选中知识库“${card.title || card.id}”，请输入问题继续检索`);
		return;
	}
	if (card.kind === 'knowledge_document') {
		knowledgeScope.value = {
			dataset_id: String(card.scope?.dataset_id || knowledgeScope.value?.dataset_id || ''),
			dataset_name: String(card.scope?.dataset_name || knowledgeScope.value?.dataset_name || ''),
			document_id: String(card.id || ''),
			document_name: String(card.title || ''),
		};
		openKnowledgeSource({
			...card,
			content: card.description || 'RAGFlow 未返回文档摘要',
			citation: { document_id: card.id, dataset_id: card.scope?.dataset_id },
		});
		return;
	}
	if (card.kind === 'knowledge_chat') {
		knowledgeScope.value = {
			chat_id: String(card.id || ''),
			chat_name: String(card.title || ''),
		};
		draft.value = '';
		ElMessage.success(`已选中对话助手“${card.title || card.id}”，请输入问题`);
		return;
	}
	if (card.kind === 'app') {
		launchPortalApp(card as PortalAppLink, router);
		return;
	}
	if (card.target?.path && isSafeInternalTarget(card.target)) {
		await ensureDynamicRoutes(false);
		await router.push({ path: card.target.path, query: card.target.query });
	}
}

function previewKnowledgeDocument() {
	const card = selectedKnowledgeCard.value;
	if (!card || card.kind !== 'knowledge_document') return;
	knowledgeDrawerVisible.value = false;
	draft.value = '查看当前文档内容';
	void send();
}

function prepareDocumentSearch() {
	draft.value = '在当前文档中搜索：';
	ElMessage.info('请输入关键词后发送，结果只来自当前文档');
}

function clearKnowledgeScope() {
	knowledgeScope.value = null;
	ElMessage.info('已清除知识库、文档和对话助手范围，后续检索将使用默认范围');
}

onMounted(() => {
	const actionCode = String(route.query.action_code || '').trim();
	if (!actionCode) return;
	const actionTitle = String(route.query.action_title || actionCode).trim();
	draft.value = `生成“${actionTitle}”的安全执行计划（动作编码：${actionCode}）`;
});

onBeforeUnmount(() => { abortController.value?.abort(); window.clearInterval(heartbeatTimer); });
</script>

<style scoped>
.assistant-page { min-height: 100%; background: radial-gradient(circle at 88% 8%, rgb(43 124 255 / 9%), transparent 28%), var(--dms-page-bg, #f4f7fb); }
.assistant-shell { max-width: 1320px; margin: 0 auto; }
.assistant-header { display: flex; align-items: flex-start; justify-content: space-between; gap: 24px; margin-bottom: 22px; }
.assistant-header__identity { display: flex; align-items: flex-start; gap: 14px; }
.assistant-header__back { margin-top: 7px; padding: 8px; }
.assistant-header__mark { display: grid; flex: none; width: 44px; height: 44px; place-items: center; border-radius: 14px; background: linear-gradient(145deg, #246bfe, #58b7ff); box-shadow: 0 10px 24px rgb(36 107 254 / 20%); color: #fff; font-size: 22px; }
.assistant-header__eyebrow { margin: 0 0 7px; color: var(--el-color-primary); font-size: 11px; font-weight: 800; letter-spacing: .15em; text-transform: uppercase; }
.assistant-header h1 { margin: 0; color: var(--el-text-color-primary); font-size: 30px; letter-spacing: -.02em; }
.assistant-header__intro { max-width: 640px; margin: 8px 0 0; color: var(--el-text-color-secondary); font-size: 13px; line-height: 1.65; }
.assistant-header__actions { display: flex; align-items: center; gap: 10px; padding-top: 7px; }
.assistant-layout { display: grid; grid-template-columns: minmax(0, 1fr) 320px; align-items: start; gap: 18px; }
.assistant-chat, .assistant-side__card, .assistant-side__notice { border: 1px solid var(--el-border-color-light); border-radius: 16px; background: var(--el-bg-color); box-shadow: 0 12px 34px rgb(31 63 104 / 5%); }
.assistant-chat { display: flex; min-height: min(720px, calc(100vh - 190px)); flex-direction: column; overflow: hidden; }
.assistant-chat__bar { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 17px 20px; border-bottom: 1px solid var(--el-border-color-lighter); }
.assistant-chat__bar-actions { display: flex; align-items: center; justify-content: flex-end; flex-wrap: wrap; gap: 7px; }
.assistant-chat__bar strong, .assistant-chat__bar span { display: block; }
.assistant-chat__bar strong { color: var(--el-text-color-primary); font-size: 14px; }
.assistant-chat__bar span { margin-top: 4px; color: var(--el-text-color-secondary); font-size: 12px; }
.assistant-chat__messages { flex: 1; min-height: 360px; max-height: calc(100vh - 455px); overflow: auto; padding: 22px 20px; }
.assistant-message { display: flex; max-width: 86%; gap: 10px; margin-bottom: 22px; }
.assistant-message--user { margin-left: auto; flex-direction: row-reverse; }
.assistant-message__avatar { display: grid; flex: none; width: 30px; height: 30px; place-items: center; border-radius: 10px; background: #eaf1ff; color: var(--el-color-primary); font-size: 11px; font-weight: 800; }
.assistant-message--user .assistant-message__avatar { background: #eaf6ed; color: #25804a; }
.assistant-message__body { min-width: 0; }
.assistant-message__meta { display: flex; align-items: center; gap: 9px; margin: 1px 2px 6px; color: var(--el-text-color-secondary); font-size: 11px; }
.assistant-message--user .assistant-message__meta { justify-content: flex-end; }
.assistant-message__meta strong { color: var(--el-text-color-regular); }
.assistant-message__bubble { padding: 12px 14px; border: 1px solid var(--el-border-color-lighter); border-radius: 4px 14px 14px 14px; background: #f7faff; color: var(--el-text-color-primary); font-size: 14px; line-height: 1.7; white-space: pre-wrap; word-break: break-word; }
.assistant-message--user .assistant-message__bubble { border-color: #cfe0ff; border-radius: 14px 4px 14px 14px; background: #edf4ff; }
.assistant-message__bubble.is-loading { min-width: 54px; }
.assistant-tool-trace { display: grid; gap: 7px; margin-top: 9px; padding: 10px 11px; border: 1px solid #e3eaf3; border-radius: 10px; background: #fbfcfe; }
.assistant-tool-trace__header { display: flex; align-items: baseline; gap: 8px; color: var(--el-text-color-primary); }.assistant-tool-trace__header strong { font-size: 11px; }.assistant-tool-trace__header small { color: var(--el-text-color-secondary); font-size: 10px; }
.assistant-tool-trace__item { display: flex; align-items: center; gap: 7px; min-width: 0; padding-top: 6px; border-top: 1px solid var(--el-border-color-lighter); color: var(--el-text-color-secondary); font-size: 10px; }.assistant-tool-trace__dot { flex: none; width: 6px; height: 6px; border-radius: 50%; background: var(--el-color-success); }.assistant-tool-trace__dot.is-denied { background: var(--el-color-warning); }.assistant-tool-trace__dot.is-failed { background: var(--el-color-danger); }.assistant-tool-trace__dot.is-started { background: var(--el-color-primary); }.assistant-tool-trace__tool { min-width: 0; flex: 1; overflow: hidden; color: var(--el-text-color-regular); text-overflow: ellipsis; white-space: nowrap; }
.assistant-typing { display: inline-flex; align-items: center; gap: 4px; height: 18px; }
.assistant-typing i { width: 5px; height: 5px; border-radius: 50%; background: var(--el-color-primary); animation: assistant-blink 1s infinite ease-in-out; }
.assistant-typing i:nth-child(2) { animation-delay: .15s; }.assistant-typing i:nth-child(3) { animation-delay: .3s; }
@keyframes assistant-blink { 0%, 80%, 100% { opacity: .28; transform: translateY(0); } 40% { opacity: 1; transform: translateY(-3px); } }
.assistant-card-list { display: grid; gap: 7px; margin-top: 9px; }
.assistant-execution-receipts { display: grid; gap: 8px; margin-top: 10px; padding: 12px 13px; border: 1px solid #cde8d7; border-radius: 12px; background: #f7fcf8; }
.assistant-execution-receipts__header, .assistant-execution-receipt__head { display: flex; align-items: center; justify-content: space-between; gap: 10px; }.assistant-execution-receipts__header strong { color: #176b3a; font-size: 12px; }.assistant-execution-receipts__header small, .assistant-execution-receipt__head small { color: var(--el-text-color-secondary); font-size: 10px; }.assistant-execution-receipt { padding-top: 9px; border-top: 1px solid #e0eee4; }.assistant-execution-receipt__head > div { min-width: 0; }.assistant-execution-receipt__head strong, .assistant-execution-receipt__head small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }.assistant-execution-receipt__head small { margin-top: 3px; }.assistant-execution-receipt__id { margin-top: 7px; color: var(--el-text-color-secondary); font-size: 10px; }.assistant-execution-receipt pre { max-height: 180px; margin: 8px 0 0; padding: 9px; overflow: auto; border-radius: 8px; background: #fff; color: var(--el-text-color-regular); font: 11px/1.55 var(--el-font-family); white-space: pre-wrap; word-break: break-word; }
.assistant-mcp-results { display: grid; gap: 8px; margin-top: 10px; padding: 12px 13px; border: 1px solid #d9e4f5; border-radius: 12px; background: #f8fbff; }
.assistant-mcp-results__header { display: flex; align-items: center; justify-content: space-between; gap: 10px; }.assistant-mcp-results__header strong { color: var(--el-text-color-primary); font-size: 12px; }.assistant-mcp-results__header small { color: var(--el-text-color-secondary); font-size: 10px; }
.assistant-mcp-result { border-top: 1px solid #e3ebf7; }.assistant-mcp-result__title { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding-top: 8px; color: var(--el-text-color-primary); font-size: 11px; }.assistant-mcp-result pre { max-height: 360px; margin: 7px 0 0; padding: 10px; overflow: auto; border-radius: 8px; background: #fff; color: var(--el-text-color-regular); font: 11px/1.55 ui-monospace, SFMono-Regular, Consolas, monospace; white-space: pre-wrap; word-break: break-word; }
.assistant-subsystem-results { border-color: #dcefe6; background: #f7fcf9; }.assistant-subsystem-result__meta { display: block; margin-top: 3px; color: var(--el-text-color-secondary); font-size: 10px; font-weight: 400; }
.assistant-page-capabilities { display: grid; gap: 8px; margin-top: 10px; padding: 12px 13px; border: 1px solid #d8d7f4; border-radius: 12px; background: #fbfaff; }.assistant-page-capabilities__card { display: grid; gap: 9px; padding-top: 9px; border-top: 1px solid #e8e5f8; color: var(--el-text-color-primary); font-size: 12px; }.assistant-page-capabilities__summary { display: flex; flex-wrap: wrap; gap: 6px; }.assistant-page-capabilities__list { display: grid; gap: 6px; }.assistant-page-capabilities__list button { display: grid; gap: 2px; position: relative; width: 100%; padding: 7px 28px 7px 9px; border: 1px solid #e9e6f8; border-radius: 8px; background: #fff; color: var(--el-text-color-primary); cursor: pointer; text-align: left; }.assistant-page-capabilities__list button:hover { border-color: var(--el-color-primary-light-5); background: #f7f8ff; }.assistant-page-capabilities__list button .el-icon { position: absolute; top: 50%; right: 9px; color: var(--el-color-primary); transform: translateY(-50%); }.assistant-page-capabilities__list small { color: var(--el-text-color-secondary); font-size: 10px; line-height: 1.45; }
.assistant-action-plan { margin-top: 10px; padding: 13px 14px; border: 1px solid #f0d8a8; border-radius: 12px; background: #fffaf0; color: var(--el-text-color-primary); }
.assistant-action-plan__header { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.assistant-action-plan__title { margin-top: 9px; font-size: 13px; font-weight: 700; }
.assistant-action-plan ol { display: grid; gap: 7px; margin: 10px 0 9px; padding-left: 20px; font-size: 12px; line-height: 1.45; }
.assistant-action-plan li { padding-left: 2px; }
.assistant-action-plan li small { display: block; margin-top: 2px; color: #a16b18; font-size: 11px; }
.assistant-action-plan__write { display: block; color: var(--el-text-color-secondary); font-size: 11px; line-height: 1.5; }
.assistant-action-plan__actions { display: flex; align-items: center; gap: 8px; margin-top: 10px; }
.assistant-action-plan__actions small { color: var(--el-text-color-secondary); font-size: 10px; }
.assistant-action-input-form { margin-top: 16px; }
.assistant-action-input-form__hint { display: block; margin-top: 4px; color: var(--el-text-color-secondary); font-size: 10px; line-height: 1.4; }
.assistant-draft-preview { display: grid; gap: 9px; margin-top: 10px; padding: 13px 14px; border: 1px solid #cfe0ff; border-radius: 12px; background: #f7faff; }
.assistant-draft-preview__header { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.assistant-draft-preview__line { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding-bottom: 8px; border-bottom: 1px solid var(--el-border-color-lighter); color: var(--el-text-color-primary); font-size: 12px; }
.assistant-draft-preview__line strong { color: var(--el-color-primary); white-space: nowrap; }
.assistant-draft-preview__meta { display: grid; gap: 3px; color: var(--el-text-color-secondary); font-size: 11px; line-height: 1.45; }
.assistant-probe { display: grid; gap: 11px; margin-top: 10px; padding: 14px; border: 1px solid #cde8d7; border-radius: 13px; background: linear-gradient(180deg, #fbfffc, #f5fbf7); }
.assistant-probe__header, .assistant-probe-layer__title, .assistant-probe-item { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.assistant-probe__header strong, .assistant-probe__header small { display: block; }
.assistant-probe__header strong { color: #176b3a; font-size: 13px; }
.assistant-probe__header small { margin-top: 3px; color: var(--el-text-color-secondary); font-size: 11px; }
.assistant-probe__metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 7px; }
.assistant-probe__metrics > div { padding: 8px 7px; border: 1px solid #e0ece4; border-radius: 9px; background: #fff; text-align: center; }
.assistant-probe__metrics strong, .assistant-probe__metrics span { display: block; }
.assistant-probe__metrics strong { color: var(--el-text-color-primary); font-size: 18px; line-height: 1; }
.assistant-probe__metrics span { margin-top: 5px; color: var(--el-text-color-secondary); font-size: 10px; }
.assistant-probe__metrics .is-success strong { color: var(--el-color-success); }.assistant-probe__metrics .is-warning strong { color: var(--el-color-warning); }.assistant-probe__metrics .is-muted strong { color: var(--el-text-color-secondary); }
.assistant-probe__layers { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px; }
.assistant-probe-layer { padding: 9px 10px; border-radius: 9px; background: rgb(255 255 255 / 82%); }
.assistant-probe-layer__title strong { color: var(--el-text-color-primary); font-size: 11px; }.assistant-probe-layer small { display: block; margin-top: 5px; color: var(--el-text-color-secondary); font-size: 10px; line-height: 1.45; }
.assistant-probe__list { display: grid; max-height: 250px; gap: 5px; overflow: auto; padding-right: 3px; }
.assistant-probe-item { padding: 8px 9px; border-top: 1px solid #e5efe8; }.assistant-probe-item__main { min-width: 0; }.assistant-probe-item__main strong, .assistant-probe-item__main small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }.assistant-probe-item__main strong { color: var(--el-text-color-primary); font-size: 11px; }.assistant-probe-item__main small { margin-top: 3px; color: var(--el-text-color-secondary); font-size: 10px; }
.assistant-probe__safe { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding-top: 4px; color: #176b3a; font-size: 10px; }.assistant-probe__safe strong { font-weight: 600; text-align: right; }
.assistant-result-card { display: flex; width: 100%; align-items: center; gap: 10px; padding: 10px 12px; border: 1px solid var(--el-border-color-lighter); border-radius: 11px; background: var(--el-bg-color); color: var(--el-text-color-primary); text-align: left; }
.assistant-result-card.is-actionable { cursor: pointer; transition: border-color .2s, box-shadow .2s, transform .2s; }
.assistant-result-card.is-actionable:hover { border-color: var(--el-color-primary-light-5); box-shadow: 0 5px 14px rgb(36 107 254 / 9%); transform: translateY(-1px); }
.assistant-result-card__icon { display: grid; flex: none; width: 27px; height: 27px; place-items: center; border-radius: 8px; background: #f0f5ff; color: var(--el-color-primary); font-size: 11px; font-weight: 800; }
.assistant-result-card__content { min-width: 0; flex: 1; }.assistant-result-card__content strong, .assistant-result-card__content small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }.assistant-result-card__content small { margin-top: 3px; color: var(--el-text-color-secondary); font-size: 11px; }
.assistant-knowledge-sources { margin-top: 10px; padding: 12px 13px; border: 1px solid #d7e5f5; border-radius: 12px; background: linear-gradient(180deg, #f8fbff, #f4f8fd); }
.assistant-knowledge-sources__header { display: flex; align-items: center; justify-content: space-between; gap: 10px; color: var(--el-text-color-primary); font-size: 12px; }.assistant-knowledge-sources__header strong, .assistant-knowledge-sources__header small { display: block; }.assistant-knowledge-sources__header small { margin-top: 3px; color: var(--el-text-color-secondary); font-size: 10px; }.assistant-knowledge-sources__actions { display: flex; align-items: center; gap: 7px; }
.assistant-knowledge-source { display: flex; width: 100%; align-items: flex-start; gap: 10px; padding: 11px 7px 9px 0; border: 0; border-top: 1px solid #e5edf7; background: transparent; color: inherit; text-align: left; cursor: pointer; }
.assistant-knowledge-source:first-of-type { margin-top: 10px; border-top: 0; }
.assistant-knowledge-source:hover { border-radius: 9px; background: rgb(255 255 255 / 70%); }.assistant-knowledge-source:focus-visible { outline: 2px solid var(--el-color-primary); outline-offset: 2px; }
.assistant-knowledge-source__index { display: grid; flex: none; width: 25px; height: 25px; place-items: center; border-radius: 8px; background: #e7f0ff; color: var(--el-color-primary); font-size: 10px; font-weight: 800; }
.assistant-knowledge-source__body { min-width: 0; flex: 1; }
.assistant-knowledge-source__body strong, .assistant-knowledge-source__body small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.assistant-knowledge-source__body strong { color: var(--el-text-color-primary); font-size: 12px; }
.assistant-knowledge-source__body small { margin-top: 3px; color: var(--el-text-color-secondary); font-size: 10px; }
.assistant-knowledge-source__body p { display: -webkit-box; margin: 6px 0 0; overflow: hidden; color: var(--el-text-color-regular); font-size: 11px; line-height: 1.55; -webkit-box-orient: vertical; -webkit-line-clamp: 3; }
.assistant-knowledge-source__arrow { flex: none; margin-top: 5px; color: var(--el-color-primary); }
.assistant-knowledge-drawer__header { display: flex; align-items: center; justify-content: space-between; width: 100%; gap: 12px; }.assistant-knowledge-drawer__header strong, .assistant-knowledge-drawer__header small { display: block; }.assistant-knowledge-drawer__header strong { color: var(--el-text-color-primary); font-size: 15px; }.assistant-knowledge-drawer__header small { margin-top: 4px; color: var(--el-text-color-secondary); font-size: 11px; }.assistant-knowledge-drawer { display: grid; gap: 16px; }.assistant-knowledge-drawer__title-row, .assistant-knowledge-drawer__section-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }.assistant-knowledge-drawer__title-row h2, .assistant-knowledge-drawer__section-head h3 { margin: 0; color: var(--el-text-color-primary); }.assistant-knowledge-drawer__title-row h2 { font-size: 18px; line-height: 1.35; }.assistant-knowledge-drawer__title-row p { margin: 6px 0 0; color: var(--el-text-color-secondary); font-size: 12px; }.assistant-knowledge-drawer__section-head { align-items: center; }.assistant-knowledge-drawer__section-head h3 { font-size: 14px; }.assistant-knowledge-drawer__section-head small { display: block; margin-top: 4px; color: var(--el-text-color-secondary); font-size: 11px; }.assistant-knowledge-drawer__content { max-height: calc(100vh - 380px); margin: 0; padding: 15px; overflow: auto; border: 1px solid #dbe7f5; border-radius: 11px; background: #f7faff; color: var(--el-text-color-primary); font: 13px/1.8 var(--el-font-family); white-space: pre-wrap; word-break: break-word; }.assistant-knowledge-drawer__citation { padding: 12px 13px; border-left: 3px solid var(--el-color-primary); background: #f7faff; color: var(--el-text-color-secondary); }.assistant-knowledge-drawer__citation span { color: var(--el-text-color-primary); font-size: 12px; font-weight: 700; }.assistant-knowledge-drawer__citation p { margin: 5px 0 0; font-size: 11px; line-height: 1.6; }
.assistant-empty { display: grid; height: 100%; min-height: 300px; place-items: center; color: var(--el-text-color-placeholder); }
.assistant-chat__composer { padding: 13px 20px 18px; border-top: 1px solid var(--el-border-color-lighter); background: #fcfdff; }
.assistant-knowledge-scope { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 9px; padding: 8px 10px; border: 1px solid #cde8d7; border-radius: 9px; background: #f4fbf6; color: #246b46; font-size: 11px; }.assistant-knowledge-scope__actions { display: flex; flex: none; align-items: center; gap: 2px; }
.assistant-prompts { display: flex; flex-wrap: wrap; gap: 7px; margin-bottom: 10px; }.assistant-prompts button { padding: 7px 11px; border: 1px solid var(--el-border-color); border-radius: 99px; background: var(--el-bg-color); color: var(--el-text-color-secondary); cursor: pointer; font-size: 12px; }.assistant-prompts button:hover { border-color: var(--el-color-primary-light-5); color: var(--el-color-primary); }
.assistant-input-wrap { overflow: hidden; border: 1px solid var(--el-border-color); border-radius: 13px; background: var(--el-bg-color); transition: border-color .2s, box-shadow .2s; }.assistant-input-wrap:focus-within { border-color: var(--el-color-primary); box-shadow: 0 0 0 3px rgb(36 107 254 / 9%); }.assistant-input :deep(.el-textarea__inner) { padding: 13px 13px 4px; border: 0; box-shadow: none; resize: none; }.assistant-input-wrap__footer { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 5px 9px 8px 13px; color: var(--el-text-color-placeholder); font-size: 11px; }.assistant-input-wrap__footer .el-button { border-radius: 9px; }
.assistant-side { display: grid; gap: 14px; }.assistant-side__card { overflow: hidden; }.assistant-side__card :deep(.el-card__header) { padding: 15px 16px; border-bottom-color: var(--el-border-color-lighter); }.assistant-side__card :deep(.el-card__body) { padding: 16px; }.assistant-side__title { display: flex; align-items: center; justify-content: space-between; color: var(--el-text-color-primary); font-size: 13px; font-weight: 700; }.assistant-status-track { display: grid; gap: 16px; }.assistant-status-step { position: relative; display: flex; gap: 10px; color: var(--el-text-color-placeholder); }.assistant-status-step:not(:last-child)::after { position: absolute; top: 18px; bottom: -16px; left: 6px; width: 1px; background: var(--el-border-color-lighter); content: ''; }.assistant-status-step__dot { z-index: 1; flex: none; width: 13px; height: 13px; margin-top: 2px; border: 3px solid var(--el-border-color); border-radius: 50%; background: var(--el-bg-color); }.assistant-status-step strong, .assistant-status-step small { display: block; }.assistant-status-step strong { font-size: 12px; }.assistant-status-step small { margin-top: 3px; font-size: 11px; }.assistant-status-step.is-active { color: var(--el-color-primary); }.assistant-status-step.is-active .assistant-status-step__dot { border-color: var(--el-color-primary); background: var(--el-color-primary); box-shadow: 0 0 0 4px rgb(36 107 254 / 10%); }.assistant-status-step.is-done { color: var(--el-color-success); }.assistant-status-step.is-done .assistant-status-step__dot { border-color: var(--el-color-success); background: var(--el-color-success); }
.assistant-capability-list { display: grid; gap: 15px; margin: 0; padding: 0; list-style: none; }.assistant-capability-list li { display: flex; gap: 10px; }.assistant-capability-list__icon { display: grid; flex: none; width: 25px; height: 25px; place-items: center; border-radius: 8px; background: #f2f6fc; color: var(--el-color-primary); font-size: 11px; font-weight: 800; }.assistant-capability-list strong, .assistant-capability-list small { display: block; }.assistant-capability-list strong { color: var(--el-text-color-primary); font-size: 12px; }.assistant-capability-list small { margin-top: 3px; color: var(--el-text-color-secondary); font-size: 11px; line-height: 1.45; }.assistant-side__notice { margin: 0; line-height: 1.55; }
@media (max-width: 960px) { .assistant-layout { grid-template-columns: 1fr; }.assistant-side { grid-template-columns: repeat(2, minmax(0, 1fr)); }.assistant-side__notice { grid-column: 1 / -1; } }
@media (max-width: 680px) { .assistant-header { align-items: stretch; flex-direction: column; gap: 14px; }.assistant-header__actions { justify-content: space-between; padding-left: 58px; padding-top: 0; }.assistant-layout { gap: 12px; }.assistant-chat { min-height: calc(100vh - 220px); }.assistant-chat__messages { max-height: calc(100vh - 440px); padding: 18px 12px; }.assistant-chat__composer { padding: 11px 12px 14px; }.assistant-message { max-width: 94%; }.assistant-side { grid-template-columns: 1fr; }.assistant-side__notice { grid-column: auto; }.assistant-probe__metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }.assistant-probe__layers { grid-template-columns: 1fr; }.assistant-probe__safe { align-items: flex-start; flex-direction: column; } }
</style>
