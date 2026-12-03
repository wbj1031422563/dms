<template>
	<PageShell
		class="portal-admin dms-standalone-scroll"
		title="门户管理中心"
		description="维护首页与专题页的草稿、卡片和发布记录。员工可单独调整自己的首页。"
	>
		<template #actions>
			<PortalPageManager :disabled="loading || saving || publishing || layoutDirty" @select="selectPage" @changed="refreshPageSettings" />
			<PortalNavigationManager />
			<PortalPromotionManager />
			<el-button :icon="Refresh" :loading="loading" :disabled="layoutDirty || saving || publishing" @click="reload">刷新</el-button>
		</template>

		<PageState
			v-if="loadError"
			kind="error"
			title="门户配置加载失败"
			description="请检查网络后重试，本次未加载成功的配置不可编辑。"
			action-label="重新加载"
			@action="reload"
		/>
		<PageState v-else-if="loading && !homePage" kind="loading" title="正在加载门户配置" />
		<template v-else>
			<section class="portal-admin__overview" aria-label="当前门户草稿">
				<div>
					<div class="portal-admin__overview-status">
						<el-tag :type="layoutDirty ? 'warning' : 'info'">{{ layoutDirty ? '排版未保存' : '草稿' }}</el-tag>
						<span>{{ !liveEnabled ? '正式页已停用' : hasRelease ? '正式页已发布' : '尚未发布' }}</span>
					</div>
					<h2>{{ homePage?.name || '门户首页' }}</h2>
					<p>{{ activeInstanceCount }} 张启用卡片 · {{ layoutModeLabel }}<template v-if="layoutDirty"> · 预览或发布前将保存当前排版</template></p>
				</div>
				<div class="portal-admin__overview-actions">
					<el-button :disabled="!homePage?.id || saving || layoutDirty" @click="openReleases">发布历史</el-button>
					<el-button :icon="View" :disabled="!homePage?.id || saving || publishing" data-guide="portal-preview-draft" @click="goPreview">预览草稿</el-button>
					<el-button type="primary" :loading="publishing" :disabled="!homePage?.id || saving" @click="publishDraft">发布草稿</el-button>
				</div>
			</section>

			<PageSection label="门户配置">
				<el-tabs v-model="tab" :before-leave="confirmLayoutLeave" @tab-change="handleTabChange">
					<el-tab-pane :label="activePageCode === 'home' ? '首页排版' : '专题排版'" name="layout">
						<div class="portal-admin__toolbar">
							<span class="portal-admin__published-version">拖动卡片或使用排序按钮调整全局默认布局</span>
							<div class="portal-admin__layout-actions">
								<el-button size="small" :disabled="layoutDirty || saving" @click="openRevisions">历史版本</el-button>
								<el-button size="small" :disabled="layoutDirty || saving" :icon="Plus" @click="openAdd">添加卡片</el-button>
								<el-button v-if="layoutDirty" size="small" :disabled="saving" @click="discardLayout">放弃调整</el-button>
								<el-button size="small" type="primary" :disabled="!layoutDirty" :loading="saving" @click="saveLayout()">保存排版</el-button>
							</div>
						</div>
						<div v-loading="loading" class="portal-admin__columns">
							<div
								v-for="col in editCols"
								:key="col.flag"
								class="portal-admin__column"
								:style="{ width: col.size || 'auto', flex: col.size ? '0 1 auto' : '1 1 0' }"
							>
								<div class="portal-admin__column-title"><b>{{ slotLabel(col.flag) }}</b><span>{{ col.items.length }} 张卡片</span></div>
								<VueDraggable
									v-model="col.items"
									:animation="160"
									:disabled="saving || publishing"
									handle=".portal-admin__drag-heading"
									group="portal-admin-widgets"
									ghost-class="portal-ghost"
									chosen-class="portal-chosen"
									class="portal-admin__drag-body"
									:class="{ 'portal-admin__drag-body--empty': !col.items.length }"
								>
									<div v-for="(w, index) in col.items" :key="w.id" class="portal-admin__drag-item">
										<div class="portal-admin__drag-heading" title="按住卡片标题拖动">
											<el-icon class="portal-admin__drag-handle" aria-hidden="true"><Rank /></el-icon>
											<div class="portal-admin__drag-info">
												<div class="portal-admin__drag-name">{{ w.title }}</div>
												<div class="portal-admin__drag-meta">{{ typeName(w.widget_type) }} · {{ scopeLabel(w.scope_type) }}</div>
											</div>
											<el-tag v-if="w.status === 2" size="small" type="info">占位</el-tag>
											<el-tag v-else-if="w.chrome?.personalizationRequired" size="small" type="info">全局必显</el-tag>
										</div>
										<div class="portal-admin__drag-controls">
											<PortalCardOrder :title="w.title" :index="index" :count="col.items.length" :column="col.flag"
												:columns="layoutColumns" :disabled="saving || publishing"
												@shift="shiftCard(col, index, $event)" @move="moveCard(col, index, $event)" />
											<el-button link type="primary" :disabled="layoutDirty || saving" @click.stop="openEdit(w)">配置</el-button>
										</div>
									</div>
								</VueDraggable>
							</div>
						</div>
					</el-tab-pane>

					<el-tab-pane v-if="activePageCode === 'home'" label="灰度与回退" name="rollout">
						<el-alert
							title="策略独立于草稿发布：关闭引擎或不满足灰度条件时，普通用户自动进入旧版首页；管理员草稿预览仍可正常使用。"
							type="warning"
							:closable="false"
							show-icon
							class="portal-admin__rollout-tip"
						/>
						<el-form v-loading="rolloutLoading" label-width="128px" class="portal-admin__rollout-form">
							<el-form-item label="门户引擎开关">
								<el-switch v-model="rollout.enabled" active-text="启用" inactive-text="关闭" />
							</el-form-item>
							<el-form-item label="环境白名单">
								<el-input v-model="rollout.environmentsText" placeholder="留空=全部环境；多个环境用逗号分隔，如 local,test" />
							</el-form-item>
							<el-form-item label="部门 ID 白名单">
								<el-input v-model="rollout.departmentIdsText" placeholder="留空=全部部门；多个部门 ID 用逗号分隔" />
							</el-form-item>
							<el-form-item label="失败自动回退">
								<el-switch v-model="rollout.fallback_enabled" active-text="允许回旧首页" inactive-text="仅提示" />
							</el-form-item>
							<el-form-item label="失败阈值">
								<el-input-number v-model="rollout.failure_threshold" :min="1" :max="10" />
								<span class="portal-admin__hint portal-admin__rollout-inline-hint">用于后续监控平台告警；当前接口异常会立即保留旧首页兜底。</span>
							</el-form-item>
							<el-form-item label="当前判定">
								<el-tag :type="rollout.decision?.use_engine ? 'success' : 'warning'">
									{{ rollout.decision?.use_engine ? '当前环境/用户进入引擎' : '当前环境/用户使用旧首页' }}
								</el-tag>
								<span class="portal-admin__hint portal-admin__rollout-inline-hint"
									>环境：{{ rollout.environment || 'local' }}；原因：{{ rollout.decision?.reason || '未加载' }}</span
								>
							</el-form-item>
							<el-form-item>
								<el-button type="primary" :loading="rolloutSaving" @click="saveRollout">保存灰度与回退策略</el-button>
							</el-form-item>
						</el-form>
					</el-tab-pane>

					<el-tab-pane label="卡片实例" name="instances">
						<PageToolbar class="portal-admin__section-toolbar" label="卡片实例筛选">
							<div class="portal-admin__filters">
								<el-input
									v-model="instanceFilters.keyword"
									clearable
									class="portal-admin__filter-control portal-admin__filter-control--keyword"
									placeholder="搜索卡片标题或类型"
								/>
								<el-select v-model="instanceFilters.status" clearable class="portal-admin__filter-control" placeholder="全部状态">
									<el-option :value="1" label="启用" />
									<el-option :value="2" label="占位" />
									<el-option :value="0" label="下架" />
								</el-select>
								<el-button @click="resetInstanceFilters">重置</el-button>
							</div>
							<template #actions
								><span class="portal-admin__section-count">显示 {{ filteredInstances.length }} / {{ instances.length }} 个实例</span></template
							>
						</PageToolbar>
						<el-table class="portal-admin__table" :data="filteredInstances" border v-loading="loading" empty-text="暂无卡片实例" style="width: 100%">
							<template #empty>
								<PageState
									:title="instances.length ? '没有匹配的卡片实例' : '暂无卡片实例'"
									:action-label="instances.length ? '清空筛选' : '添加卡片'"
									@action="instances.length ? resetInstanceFilters() : openAdd()"
								/>
							</template>
							<el-table-column prop="title" label="标题" min-width="160" show-overflow-tooltip />
							<el-table-column label="类型" min-width="150" show-overflow-tooltip>
								<template #default="{ row }">{{ row.widget_type_name || typeName(row.widget_type) }}</template>
							</el-table-column>
							<el-table-column label="栏位" width="90">
								<template #default="{ row }">{{ slotLabel(row.slot) }}</template>
							</el-table-column>
							<el-table-column prop="sort" label="排序" width="70" />
							<el-table-column label="可见范围" width="100">
								<template #default="{ row }">{{ scopeLabel(row.scope_type) }}</template>
							</el-table-column>
							<el-table-column label="状态" width="90">
								<template #default="{ row }">{{ statusLabel(row.status) }}</template>
							</el-table-column>
							<el-table-column label="操作" width="154" fixed="right">
								<template #default="{ row }">
									<div class="portal-admin__row-actions">
										<el-button size="small" @click="openEdit(row)">配置</el-button>
										<el-button size="small" type="danger" @click="removeInstance(row)">删除</el-button>
									</div>
								</template>
							</el-table-column>
						</el-table>
					</el-tab-pane>

					<el-tab-pane label="组件库" name="types">
						<p class="portal-admin__hint">
							上架后才能往首页加实例。允许用户添加 = 出现在个人「添加组件」市场。组件 Schema 可在这里配置，实例表单会按 Schema 自动生成。
						</p>
						<PageToolbar class="portal-admin__section-toolbar" label="组件库筛选">
							<div class="portal-admin__filters">
								<el-input
									v-model="typeFilters.keyword"
									clearable
									class="portal-admin__filter-control portal-admin__filter-control--keyword"
									placeholder="搜索组件名称、标识或说明"
								/>
								<el-select v-model="typeFilters.category" clearable class="portal-admin__filter-control" placeholder="全部分类">
									<el-option v-for="item in categoryOptions" :key="item.value" :value="item.value" :label="item.label" />
								</el-select>
								<el-select v-model="typeFilters.status" clearable class="portal-admin__filter-control" placeholder="全部上架状态">
									<el-option :value="1" label="已上架" />
									<el-option :value="0" label="已下架" />
								</el-select>
								<el-select v-model="typeFilters.userAdd" clearable class="portal-admin__filter-control" placeholder="个人市场">
									<el-option value="yes" label="允许用户添加" />
									<el-option value="no" label="仅管理员使用" />
								</el-select>
								<el-button @click="resetTypeFilters">重置</el-button>
							</div>
							<template #actions
								><span class="portal-admin__section-count">显示 {{ filteredTypes.length }} / {{ types.length }} 个组件类型</span></template
							>
						</PageToolbar>
						<el-table
							class="portal-admin__table portal-admin__table--types"
							:data="filteredTypes"
							border
							v-loading="loading"
							empty-text="暂无匹配的组件类型"
							style="width: 100%"
						>
							<template #empty>
								<PageState
									:title="types.length ? '没有匹配的组件类型' : '暂无组件类型'"
									:action-label="types.length ? '清空筛选' : '重新加载'"
									@action="types.length ? resetTypeFilters() : reload()"
								/>
							</template>
							<el-table-column prop="name" label="名称" min-width="150" show-overflow-tooltip />
							<el-table-column prop="code" label="标识" min-width="160" show-overflow-tooltip />
							<el-table-column label="分类" width="100">
								<template #default="{ row }">{{ categoryLabel(row.category) }}</template>
							</el-table-column>
							<el-table-column prop="description" label="说明" min-width="220" show-overflow-tooltip />
							<el-table-column label="上架" width="90">
								<template #default="{ row }">
									<el-switch :model-value="row.status === 1" @change="(v) => toggleType(row, 'status', v)" />
								</template>
							</el-table-column>
							<el-table-column label="用户可加" width="100">
								<template #default="{ row }">
									<el-switch :model-value="!!row.allow_user_add" @change="(v) => toggleType(row, 'allow_user_add', v)" />
								</template>
							</el-table-column>
							<el-table-column label="内置" width="70">
								<template #default="{ row }">
									<el-tag v-if="row.is_builtin" size="small">是</el-tag>
									<span v-else class="portal-admin__muted">否</span>
								</template>
							</el-table-column>
							<el-table-column label="操作" width="132" fixed="right">
								<template #default="{ row }">
									<div class="portal-admin__row-actions portal-admin__row-actions--single">
										<el-button class="portal-admin__action-button" size="small" link type="primary" @click="openSchemaDesigner(row)"
											>设计 Schema</el-button
										>
									</div>
								</template>
							</el-table-column>
						</el-table>
					</el-tab-pane>

					<el-tab-pane label="操作审计" name="audit">
						<p class="portal-admin__hint">记录管理员对门户排版、卡片实例和组件类型的变更；布局审计只保存位置摘要，不保存组件密钥或完整配置。</p>
						<el-table class="portal-admin__table" :data="auditLogs" border v-loading="auditLoading" empty-text="暂无操作审计" style="width: 100%">
							<el-table-column prop="create_datetime" label="时间" min-width="190" />
							<el-table-column prop="creator_name" label="操作人" width="120" />
							<el-table-column label="操作" width="120">
								<template #default="{ row }">{{ auditActionLabel(row.action) }}</template>
							</el-table-column>
							<el-table-column prop="target_type" label="目标类型" width="140" />
							<el-table-column prop="target_id" label="目标标识" width="120" />
							<el-table-column prop="summary" label="摘要" min-width="240" show-overflow-tooltip />
						</el-table>
						<el-empty v-if="!auditLoading && !auditLogs.length" description="暂无操作审计" />
					</el-tab-pane>
				</el-tabs>
			</PageSection>
		</template>

		<PageDialog
			v-model="formVisible"
			class="portal-admin__dialog portal-admin__dialog--form"
			:title="form.id ? '配置卡片' : '添加卡片'"
			width="520px"
		>
			<el-form label-width="96px">
				<el-form-item v-if="!form.id" label="组件类型">
					<el-select v-model="form.widget_type" filterable placeholder="选择已上架类型" @change="onTypePicked">
						<el-option v-for="t in shelvedTypes" :key="t.id" :label="`${t.name} (${t.code})`" :value="t.id" />
					</el-select>
				</el-form-item>
				<el-form-item label="标题">
					<el-input v-model="form.title" placeholder="卡片标题栏显示名" />
				</el-form-item>
				<el-form-item label="栏位">
					<el-select v-model="form.slot">
						<el-option v-for="s in slots" :key="s.flag" :label="slotLabel(s.flag)" :value="s.flag" />
					</el-select>
				</el-form-item>
				<el-form-item label="可见范围">
					<el-select v-model="form.scope_type" aria-label="可见范围" @change="changeCardScope">
						<el-option :value="3" label="全员" />
						<el-option :value="2" label="按部门" />
						<el-option :value="1" label="按角色" />
					</el-select>
				</el-form-item>
				<el-form-item v-if="form.scope_type !== 3" :label="form.scope_type === 1 ? '可见角色' : '可见部门'">
					<el-select v-model="form.audience" multiple filterable :aria-label="form.scope_type === 1 ? '可见角色' : '可见部门'"
						:loading="audienceLoading" placeholder="选择可以看到此卡片的对象">
						<el-option v-for="option in cardAudience" :key="option.id" :value="option.id" :label="option.name" />
					</el-select>
					<el-button v-if="audienceFailed" link type="primary" @click="loadCardAudience">重试加载对象</el-button>
				</el-form-item>
				<el-form-item v-if="activePageCode === 'home'" label="个人编辑">
					<label class="portal-admin__required">
						<input v-model="form.required" type="checkbox" aria-describedby="portal-required-help" />
						<span>全局必显</span>
					</label>
					<p id="portal-required-help" class="portal-admin__hint">发布后，能看到此卡片的员工可以调整位置，卡片始终显示。</p>
				</el-form-item>
				<el-form-item label="状态">
					<el-select v-model="form.status">
						<el-option :value="1" label="启用" />
						<el-option :value="2" label="占位（扩展预留）" />
						<el-option :value="0" label="下架" />
					</el-select>
				</el-form-item>
				<el-divider v-if="Object.keys(schemaFields).length" content-position="left">低代码组件配置</el-divider>
				<SchemaForm ref="schemaFormRef" v-model="form.config" :schema="schemaFields" :field-labels="FIELD_LABELS" />
			</el-form>
			<template #footer>
				<el-button @click="formVisible = false">取消</el-button>
				<el-button type="primary" :loading="saving" @click="saveForm">保存</el-button>
			</template>
		</PageDialog>

		<PageDialog
			v-model="schemaVisible"
			class="portal-admin__dialog portal-admin__dialog--schema"
			:title="`Schema 设计：${schemaTarget?.name || ''}`"
			width="920px"
			:close-on-click-modal="!schemaSaving"
			:close-on-press-escape="!schemaSaving"
			:show-close="!schemaSaving"
		>
			<el-alert
				title="保存前检查引用影响。已绑定实例保持原契约，草稿在发布时绑定新契约；历史未绑定实例仍受当前定义影响。"
				type="info"
				:closable="false"
				show-icon
				class="portal-admin__schema-tip"
			/>
			<div v-if="!schemaDraft.length" class="portal-admin__schema-empty">暂无字段，点击下方按钮添加第一个配置项。</div>
			<div v-for="(field, index) in schemaDraft" :key="field.key" class="portal-admin__schema-row">
				<div class="portal-admin__schema-row-header">
					<span>字段 {{ index + 1 }}</span>
					<el-button link type="danger" @click="removeSchemaField(index)">删除</el-button>
				</div>
				<el-row :gutter="12">
					<el-col :xs="24" :sm="8" :md="5">
						<el-form-item label="字段名" label-width="70px">
							<el-input v-model="field.name" placeholder="如 dataSource" />
						</el-form-item>
					</el-col>
					<el-col :xs="24" :sm="8" :md="5">
						<el-form-item label="显示名" label-width="70px">
							<el-input v-model="field.label" placeholder="用户看到的名称" />
						</el-form-item>
					</el-col>
					<el-col :xs="24" :sm="8" :md="5">
						<el-form-item label="类型" label-width="55px">
							<el-select v-model="field.type" class="portal-admin__schema-control">
								<el-option v-for="option in SCHEMA_TYPE_OPTIONS" :key="option.value" :label="option.label" :value="option.value" />
							</el-select>
						</el-form-item>
					</el-col>
					<el-col :xs="24" :sm="8" :md="4">
						<el-form-item label="必填" label-width="55px">
							<el-switch v-model="field.required" />
						</el-form-item>
					</el-col>
					<el-col :xs="24" :sm="8" :md="4">
						<el-form-item label="用户可配" label-width="70px">
							<el-switch v-model="field.userEditable" />
						</el-form-item>
					</el-col>
					<el-col :xs="24" :sm="8" :md="5">
						<el-form-item label="默认值" label-width="70px">
							<el-input
								v-model="field.defaultText"
								:placeholder="field.type === 'string' || field.type === 'textarea' || field.type === 'url' ? '文本' : 'JSON 或数字'"
							/>
						</el-form-item>
					</el-col>
					<el-col v-if="field.type === 'enum' || field.type === 'array'" :xs="24" :sm="16" :md="10">
						<el-form-item label="选项" label-width="55px">
							<el-input v-model="field.itemsText" placeholder="enum: [a, b]；array: int/string 或数组" />
						</el-form-item>
					</el-col>
					<el-col v-if="field.type === 'int'" :xs="24" :sm="8" :md="4">
						<el-form-item label="最小" label-width="55px">
							<el-input v-model="field.min" placeholder="0" />
						</el-form-item>
					</el-col>
					<el-col v-if="field.type === 'int'" :xs="24" :sm="8" :md="4">
						<el-form-item label="最大" label-width="55px">
							<el-input v-model="field.max" placeholder="60000" />
						</el-form-item>
					</el-col>
					<el-col v-if="field.type === 'array'" :xs="24" :sm="8" :md="4">
						<el-form-item label="最少项" label-width="70px">
							<el-input v-model="field.minItems" placeholder="0" />
						</el-form-item>
					</el-col>
					<el-col v-if="field.type === 'array'" :xs="24" :sm="8" :md="4">
						<el-form-item label="最多项" label-width="70px">
							<el-input v-model="field.maxItems" placeholder="100" />
						</el-form-item>
					</el-col>
					<el-col :xs="24" :sm="16" :md="10">
						<el-form-item label="说明" label-width="55px">
							<el-input v-model="field.note" placeholder="帮助用户理解这个配置项" />
						</el-form-item>
					</el-col>
				</el-row>
			</div>
			<div class="portal-admin__schema-footer">
				<el-button plain type="primary" :disabled="schemaDraft.length >= SCHEMA_MAX_FIELDS" @click="addSchemaField">添加字段</el-button>
				<span class="portal-admin__hint">字段名只能使用英文字母、数字和下划线，且必须以字母开头；“用户可配”只对个人组件生效。</span>
			</div>
			<el-alert
				v-if="schemaDraftValidationError"
				title="Schema 尚不能保存"
				type="warning"
				:description="schemaDraftValidationError"
				:closable="false"
				show-icon
				class="portal-admin__schema-validation"
			/>
			<el-collapse v-if="schemaDraft.length" v-model="schemaPreviewOpen" class="portal-admin__schema-preview">
				<el-collapse-item name="preview">
					<template #title>
						<span class="portal-admin__schema-preview-title">配置表单预览</span>
						<el-tag size="small" type="info">仅预览，不保存</el-tag>
					</template>
					<el-alert
						title="预览会复用门户实例的受控表单组件；字段值只保存在当前弹框内，保存 Schema 后才会成为正式契约。"
						type="info"
						:closable="false"
						show-icon
						class="portal-admin__schema-preview-tip"
					/>
					<SchemaForm v-model="schemaPreviewValues" :schema="schemaPreview" :field-labels="FIELD_LABELS" />
				</el-collapse-item>
			</el-collapse>
			<PortalTypeImpactSummary :impact="schemaImpact" :stale="schemaImpactStale" />
			<template #footer>
				<el-button :disabled="schemaSaving" @click="schemaVisible = false">取消</el-button>
				<el-button :loading="schemaImpactLoading" :disabled="!!schemaDraftValidationError || schemaSaving" @click="checkSchemaImpact"
					>检查影响</el-button
				>
				<el-button type="primary" :loading="schemaSaving" :disabled="!!schemaDraftValidationError || schemaImpactLoading" @click="saveSchema"
					>保存 Schema</el-button
				>
			</template>
		</PageDialog>

		<PageDialog v-model="releaseVisible" class="portal-admin__dialog" title="正式发布历史" width="760px">
			<el-alert
				title="普通用户只会读取已发布版本；回滚会生成新的发布版本，并同步重置当前草稿。"
				type="info"
				:closable="false"
				show-icon
				class="portal-admin__revision-tip"
			/>
			<el-table class="portal-admin__table" :data="releases" v-loading="releaseLoading" border>
				<el-table-column prop="version" label="版本" width="80">
					<template #default="{ row }">v{{ row.version }}</template>
				</el-table-column>
				<el-table-column prop="published_at" label="发布时间" min-width="190" />
				<el-table-column prop="creator_name" label="发布人" width="110" />
				<el-table-column prop="note" label="说明" min-width="180" show-overflow-tooltip />
				<el-table-column label="契约绑定" min-width="130"
					><template #default="{ row }">{{ row.contract_state === 'bound' ? '已冻结' : '历史未绑定' }}</template></el-table-column
				>
				<el-table-column label="操作" width="90" :fixed="compact ? false : 'right'">
					<template #default="{ row }">
						<el-button link type="danger" @click="rollbackRelease(row)">回滚</el-button>
					</template>
				</el-table-column>
			</el-table>
			<el-empty v-if="!releaseLoading && !releases.length" description="暂无正式发布版本" />
		</PageDialog>

		<PageDialog v-model="revisionVisible" class="portal-admin__dialog" title="门户布局历史版本" width="760px">
			<el-alert
				title="回滚只恢复页面布局和卡片位置，不会覆盖组件配置、可见范围和上下架状态。"
				type="info"
				:closable="false"
				show-icon
				class="portal-admin__revision-tip"
			/>
			<el-table class="portal-admin__table" :data="revisions" v-loading="revisionLoading" border>
				<el-table-column prop="created_at" label="保存时间" min-width="190" />
				<el-table-column prop="creator_name" label="操作人" width="110" />
				<el-table-column prop="note" label="说明" min-width="180" show-overflow-tooltip />
				<el-table-column label="操作" width="100" fixed="right">
					<template #default="{ row }">
						<el-button link type="danger" @click="rollback(row)">回滚</el-button>
					</template>
				</el-table-column>
			</el-table>
			<el-empty v-if="!revisionLoading && !revisions.length" description="暂无布局快照" />
		</PageDialog>
	<PortalPublishReviewDialog v-model="publishReviewVisible" :page-code="activePageCode" @published="reload" @busy="publishing = $event" />
	</PageShell>
</template>

<script setup lang="ts" name="portalAdmin">
/**
 * 门户管理中心（阶段 2）：管理员改全员默认模板。
 * 排版保存走 batch_layout；个人自定义仍走 /home 的 user-layout。
 */
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue';
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router';
import { ElMessage, ElMessageBox } from 'element-plus';
import { Plus, Rank, Refresh, View } from '@element-plus/icons-vue';
import { VueDraggable } from 'vue-draggable-plus';
import SchemaForm from '/@/components/lowcode/SchemaForm.vue';
import PageShell from '/@/components/page/PageShell.vue';
import PageSection from '/@/components/page/PageSection.vue';
import PageToolbar from '/@/components/page/PageToolbar.vue';
import PageState from '/@/components/page/PageState.vue';
import PageDialog from '/@/components/page/PageDialog.vue';
import PortalCardOrder from '/@/components/page/PortalCardOrder.vue';
import { request } from '/@/utils/service';
import PortalPublishReviewDialog from './components/PortalPublishReviewDialog.vue';
import PortalPageManager from './components/PortalPageManager.vue';
import PortalNavigationManager from './components/PortalNavigationManager.vue';
import PortalPromotionManager from './components/PortalPromotionManager.vue';
import PortalTypeImpactSummary from './components/PortalTypeImpactSummary.vue';
import { useCompactPage } from '/@/components/page/useCompactPage';
import {
	batchLayout,
	createWidgetInstance,
	deleteWidgetInstance,
	ensurePortalDraft,
	getPortalHome,
	listPortalAuditLogs,
	listLayoutRevisions,
	listPortalReleases,
	listWidgetInstances,
	listWidgetTypes,
	getPortalHomeRollout,
	checkWidgetTypeImpact,
	type PortalTypeImpact,
	rollbackLayout,
	rollbackPortalRelease,
	updatePortalHomeRollout,
	unwrapList,
	updateWidgetInstance,
	updateWidgetType,
} from '/@/api/portal';

const SLOT_LABELS: Record<string, string> = { left: '左栏', center: '中栏', right: '右栏' };
const SCOPE_LABELS: Record<number, string> = { 1: '按角色', 2: '按部门', 3: '全员' };
const STATUS_LABELS: Record<number, string> = { 0: '下架', 1: '启用', 2: '占位' };
const CATEGORY_LABELS: Record<string, string> = {
	info: '信息展示',
	nav: '导航入口',
	data: '数据看板',
	media: '媒体轮播',
	embed: '外部嵌入',
	tool: '工具下载',
};
const AUDIT_ACTION_LABELS: Record<string, string> = {
	layout_save: '保存排版',
	layout_rollback: '回滚排版',
	instance_create: '新增卡片',
	instance_update: '修改卡片',
	instance_delete: '删除卡片',
	widget_type_update: '修改组件类型',
	draft_create: '创建草稿',
	topic_create: '创建专题',
	topic_settings: '调整专题设置',
	navigation_update: '更新门户菜单',
	promotion_publish: '发布门户投放',
	promotion_disable: '停用门户投放',
	page_publish: '发布门户',
	page_publish_rollback: '回滚发布版本',
	home_rollout_update: '修改灰度回退策略',
};

const router = useRouter();
const route = useRoute();
const tab = ref('layout');
const loading = ref(false);
const loadError = ref(false);
const saving = ref(false);
const publishing = ref(false);
const publishReviewVisible = ref(false);
const compact = useCompactPage();
const homePage = ref<any>(null);
const activePageCode = computed(() => {
	const code = route.query.page;
	return typeof code === 'string' && /^[a-z][a-z0-9-]{1,47}$/.test(code) ? code : 'home';
});
const hasRelease = ref(false);
const liveEnabled = ref(true);
let pageRequest = 0;
const publishedVersion = ref('');
const types = ref<any[]>([]);
const instances = ref<any[]>([]);
type AdminColumn = { flag: string; size?: string; items: any[] };
const editCols = ref<AdminColumn[]>([]);
const layoutColumns = computed(() => editCols.value.map((col) => ({ flag: col.flag, label: slotLabel(col.flag) })));
const currentLayout = computed(() => JSON.stringify(editCols.value.map((col) => col.items.map((item) => item.id))));
const savedLayout = ref('');
const layoutDirty = computed(() => Boolean(savedLayout.value && currentLayout.value !== savedLayout.value));
const formVisible = ref(false);
const form = reactive<any>(emptyForm());
const cardAudience = ref<{ id: number; name: string }[]>([]);
const audienceLoading = ref(false);
const audienceFailed = ref(false);
let audienceRequest = 0;
const schemaVisible = ref(false);
const schemaSaving = ref(false);
const schemaTarget = ref<any>(null);
const schemaDraft = ref<any[]>([]);
const schemaPreviewOpen = ref<string[]>([]);
const schemaPreviewValues = ref<Record<string, any>>({});
const schemaImpact = ref<PortalTypeImpact>();
const schemaImpactLoading = ref(false);
const schemaImpactKey = ref('');
const schemaImpactStale = computed(() => !!schemaImpact.value && schemaImpactKey.value !== JSON.stringify(schemaDraft.value));
let impactRequest = 0;
watch(schemaVisible, (value) => {
	if (!value) {
		impactRequest++;
		schemaImpactLoading.value = false;
	}
});
onBeforeUnmount(() => {
	impactRequest++;
});
let schemaKey = 0;
const SCHEMA_MAX_FIELDS = 24;
const revisionVisible = ref(false);
const revisionLoading = ref(false);
const revisions = ref<any[]>([]);
const releaseVisible = ref(false);
const releaseLoading = ref(false);
const releases = ref<any[]>([]);
const auditLoading = ref(false);
const auditLogs = ref<any[]>([]);
const rolloutLoading = ref(false);
const rolloutSaving = ref(false);
const rollout = reactive<any>(emptyRollout());
const typeFilters = reactive<any>({ keyword: '', category: '', status: '', userAdd: '' });
const instanceFilters = reactive<any>({ keyword: '', status: '' });

const slots = computed(() => homePage.value?.layout_config?.slots || []);
const layoutModeLabel = computed(() => (homePage.value?.layout_mode === 'grid' ? '栅格模式' : '槽位模式'));
const shelvedTypes = computed(() => types.value.filter((t) => t.status === 1));
const categoryOptions = computed(() => Object.entries(CATEGORY_LABELS).map(([value, label]) => ({ value, label })));
const activeInstanceCount = computed(() => instances.value.filter((item) => item.status === 1).length);
const filteredInstances = computed(() => {
	const keyword = String(instanceFilters.keyword || '')
		.trim()
		.toLowerCase();
	return instances.value.filter((item) => {
		const type = String(item.widget_type_name || typeName(item.widget_type) || '').toLowerCase();
		const textMatched = !keyword || `${item.title || ''} ${type}`.toLowerCase().includes(keyword);
		return textMatched && (instanceFilters.status === '' || instanceFilters.status == null || item.status === instanceFilters.status);
	});
});
const filteredTypes = computed(() => {
	const keyword = String(typeFilters.keyword || '')
		.trim()
		.toLowerCase();
	return types.value.filter((item) => {
		const textMatched = !keyword || `${item.name || ''} ${item.code || ''} ${item.description || ''}`.toLowerCase().includes(keyword);
		const categoryMatched = !typeFilters.category || item.category === typeFilters.category;
		const statusMatched = typeFilters.status === '' || typeFilters.status == null || item.status === typeFilters.status;
		const userAddMatched = !typeFilters.userAdd || (typeFilters.userAdd === 'yes' ? Boolean(item.allow_user_add) : !item.allow_user_add);
		return textMatched && categoryMatched && statusMatched && userAddMatched;
	});
});
const schemaFields = computed(() => {
	const t = types.value.find((x) => x.id === form.widget_type);
	return t?.config_schema || {};
});
const schemaPreview = computed(() => {
	const preview: Record<string, Record<string, any>> = {};
	for (const [index, field] of schemaDraft.value.entries()) {
		const name = String(field.name || `field${index + 1}`).trim() || `field${index + 1}`;
		const type = SCHEMA_TYPE_OPTIONS.some((option) => option.value === field.type) ? field.type : 'string';
		const definition: Record<string, any> = {
			type,
			label: String(field.label || '').trim() || name,
			required: Boolean(field.required),
			userEditable: Boolean(field.userEditable),
		};
		if (String(field.note || '').trim()) definition.note = String(field.note).trim();
		if (String(field.defaultText ?? '').trim() || field.defaultEnabled) {
			if (['string', 'textarea', 'url'].includes(type)) {
				definition.default = String(field.defaultText ?? '');
			} else {
				try {
					definition.default = JSON.parse(String(field.defaultText ?? ''));
				} catch {
					// 设计中的 JSON 尚未完成时，预览仍展示空控件，不阻断继续编辑。
				}
			}
		}
		if (type === 'enum' || type === 'array') {
			const itemText = String(field.itemsText ?? '').trim();
			if (type === 'array' && ['int', 'string'].includes(itemText)) {
				definition.items = itemText;
			} else if (itemText) {
				try {
					const items = JSON.parse(itemText);
					if (Array.isArray(items)) definition.items = items;
				} catch {
					// 选项格式错误由保存时的正式校验提示，此处不阻断预览。
				}
			}
		}
		preview[name] = definition;
	}
	return preview;
});
const schemaDraftValidationError = computed(() => {
	if (!schemaDraft.value.length) return '';
	try {
		buildSchemaDefinition();
		return '';
	} catch (error: any) {
		return error?.message || '请先修正 Schema 定义';
	}
});
const schemaFormRef = ref<any>(null);
const FIELD_LABELS: Record<string, string> = {
	dataSource: '数据源',
	count: '条数',
	maxHeight: '列表最大高度（像素）',
	compact: '紧凑模式',
	showGroups: '显示分组',
	showVersion: '显示版本',
	interval: '轮播间隔',
	coverRatio: '封面比例',
	moreHref: '更多链接',
	emptyText: '空态文案',
	topic: '引导主题',
	trigger: '触发方式',
	sources: '数据来源',
	target: '目标系统',
	ticketMode: '票据模式',
	fields: '展示字段',
	appIds: '应用 ID 列表',
};
const SCHEMA_TYPE_OPTIONS = [
	{ value: 'string', label: '短文本' },
	{ value: 'textarea', label: '多行文本' },
	{ value: 'url', label: '安全链接' },
	{ value: 'int', label: '整数' },
	{ value: 'bool', label: '开关' },
	{ value: 'enum', label: '单选枚举' },
	{ value: 'array', label: '数组' },
	{ value: 'json', label: 'JSON 对象' },
];

function emptyForm() {
	return { id: null, widget_type: null, title: '', slot: 'center', scope_type: 3, status: 1, required: false, audience: [], config: {} as Record<string, any> };
}

function emptyRollout() {
	return {
		enabled: true,
		environmentsText: '',
		departmentIdsText: '',
		fallback_enabled: true,
		failure_threshold: 1,
		environment: 'local',
		decision: null,
	};
}

function slotLabel(flag: string) {
	return SLOT_LABELS[flag] || flag || '未分栏';
}
function scopeLabel(v: number) {
	return SCOPE_LABELS[v] || String(v);
}
function statusLabel(v: number) {
	return STATUS_LABELS[v] || String(v);
}
function categoryLabel(v: string) {
	return CATEGORY_LABELS[v] || v;
}
function resetTypeFilters() {
	typeFilters.keyword = '';
	typeFilters.category = '';
	typeFilters.status = '';
	typeFilters.userAdd = '';
}
function resetInstanceFilters() {
	instanceFilters.keyword = '';
	instanceFilters.status = '';
}
function typeName(id: number) {
	return types.value.find((t) => t.id === id)?.name || String(id || '');
}
function auditActionLabel(action: string) {
	return AUDIT_ACTION_LABELS[action] || action;
}
function cloneValue(value: any) {
	return value === undefined ? undefined : JSON.parse(JSON.stringify(value));
}
function prepareSchemaConfig() {
	for (const [name, schema] of Object.entries(schemaFields.value)) {
		if (form.config[name] === undefined && Object.prototype.hasOwnProperty.call(schema as Record<string, any>, 'default')) {
			form.config[name] = cloneValue((schema as Record<string, any>).default);
		}
	}
}
function syncSchemaConfig() {
	return schemaFormRef.value?.sync?.() !== false;
}

function schemaDraftField(name = '', schema: Record<string, any> = {}) {
	const hasDefault = Object.prototype.hasOwnProperty.call(schema, 'default');
	const defaultValue = schema.default;
	const textType = ['string', 'textarea', 'url'].includes(schema.type);
	return {
		key: `${name || 'field'}-${schemaKey++}`,
		name,
		label: schema.label || '',
		type: schema.type || 'string',
		required: Boolean(schema.required),
		userEditable: Boolean(schema.userEditable),
		note: schema.note || schema.description || '',
		defaultEnabled: hasDefault,
		defaultText: hasDefault && textType ? String(defaultValue ?? '') : hasDefault ? JSON.stringify(defaultValue) : '',
		itemsText: Array.isArray(schema.items) ? JSON.stringify(schema.items) : typeof schema.items === 'string' ? schema.items : '',
		min: schema.min ?? '',
		max: schema.max ?? '',
		minItems: schema.minItems ?? '',
		maxItems: schema.maxItems ?? '',
		// 保留当前版本尚未在设计器展开的条件显示元数据，避免保存时意外丢失。
		preserved: {
			description: schema.description,
			placeholder: schema.placeholder,
			visibleWhen: schema.visibleWhen,
		},
	};
}

function openSchemaDesigner(row: any) {
	impactRequest++;
	schemaImpact.value = undefined;
	schemaImpactKey.value = '';
	schemaTarget.value = row;
	schemaDraft.value = Object.entries(row.config_schema || {}).map(([name, schema]) => schemaDraftField(name, schema as Record<string, any>));
	schemaPreviewValues.value = {};
	schemaPreviewOpen.value = [];
	schemaVisible.value = true;
}

function addSchemaField() {
	if (schemaDraft.value.length >= SCHEMA_MAX_FIELDS) {
		ElMessage.warning(`Schema 最多支持 ${SCHEMA_MAX_FIELDS} 个字段`);
		return;
	}
	schemaDraft.value.push(schemaDraftField(`field${schemaDraft.value.length + 1}`));
}

function removeSchemaField(index: number) {
	schemaDraft.value.splice(index, 1);
}

function parseSchemaText(value: string, label: string, fallbackToText = false) {
	const text = String(value ?? '').trim();
	if (!text) return undefined;
	try {
		return JSON.parse(text);
	} catch {
		if (fallbackToText) return text;
		throw new Error(`${label}必须是合法的 JSON`);
	}
}

function parseSchemaInteger(value: any, label: string) {
	if (value === '' || value === null || value === undefined) return undefined;
	const parsed = Number(value);
	if (!Number.isInteger(parsed)) throw new Error(`${label}必须是整数`);
	return parsed;
}

function buildSchemaDefinition() {
	const schema: Record<string, any> = {};
	const fieldNamePattern = /^[A-Za-z][A-Za-z0-9_]{0,63}$/;
	if (schemaDraft.value.length > SCHEMA_MAX_FIELDS) {
		throw new Error(`Schema 最多支持 ${SCHEMA_MAX_FIELDS} 个字段`);
	}
	for (const field of schemaDraft.value) {
		const name = String(field.name || '').trim();
		if (!fieldNamePattern.test(name)) throw new Error(`字段名「${name || '未命名'}」不合法`);
		if (schema[name]) throw new Error(`字段名「${name}」重复`);
		if (!SCHEMA_TYPE_OPTIONS.some((option) => option.value === field.type)) throw new Error(`${name} 的字段类型不受支持`);
		const definition: Record<string, any> = {
			...(field.preserved || {}),
			type: field.type,
			label: String(field.label || '').trim() || name,
			required: Boolean(field.required),
			userEditable: Boolean(field.userEditable),
		};
		if (String(field.note || '').trim()) definition.note = String(field.note).trim();
		if (field.defaultEnabled || String(field.defaultText ?? '').trim() !== '') {
			const isText = ['string', 'textarea', 'url'].includes(field.type);
			definition.default = isText ? String(field.defaultText) : parseSchemaText(field.defaultText, `${name} 默认值`, false);
		}
		if (field.type === 'enum' || field.type === 'array') {
			const itemText = String(field.itemsText ?? '').trim();
			if (!itemText) throw new Error(`${name}必须配置选项或数组项类型`);
			if (field.type === 'array' && ['int', 'string'].includes(itemText)) {
				definition.items = itemText;
			} else {
				definition.items = parseSchemaText(itemText, `${name} 选项`, false);
				if (!Array.isArray(definition.items)) throw new Error(`${name} 选项必须是数组`);
			}
		}
		if (field.type === 'int') {
			const min = parseSchemaInteger(field.min, `${name} 最小值`);
			const max = parseSchemaInteger(field.max, `${name} 最大值`);
			if (min !== undefined && (min < 0 || min > 60000)) throw new Error(`${name} 最小值必须在 0~60000 范围内`);
			if (max !== undefined && (max < 0 || max > 60000)) throw new Error(`${name} 最大值必须在 0~60000 范围内`);
			if (min !== undefined && max !== undefined && min > max) throw new Error(`${name} 最小值不能大于最大值`);
			if (min !== undefined) definition.min = min;
			if (max !== undefined) definition.max = max;
		}
		if (field.type === 'array') {
			const minItems = parseSchemaInteger(field.minItems, `${name} 最少项`);
			const maxItems = parseSchemaInteger(field.maxItems, `${name} 最多项`);
			if (minItems !== undefined && (minItems < 0 || minItems > 100)) throw new Error(`${name} 最少项必须在 0~100 范围内`);
			if (maxItems !== undefined && (maxItems < 0 || maxItems > 100)) throw new Error(`${name} 最多项必须在 0~100 范围内`);
			if (minItems !== undefined && maxItems !== undefined && minItems > maxItems) throw new Error(`${name} 最少项不能大于最多项`);
			if (minItems !== undefined) definition.minItems = minItems;
			if (maxItems !== undefined) definition.maxItems = maxItems;
		}
		if (field.type === 'json' && definition.default !== undefined && (typeof definition.default !== 'object' || Array.isArray(definition.default))) {
			throw new Error(`${name} 的默认值必须是 JSON 对象`);
		}
		schema[name] = definition;
	}
	return schema;
}

async function checkSchemaImpact() {
	if (!schemaTarget.value || schemaDraftValidationError.value) return undefined;
	const id = ++impactRequest;
	const key = JSON.stringify(schemaDraft.value);
	schemaImpactLoading.value = true;
	try {
		const result = await checkWidgetTypeImpact(schemaTarget.value.id, { config_schema: buildSchemaDefinition() });
		if (id !== impactRequest) return undefined;
		const data = result.data;
		if (
			!data?.counts ||
			!['bound_templates', 'legacy_templates', 'drafts', 'bound_personal', 'legacy_personal'].every((key) => {
				const count = data.counts[key as keyof typeof data.counts];
				return Number.isInteger(count) && count >= 0;
			}) ||
			!Array.isArray(data.blocking) ||
			!data.blocking.every((item) => typeof item === 'string') ||
			!Array.isArray(data.samples) ||
			!data.samples.every((item) => item && typeof item.message === 'string') ||
			!Number.isInteger(data.blocking_count) ||
			data.blocking_count < 0 ||
			typeof data.base_definition_version !== 'string' ||
			![data.contract_revision, data.base_revision, data.impact_token].every((value) => /^[a-f0-9]{64}$/.test(value))
		)
			throw new Error('invalid impact response');
		schemaImpact.value = result.data;
		schemaImpactKey.value = key;
		return result.data;
	} catch {
		if (id === impactRequest) {
			schemaImpact.value = undefined;
			ElMessage.warning('影响检查失败，编辑内容已保留');
		}
	} finally {
		if (id === impactRequest) schemaImpactLoading.value = false;
	}
}

async function saveSchema() {
	if (!schemaTarget.value) return;
	let schema: Record<string, any>;
	try {
		schema = buildSchemaDefinition();
	} catch (e: any) {
		ElMessage.warning(e?.message || 'Schema 定义不完整');
		return;
	}
	schemaSaving.value = true;
	try {
		const key = JSON.stringify(schemaDraft.value);
		const impact = !schemaImpact.value || schemaImpactStale.value ? await checkSchemaImpact() : schemaImpact.value;
		if (!impact || key !== JSON.stringify(schemaDraft.value)) return;
		if (impact.blocking_count) {
			ElMessage.warning('请先处理不兼容的历史未绑定组件');
			return;
		}
		await ElMessageBox.confirm(
			`已绑定模板 ${impact.counts.bound_templates} 个、个人组件 ${impact.counts.bound_personal} 个保持原契约；${
				impact.counts.drafts
			} 个草稿在发布时采用新契约，${impact.counts.legacy_templates + impact.counts.legacy_personal} 个历史未绑定实例采用当前定义。确认保存？`,
			'确认组件修改影响'
		);
		await updateWidgetType(schemaTarget.value.id, {
			config_schema: schema,
			base_contract_revision: impact.base_revision,
			base_definition_version: impact.base_definition_version,
			impact_token: impact.impact_token,
		});
		ElMessage.success('组件 Schema 已保存');
		schemaVisible.value = false;
		await reload();
	} catch (e: any) {
		if (e === 'cancel' || e === 'close') return;
		schemaImpactKey.value = '';
		ElMessage.error(e?.msg || 'Schema 保存失败，编辑内容已保留，请重新检查影响');
	} finally {
		schemaSaving.value = false;
	}
}

function typePayload(row: any, patch: Record<string, unknown>) {
	return {
		base_contract_revision: row.contract_revision,
		base_definition_version: row.definition_version,
		code: row.code,
		name: row.name,
		category: row.category,
		description: row.description,
		config_schema: row.config_schema,
		default_chrome: row.default_chrome,
		default_slot: row.default_slot,
		default_w: row.default_w,
		default_h: row.default_h,
		is_builtin: row.is_builtin,
		allow_user_add: row.allow_user_add,
		status: row.status,
		sort: row.sort,
		...patch,
	};
}

function instancePayload(row: any, patch: Record<string, unknown>) {
	return {
		page: row.page,
		widget_type: row.widget_type,
		title: row.title,
		chrome: row.chrome || {},
		config: row.config || {},
		data_adapter: row.data_adapter || '',
		scope_type: row.scope_type,
		slot: row.slot,
		sort: row.sort,
		x: row.x,
		y: row.y,
		w: row.w,
		h: row.h,
		status: row.status,
		...patch,
	};
}

function rebuildCols() {
	const live = instances.value.filter((w) => w.status !== 0);
	editCols.value = slots.value.map((s: any) => ({
		flag: s.flag,
		size: s.size,
		items: live.filter((w) => (w.slot || '') === s.flag).sort((a, b) => (a.sort ?? 99) - (b.sort ?? 99)),
	}));
	savedLayout.value = currentLayout.value;
}

function shiftCard(col: AdminColumn, index: number, direction: number) {
	const target = index + direction;
	if (target < 0 || target >= col.items.length) return;
	const [item] = col.items.splice(index, 1);
	col.items.splice(target, 0, item);
}

function moveCard(col: AdminColumn, index: number, flag: string) {
	const target = editCols.value.find((item) => item.flag === flag);
	if (!target || target === col) return;
	const [item] = col.items.splice(index, 1);
	target.items.push(item);
}

async function discardLayout() {
	try {
		await ElMessageBox.confirm('本次排版调整尚未保存，放弃后将恢复到上次保存的草稿。', '放弃排版调整？', {
			type: 'warning', confirmButtonText: '放弃调整', cancelButtonText: '继续编辑',
		});
		rebuildCols();
		return true;
	} catch {
		return false;
	}
}

function confirmLayoutLeave() {
	if (saving.value || publishing.value) return false;
	return !layoutDirty.value || discardLayout();
}

async function reload() {
	const sequence = ++pageRequest;
	loading.value = true;
	loadError.value = false;
	try {
		const code = activePageCode.value;
		const [draftRes, typeRes, homeRes] = await Promise.all([ensurePortalDraft(code), listWidgetTypes(), code === 'home' ? getPortalHome() : null]);
		if (sequence !== pageRequest) return;
		const draft = draftRes?.data?.draft;
		const instRes = draft?.id ? await listWidgetInstances(draft.id) : null;
		if (sequence !== pageRequest) return;
		publishedVersion.value = draftRes?.data?.published_version || homeRes?.data?.page?.version || '';
		hasRelease.value = code === 'home' || draftRes?.data?.has_release === true;
		liveEnabled.value = draftRes?.data?.published?.status !== 0;
		homePage.value = draft ? { ...draft, version: draftRes?.data?.draft_version || '', published_version: publishedVersion.value } : null;
		types.value = unwrapList(typeRes);
		instances.value = draft?.id ? unwrapList(instRes).filter((w) => w.page === draft.id) : [];
		rebuildCols();
	} catch (e: any) {
		if (sequence !== pageRequest) return;
		loadError.value = true;
		homePage.value = null;
		ElMessage.error(e?.msg || '加载门户配置失败');
	} finally {
		if (sequence === pageRequest) loading.value = false;
	}
}

function selectPage(code: string) {
	if (loading.value || saving.value || publishing.value) return;
	if (code !== activePageCode.value) void router.replace({ query: { ...route.query, page: code === 'home' ? undefined : code } });
}

function refreshPageSettings(code: string) {
	if (code === activePageCode.value) void reload();
}

async function saveLayout() {
	if (!layoutDirty.value) return true;
	saving.value = true;
	try {
		const items: Array<Record<string, unknown>> = [];
		editCols.value.forEach((col) => {
			col.items.forEach((w, idx) => {
				items.push({ id: w.id, slot: col.flag, sort: idx + 1 });
			});
		});
		await batchLayout(items, {
			pageId: homePage.value?.id,
			pageVersion: homePage.value?.version,
			note: '管理员保存草稿排版',
		});
		ElMessage.success('草稿排版已保存，发布后对普通用户生效');
		savedLayout.value = currentLayout.value;
		await reload();
		return !loadError.value;
	} catch (e: any) {
		ElMessage.error(e?.msg || e?.response?.data?.msg || '保存失败，当前调整已保留');
		return false;
	} finally {
		saving.value = false;
	}
}

function openAdd() {
	Object.assign(form, emptyForm(), { slot: slots.value[0]?.flag || 'center' });
	formVisible.value = true;
}

function openEdit(row: any) {
	Object.assign(form, emptyForm(), {
		id: row.id,
		widget_type: row.widget_type,
		title: row.title,
		slot: row.slot,
		scope_type: row.scope_type,
		status: row.status,
		required: row.chrome?.personalizationRequired === true,
		audience: [...((row.scope_type === 1 ? row.target_role : row.target_dept) || [])],
		config: { ...(row.config || {}) },
		_row: row,
	});
	prepareSchemaConfig();
	formVisible.value = true;
	void loadCardAudience();
}

async function loadCardAudience() {
	const sequence = ++audienceRequest;
	const scope = form.scope_type;
	cardAudience.value = [];
	audienceFailed.value = false;
	audienceLoading.value = scope !== 3;
	if (scope === 3) return;
	try {
		const url = scope === 1 ? '/api/system/role/all_role/' : '/api/system/dept/all_dept/';
		const response = await request({ url, method: 'get' });
		if (audienceRequest === sequence) {
			cardAudience.value = unwrapList(response).map((item) => ({ id: Number(item.id), name: String(item.name || item.label || item.id) }));
		}
	} catch {
		if (audienceRequest === sequence) audienceFailed.value = true;
	} finally {
		if (audienceRequest === sequence) audienceLoading.value = false;
	}
}

function changeCardScope() {
	form.audience = [];
	void loadCardAudience();
}

function onTypePicked(id: number) {
	const t = types.value.find((x) => x.id === id);
	if (!t) return;
	if (!form.title) form.title = t.name;
	if (t.default_slot) form.slot = t.default_slot;
	form.config = {};
	const schema = t.config_schema || {};
	if (schema.dataSource?.items?.length) form.config.dataSource = schema.dataSource.items[0];
	if (schema.count?.default != null) form.config.count = schema.count.default;
	prepareSchemaConfig();
}

async function saveForm() {
	if (!form.title) return ElMessage.warning('请填写标题');
	if (!form.id && !form.widget_type) return ElMessage.warning('请选择组件类型');
	if (form.scope_type !== 3 && !form.audience.length) return ElMessage.warning('请选择至少一个可见对象');
	if (!syncSchemaConfig()) return;
	saving.value = true;
	try {
		const audience = {
			target_role: form.scope_type === 1 ? form.audience : [],
			target_dept: form.scope_type === 2 ? form.audience : [],
		};
		const chrome = { ...(form.id ? form._row?.chrome : {}), personalizationRequired: form.required };
		if (form.id) {
			await updateWidgetInstance(
				form.id,
				instancePayload(form._row, {
					title: form.title,
					slot: form.slot,
					scope_type: form.scope_type,
					status: form.status,
					config: form.config || {},
					chrome,
					...audience,
				})
			);
		} else {
			await createWidgetInstance({
				page: homePage.value.id,
				widget_type: form.widget_type,
				title: form.title,
				slot: form.slot,
				sort: 99,
				scope_type: form.scope_type,
				status: form.status,
				config: form.config || {},
				chrome,
				...audience,
				data_adapter: '',
			});
		}
		ElMessage.success('已保存');
		formVisible.value = false;
		await reload();
	} catch (e: any) {
		ElMessage.error(e?.msg || '保存失败');
	} finally {
		saving.value = false;
	}
}

async function removeInstance(row: any) {
	try {
		await ElMessageBox.confirm(`删除卡片「${row.title}」？全员首页不再显示（个人覆盖一并失效）。`, '删除卡片', {
			type: 'warning',
			confirmButtonText: '删除',
			cancelButtonText: '取消',
		});
	} catch {
		return;
	}
	await deleteWidgetInstance(row.id);
	ElMessage.success('已删除');
	await reload();
}

async function toggleType(row: any, field: 'status' | 'allow_user_add', v: boolean) {
	const patch = field === 'status' ? { status: v ? 1 : 0 } : { allow_user_add: v };
	await updateWidgetType(row.id, typePayload(row, patch));
	ElMessage.success('已更新');
	await reload();
}

async function goPreview() {
	if (!(await saveLayout())) return;
	const code = activePageCode.value;
	void router.push(
		code === 'home' ? { path: '/home', query: { preview: 'draft' } } : { name: 'portalTopic', params: { code }, query: { preview: 'draft' } }
	);
}

async function publishDraft() {
	if (homePage.value?.id && (await saveLayout())) publishReviewVisible.value = true;
}

async function openReleases() {
	releaseVisible.value = true;
	releaseLoading.value = true;
	try {
		const res: any = await listPortalReleases(activePageCode.value);
		releases.value = res?.data || [];
	} catch (e: any) {
		ElMessage.error(e?.msg || '加载发布历史失败');
	} finally {
		releaseLoading.value = false;
	}
}

async function rollbackRelease(release: any) {
	try {
		await ElMessageBox.confirm(
			`确定回滚到正式版本 v${release.version} 吗？当前正式版本和草稿都会生成新的回滚结果。${
				release.contract_state === 'bound' ? '将恢复已冻结的组件契约。' : '该历史版本未冻结组件契约，将使用当前类型定义。'
			}`,
			'确认回滚发布版本',
			{
				type: 'warning',
				confirmButtonText: '回滚',
				cancelButtonText: '取消',
			}
		);
	} catch {
		return;
	}
	releaseLoading.value = true;
	try {
		await rollbackPortalRelease(activePageCode.value, release.id, publishedVersion.value);
		ElMessage.success(`已回滚到正式版本 v${release.version}`);
		releaseVisible.value = false;
		await reload();
	} catch (e: any) {
		if (e?.code === 409 || e?.response?.status === 409) {
			ElMessage.warning('正式门户已被其他管理员更新，已刷新发布历史');
			await reload();
			await openReleases();
		} else {
			ElMessage.error(e?.msg || '发布版本回滚失败');
		}
	} finally {
		releaseLoading.value = false;
	}
}

async function openRevisions() {
	if (!homePage.value?.id) return;
	revisionVisible.value = true;
	revisionLoading.value = true;
	try {
		const res: any = await listLayoutRevisions(homePage.value.id);
		revisions.value = res?.data || [];
	} catch (e: any) {
		ElMessage.error(e?.msg || '加载布局历史失败');
	} finally {
		revisionLoading.value = false;
	}
}

async function loadAudit() {
	auditLoading.value = true;
	try {
		const res: any = await listPortalAuditLogs();
		auditLogs.value = unwrapList(res);
	} catch (e: any) {
		ElMessage.error(e?.msg || '加载操作审计失败');
	} finally {
		auditLoading.value = false;
	}
}

async function loadRollout() {
	rolloutLoading.value = true;
	try {
		const res: any = await getPortalHomeRollout();
		const data = res?.data || {};
		rollout.enabled = Boolean(data.enabled);
		rollout.environmentsText = (data.environments || []).join(',');
		rollout.departmentIdsText = (data.department_ids || []).join(',');
		rollout.fallback_enabled = Boolean(data.fallback_enabled);
		rollout.failure_threshold = Number(data.failure_threshold || 1);
		rollout.environment = data.environment || 'local';
		rollout.decision = data.decision || null;
	} catch (e: any) {
		ElMessage.error(e?.msg || '加载首页灰度策略失败');
	} finally {
		rolloutLoading.value = false;
	}
}

function parseRolloutIds(value: string) {
	const parts = String(value || '')
		.split(/[，,\s]+/)
		.map((item) => item.trim())
		.filter(Boolean);
	const ids = parts.map((item) => Number(item));
	if (ids.some((item) => !Number.isInteger(item) || item < 1)) throw new Error('部门 ID 必须是正整数');
	return [...new Set(ids)];
}

function parseRolloutEnvironments(value: string) {
	const environments = String(value || '')
		.split(/[，,\s]+/)
		.map((item) => item.trim())
		.filter(Boolean);
	if (environments.some((item) => !/^[A-Za-z0-9_.-]{1,32}$/.test(item))) throw new Error('环境标识格式不合法');
	return [...new Set(environments)];
}

async function saveRollout() {
	let environments: string[];
	let departmentIds: number[];
	try {
		environments = parseRolloutEnvironments(rollout.environmentsText);
		departmentIds = parseRolloutIds(rollout.departmentIdsText);
	} catch (e: any) {
		ElMessage.warning(e?.message || '灰度范围填写不合法');
		return;
	}
	rolloutSaving.value = true;
	try {
		const res: any = await updatePortalHomeRollout({
			enabled: Boolean(rollout.enabled),
			environments,
			department_ids: departmentIds,
			fallback_enabled: Boolean(rollout.fallback_enabled),
			failure_threshold: Number(rollout.failure_threshold || 1),
		});
		const data = res?.data || {};
		rollout.environment = data.environment || rollout.environment;
		rollout.decision = data.decision || null;
		ElMessage.success('首页灰度与回退策略已保存，并已记录审计');
	} catch (e: any) {
		ElMessage.error(e?.msg || '保存首页灰度策略失败');
	} finally {
		rolloutSaving.value = false;
	}
}

function handleTabChange(name: string | number) {
	if (String(name) === 'audit') loadAudit();
	if (String(name) === 'rollout') loadRollout();
}

async function rollback(revision: any) {
	try {
		await ElMessageBox.confirm(`确定回滚到 ${revision.created_at || '选定版本'} 吗？当前布局会自动生成一个回滚前快照。`, '确认回滚', {
			type: 'warning',
			confirmButtonText: '回滚',
			cancelButtonText: '取消',
		});
	} catch {
		return;
	}
	if (!homePage.value?.id) return;
	revisionLoading.value = true;
	try {
		await rollbackLayout(homePage.value.id, revision.id, homePage.value.version);
		ElMessage.success('布局已回滚');
		revisionVisible.value = false;
		await reload();
	} catch (e: any) {
		if (e?.code === 409 || e?.response?.status === 409) {
			ElMessage.warning('模板已被其他人更新，已刷新历史版本，请重新选择');
			await reload();
			await openRevisions();
		} else {
			ElMessage.error(e?.msg || '回滚失败');
		}
	} finally {
		revisionLoading.value = false;
	}
}

watch(
	activePageCode,
	() => {
		homePage.value = null;
		tab.value = 'layout';
		void reload();
	},
	{ immediate: true }
);
onBeforeUnmount(() => pageRequest++);
onBeforeRouteLeave(confirmLayoutLeave);
onBeforeRouteUpdate((to, from) => to.query.page === from.query.page ? true : confirmLayoutLeave());
watch(layoutDirty, (value, _, cleanup) => {
	if (!value) return;
	const beforeUnload = (event: BeforeUnloadEvent) => {
		event.preventDefault();
		event.returnValue = '';
	};
	window.addEventListener('beforeunload', beforeUnload);
	cleanup(() => window.removeEventListener('beforeunload', beforeUnload));
});
</script>

<style scoped>
.portal-admin__overview {
	display: flex;
	flex-wrap: wrap;
	justify-content: space-between;
	align-items: flex-end;
	gap: var(--dms-space-4);
	padding: var(--dms-space-5);
	border: 1px solid var(--dms-card-border);
	border-inline-start: var(--dms-space-1) solid var(--el-color-primary);
	border-radius: var(--dms-radius-lg);
	background: var(--dms-card-bg);
}
.portal-admin__overview h2 {
	margin: var(--dms-space-2) 0;
	color: var(--dms-text-primary);
	font-size: var(--dms-font-xxl);
	overflow-wrap: anywhere;
}
.portal-admin__overview p {
	margin: 0;
	color: var(--dms-text-regular);
	font-size: var(--dms-font-sm);
}
.portal-admin__overview-status,
.portal-admin__overview-actions,
.portal-admin__layout-actions {
	display: flex;
	align-items: center;
	gap: var(--dms-space-2);
	flex-wrap: wrap;
}
.portal-admin__overview-status {
	color: var(--dms-text-regular);
	font-size: var(--dms-font-sm);
}
.portal-admin__overview-actions :deep(.el-button),
.portal-admin__layout-actions :deep(.el-button) {
	margin-inline-start: 0;
}
.portal-admin__section-count {
	color: var(--dms-text-regular);
	font-size: var(--dms-font-xs);
}
.portal-admin__section-toolbar {
	margin-bottom: var(--dms-space-3);
}
.portal-admin__filters {
	display: flex;
	align-items: center;
	gap: var(--dms-space-2);
	min-width: 0;
	flex: 1 1 720px;
	flex-wrap: wrap;
}
.portal-admin__filter-control {
	width: var(--dms-page-control-width);
	min-width: 0;
}
.portal-admin__filter-control--keyword {
	width: var(--dms-page-control-wide);
}
.portal-admin__hint {
	margin: var(--dms-space-1) 0 0;
	font-size: var(--dms-font-sm);
	color: var(--dms-text-secondary);
	line-height: 1.5;
}
.portal-admin__required {
	display: inline-flex;
	align-items: center;
	gap: var(--dms-space-2);
	cursor: pointer;
}
.portal-admin__required input {
	margin: 0;
	accent-color: var(--el-color-primary);
}
#portal-required-help {
	width: 100%;
}
.portal-admin__toolbar {
	display: flex;
	align-items: center;
	gap: var(--dms-space-2);
	margin-bottom: var(--dms-space-3);
	flex-wrap: wrap;
	justify-content: space-between;
}
.portal-admin__published-version {
	font-size: var(--dms-font-sm);
	color: var(--dms-text-regular);
}
.portal-admin__table {
	max-width: 100%;
}
.portal-admin__row-actions {
	display: flex;
	align-items: center;
	justify-content: center;
	gap: 4px;
	min-width: 0;
}
.portal-admin__row-actions--single {
	justify-content: flex-start;
}
.portal-admin__row-actions :deep(.el-button) {
	margin-left: 0;
}
.portal-admin__action-button {
	min-width: 0;
	padding-inline: 4px;
	white-space: nowrap;
}
.portal-admin__columns {
	display: flex;
	gap: var(--dms-card-gap);
	align-items: flex-start;
}
.portal-admin__column {
	background: var(--dms-page-bg-deep);
	border-radius: var(--dms-radius-md);
	padding: var(--dms-space-3);
	min-height: 240px;
	min-width: 0;
}
.portal-admin__column-title {
	display: flex;
	justify-content: space-between;
	flex-wrap: wrap;
	gap: var(--dms-space-2);
	font-size: var(--dms-font-sm);
	color: var(--dms-text-regular);
	margin-bottom: var(--dms-space-3);
}
.portal-admin__drag-body {
	display: flex;
	flex-direction: column;
	gap: var(--dms-space-2);
	min-height: 160px;
}
.portal-admin__drag-body--empty {
	display: grid;
	place-items: center;
	border: 1px dashed var(--dms-line);
	border-radius: var(--dms-radius-md);
}
.portal-admin__drag-body--empty::before {
	content: '拖到这里';
	color: var(--dms-text-regular);
	font-size: var(--dms-font-sm);
	pointer-events: none;
}
.portal-admin__drag-item {
	background: var(--dms-card-bg);
	border: 1px solid var(--dms-card-border);
	border-radius: var(--dms-radius-md);
	padding: var(--dms-space-3);
}
.portal-admin__drag-heading,
.portal-admin__drag-controls {
	display: flex;
	align-items: center;
	flex-wrap: wrap;
	gap: var(--dms-space-2);
}
.portal-admin__drag-heading {
	cursor: grab;
	touch-action: none;
}
.portal-admin__drag-controls {
	margin-top: var(--dms-space-2);
	justify-content: space-between;
}
.portal-admin__drag-handle {
	color: var(--dms-text-secondary);
}
.portal-admin__drag-info {
	min-width: 0;
	flex: 1;
}
.portal-admin__drag-name {
	font-size: var(--dms-font-md);
	color: var(--dms-text-primary);
	font-weight: 650;
	overflow-wrap: anywhere;
}
.portal-admin__drag-meta {
	font-size: var(--dms-font-xs);
	color: var(--dms-text-regular);
}
.portal-admin__muted {
	color: var(--dms-text-placeholder);
	font-size: var(--dms-font-sm);
}
.portal-admin__schema-control {
	width: 100%;
}
.portal-admin__schema-note {
	width: 100%;
	margin-top: 4px;
	font-size: var(--dms-font-xs);
	line-height: 1.4;
	color: var(--dms-text-secondary);
}
.portal-admin__schema-tip {
	margin-bottom: var(--dms-space-3);
}
.portal-admin__schema-empty {
	padding: var(--dms-space-5);
	border: 1px dashed var(--dms-line);
	border-radius: var(--dms-radius-md);
	color: var(--dms-text-secondary);
	text-align: center;
}
.portal-admin__schema-row {
	margin-bottom: var(--dms-space-3);
	padding: var(--dms-space-3);
	border: 1px solid var(--dms-line);
	border-radius: var(--dms-radius-md);
	background: var(--dms-page-bg-deep);
}
.portal-admin__schema-row-header {
	display: flex;
	align-items: center;
	justify-content: space-between;
	margin-bottom: var(--dms-space-2);
	font-size: var(--dms-font-sm);
	font-weight: 600;
	color: var(--dms-text-primary);
}
.portal-admin__schema-footer {
	display: flex;
	align-items: center;
	gap: var(--dms-space-3);
	flex-wrap: wrap;
}
.portal-admin__schema-footer .portal-admin__hint {
	margin-top: 0;
	flex: 1 1 260px;
}
.portal-admin__schema-validation {
	margin-top: var(--dms-space-3);
}
.portal-admin__schema-preview {
	margin-top: var(--dms-space-4);
	border-top: 1px solid var(--dms-line);
	border-bottom: 1px solid var(--dms-line);
}
.portal-admin__schema-preview-title {
	margin-right: var(--dms-space-2);
	font-weight: 600;
}
.portal-admin__schema-preview-tip {
	margin-bottom: var(--dms-space-3);
}
.portal-admin__schema-preview :deep(.el-collapse-item__content) {
	padding-bottom: var(--dms-space-3);
}
.portal-admin__schema-preview :deep(.lowcode-schema-form) {
	padding: var(--dms-space-3);
	border: 1px solid var(--dms-line-lighter);
	border-radius: var(--dms-radius-md);
	background: var(--dms-page-bg-deep);
}
.portal-admin__schema-row :deep(.el-form-item) {
	width: 100%;
	margin-bottom: var(--dms-space-2);
}
.portal-admin__schema-row :deep(.el-form-item__content) {
	min-width: 0;
}
.portal-admin__schema-row :deep(.el-input),
.portal-admin__schema-row :deep(.el-select) {
	width: 100%;
}
:deep(.portal-admin__dialog.el-dialog) {
	max-width: calc(100vw - 24px);
}
:deep(.portal-admin__dialog .el-dialog__body) {
	max-height: calc(100vh - 190px);
	overflow: auto;
	box-sizing: border-box;
}
.portal-admin__dialog :deep(.el-input),
.portal-admin__dialog :deep(.el-select),
.portal-admin__dialog :deep(.el-input-number) {
	width: 100%;
}
.portal-admin__revision-tip {
	margin-bottom: var(--dms-space-3);
}
.portal-admin__rollout-tip {
	max-width: 900px;
	margin-bottom: var(--dms-space-4);
}
.portal-admin__rollout-form {
	max-width: 900px;
	padding: var(--dms-space-4);
	border: 1px solid var(--dms-line);
	border-radius: var(--dms-radius-md);
	background: var(--dms-card-bg);
}
.portal-admin__rollout-inline-hint {
	display: inline-block;
	margin-left: var(--dms-space-3);
}
:deep(.portal-ghost) {
	opacity: 0.5;
	background: var(--dms-drag-placeholder-bg);
	border: 1px dashed var(--dms-drag-placeholder-border);
}
:deep(.portal-chosen) {
	box-shadow: var(--dms-shadow-card-hover);
	border-color: var(--dms-color-primary);
}
@media (max-width: 1200px) {
	.portal-admin__columns {
		flex-wrap: wrap;
	}
	.portal-admin__column {
		width: 100% !important;
		flex: none !important;
	}
}
@media (max-width: 600px) {
	.portal-admin__overview {
		padding: var(--dms-space-4);
	}
	.portal-admin__section-count {
		width: 100%;
	}
	.portal-admin__filter-control,
	.portal-admin__filter-control--keyword {
		width: 100%;
	}
	.portal-admin__published-version {
		flex-basis: 100%;
	}
}
</style>
