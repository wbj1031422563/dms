<template>
  <div v-loading="loading" class="capability-center">
    <div class="capability-center__toolbar">
      <div>
        <h3>API 能力目录</h3>
        <p>登记子系统可供统一助手使用的 API，经过审核并启用后才会投影到 Agent/MCP 目录。</p>
      </div>
      <div class="capability-center__actions">
        <el-button :icon="Refresh" @click="loadAll">刷新</el-button>
        <el-button type="primary" @click="openCreate">新增能力</el-button>
      </div>
    </div>

    <el-alert
      title="已审核并启用的 GET 只读能力可由助手按权限调用，管理员也可在此页试调用；调用会记录脱敏审计和超时状态。POST/PUT/PATCH/DELETE 仍需后续绑定受控流程动作。"
      type="info"
      :closable="false"
      show-icon
      class="capability-center__alert"
    />

    <div class="capability-center__filters">
      <el-select v-model="filters.app" clearable filterable placeholder="所属系统" @change="loadCapabilities">
        <el-option v-for="app in apps" :key="app.id" :label="appLabel(app)" :value="app.id" />
      </el-select>
      <el-select v-model="filters.review_status" clearable placeholder="审核状态" @change="loadCapabilities">
        <el-option label="草稿" value="draft" />
        <el-option label="待审核" value="pending" />
        <el-option label="已审核" value="approved" />
        <el-option label="已驳回" value="rejected" />
      </el-select>
      <el-input v-model="filters.search" clearable placeholder="搜索编码、名称或路径" @keyup.enter="loadCapabilities" @clear="loadCapabilities">
        <template #append><el-button :icon="Search" @click="loadCapabilities" /></template>
      </el-input>
    </div>

    <el-table :data="capabilities" row-key="id" border stripe class="capability-center__table" empty-text="暂无能力登记">
      <el-table-column label="所属系统" min-width="150">
        <template #default="{ row }">
          <div>{{ row.app_name || '-' }}</div>
          <small>{{ row.system_code || '未登记 system_code' }}</small>
        </template>
      </el-table-column>
      <el-table-column label="能力" min-width="220">
        <template #default="{ row }">
          <div class="capability-center__name">{{ row.name }}</div>
          <code>{{ row.code }}</code>
          <small>{{ row.description || '暂无说明' }}</small>
        </template>
      </el-table-column>
      <el-table-column label="接口" min-width="230">
        <template #default="{ row }"><code>{{ row.method }} {{ row.path }}</code></template>
      </el-table-column>
      <el-table-column label="风险" width="100">
        <template #default="{ row }"><el-tag :type="riskType(row.risk_level)" size="small">{{ row.risk_level_label || row.risk_level }}</el-tag></template>
      </el-table-column>
      <el-table-column label="治理状态" width="150">
        <template #default="{ row }">
          <el-tag :type="reviewType(row.review_status)" size="small">{{ row.review_status_label || row.review_status }}</el-tag>
          <el-tag v-if="row.is_enabled" type="success" size="small" class="capability-center__enabled">运行中</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="确认/审计" width="120">
        <template #default="{ row }">
          <div>{{ row.requires_confirmation ? '需确认' : '无需确认' }}</div>
          <small>{{ row.audit_required ? '记录审计' : '不记录审计' }}</small>
        </template>
      </el-table-column>
      <el-table-column label="调用范围" min-width="150">
        <template #default="{ row }">
          <el-tag size="small" effect="plain">{{ row.access_scope_label || scopeLabel(row.access_scope) }}</el-tag>
          <small v-if="row.access_scope === 'role'">{{ (row.target_role_names || []).join('、') || '未配置角色' }}</small>
          <small v-else-if="row.access_scope === 'dept'">{{ (row.target_dept_names || []).join('、') || '未配置部门' }}</small>
        </template>
      </el-table-column>
      <el-table-column label="操作" fixed="right" width="310">
        <template #default="{ row }">
          <el-button v-if="row.review_status === 'approved' && row.is_enabled && row.method === 'GET' && row.operation === 'read'" link type="success" @click="openProbe(row)">试调用</el-button>
          <el-button v-if="row.review_status === 'draft' || row.review_status === 'rejected'" link type="primary" @click="submitReview(row)">提交审核</el-button>
          <template v-if="row.review_status === 'pending'">
            <el-button link type="success" @click="approve(row)">通过</el-button>
            <el-button link type="danger" @click="reject(row)">驳回</el-button>
          </template>
          <el-button v-if="row.review_status === 'approved' && !row.is_enabled" link type="success" @click="enable(row)">启用</el-button>
          <el-button v-if="row.is_enabled" link type="warning" @click="disable(row)">停用</el-button>
          <el-button link @click="openEdit(row)">编辑</el-button>
          <el-button link type="danger" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="probeDialogVisible" :title="`试调用只读 API · ${probeCapability?.name || ''}`" width="820px" destroy-on-close>
      <template v-if="probeCapability">
        <el-alert
          title="管理员只读验证"
          description="本入口只能调用已审核并启用的 GET 只读能力。请求仍会执行服务端主机白名单、输入 Schema、超时和脱敏审计策略。"
          type="warning"
          :closable="false"
          show-icon
          class="capability-center__form-alert"
        />
        <el-descriptions :column="2" border size="small" class="capability-center__probe-meta">
          <el-descriptions-item label="所属系统">{{ probeCapability.app_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="接口"><code>{{ probeCapability.method }} {{ probeCapability.path }}</code></el-descriptions-item>
          <el-descriptions-item label="能力编码" :span="2"><code>{{ probeCapability.code }}</code></el-descriptions-item>
        </el-descriptions>
        <el-row :gutter="16" class="capability-center__probe-grid">
          <el-col :span="14">
            <h4>输入参数 JSON</h4>
            <el-input v-model="probeArgumentsText" type="textarea" :rows="12" spellcheck="false" />
          </el-col>
          <el-col :span="10">
            <h4>登记的输入结构</h4>
            <pre>{{ JSON.stringify(probeCapability.input_schema || {}, null, 2) }}</pre>
          </el-col>
        </el-row>
        <div v-if="probeResult" class="capability-center__probe-result">
          <h4>最近一次结果（服务端已脱敏）</h4>
          <pre>{{ JSON.stringify(probeResult, null, 2) }}</pre>
        </div>
      </template>
      <template #footer>
        <el-button @click="probeDialogVisible = false">关闭</el-button>
        <el-button type="success" :loading="probeLoading" @click="submitProbe">执行只读试调用</el-button>
      </template>
    </el-dialog>

    <div class="capability-center__audit-toolbar">
      <div>
        <h4>调用审计</h4>
        <p>仅展示最近的脱敏调用摘要，不包含目标系统响应正文或服务端凭证。</p>
      </div>
      <el-button :icon="Refresh" :loading="invocationsLoading" @click="loadInvocations">刷新记录</el-button>
    </div>
    <el-table v-loading="invocationsLoading" :data="invocations" row-key="invocation_id" border stripe class="capability-center__table capability-center__audit-table" empty-text="暂无调用记录">
      <el-table-column label="时间" width="170">
        <template #default="{ row }">{{ formatDateTime(row.started_at || row.create_datetime) }}</template>
      </el-table-column>
      <el-table-column label="能力" min-width="230">
        <template #default="{ row }"><div>{{ row.capability_name || '-' }}</div><code>{{ row.capability_code || '-' }}</code></template>
      </el-table-column>
      <el-table-column label="系统/调用人" min-width="170">
        <template #default="{ row }"><div>{{ row.app_name || '-' }}</div><small>{{ row.actor_name || '系统调用' }}</small></template>
      </el-table-column>
      <el-table-column label="状态" width="100"><template #default="{ row }"><el-tag :type="invocationStatusType(row.status)" size="small">{{ invocationStatusLabel(row.status) }}</el-tag></template></el-table-column>
      <el-table-column label="HTTP/耗时" width="120"><template #default="{ row }">{{ row.result?.status_code || '-' }} / {{ row.duration_ms ?? '-' }} ms</template></el-table-column>
      <el-table-column label="结果摘要" min-width="220"><template #default="{ row }"><span class="capability-center__audit-result">{{ row.error_message || JSON.stringify(row.result || {}) }}</span></template></el-table-column>
    </el-table>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑 API 能力' : '新增 API 能力'" width="760px" class="capability-center__dialog">
      <el-form label-width="120px" class="capability-center__form">
        <el-alert v-if="editingId" title="修改能力定义会自动退回草稿并停用，需重新提交审核。" type="warning" :closable="false" class="capability-center__form-alert" />
        <el-form-item label="所属系统" required>
          <el-select v-model="form.app" filterable placeholder="选择已登记系统">
            <el-option v-for="app in apps" :key="app.id" :label="appLabel(app)" :value="app.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="能力编码" required>
          <el-input v-model="form.code" placeholder="例如 material.inventory.search" />
        </el-form-item>
        <el-form-item label="能力名称" required><el-input v-model="form.name" placeholder="例如 查询耗材库存" /></el-form-item>
        <el-form-item label="能力说明"><el-input v-model="form.description" type="textarea" :rows="2" placeholder="说明返回什么数据或执行什么动作" /></el-form-item>
        <el-row :gutter="16">
          <el-col :span="8"><el-form-item label="HTTP 方法" required><el-select v-model="form.method"><el-option v-for="method in methods" :key="method" :label="method" :value="method" /></el-select></el-form-item></el-col>
          <el-col :span="16"><el-form-item label="相对路径" required><el-input v-model="form.path" placeholder="/api/materials/inventory" /></el-form-item></el-col>
        </el-row>
        <el-row :gutter="16">
          <el-col :span="8"><el-form-item label="操作类型" required><el-select v-model="form.operation" @change="handleOperationChange"><el-option label="查询/读取" value="read" /><el-option label="业务动作" value="action" /></el-select></el-form-item></el-col>
          <el-col :span="8"><el-form-item label="风险等级" required><el-select v-model="form.risk_level"><el-option label="低风险" value="low" /><el-option label="需确认" value="confirm" /><el-option label="管理员" value="admin" /></el-select></el-form-item></el-col>
          <el-col :span="8"><el-form-item label="超时秒数"><el-input-number v-model="form.timeout_seconds" :min="1" :max="60" /></el-form-item></el-col>
        </el-row>
        <el-row :gutter="16">
          <el-col :span="8"><el-form-item label="业务权限编码"><el-input v-model="form.permission_code" placeholder="可选，如 material.read" /></el-form-item></el-col>
          <el-col :span="8"><el-form-item label="能力版本"><el-input v-model="form.version" placeholder="v1" /></el-form-item></el-col>
          <el-col :span="8"><el-form-item label="确认策略"><el-switch v-model="form.requires_confirmation" active-text="需确认" /></el-form-item></el-col>
        </el-row>
        <el-form-item label="调用范围" required>
          <el-select v-model="form.access_scope" class="capability-center__full" @change="handleScopeChange">
            <el-option label="继承系统入口范围" value="inherit_app" />
            <el-option label="系统可见用户" value="all" />
            <el-option label="指定角色" value="role" />
            <el-option label="指定部门" value="dept" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="form.access_scope === 'role'" label="可调用角色" required>
          <el-select v-model="form.target_role" class="capability-center__full" multiple filterable collapse-tags placeholder="选择本地角色">
            <el-option v-for="role in localRoles" :key="role.id" :label="`${role.name} · ${role.key}`" :value="role.id" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="form.access_scope === 'dept'" label="可调用部门" required>
          <el-tree-select v-model="form.target_dept" class="capability-center__full" :data="localDepts" node-key="id" filterable multiple check-strictly collapse-tags :props="{ label: 'name', value: 'id', children: 'children' }" placeholder="选择本地部门" />
        </el-form-item>
        <el-form-item label="执行约束">
          <el-space wrap>
            <el-checkbox v-model="form.idempotency_required">要求幂等键</el-checkbox>
            <el-checkbox v-model="form.audit_required">记录审计</el-checkbox>
          </el-space>
        </el-form-item>
        <el-form-item label="输入字段 JSON"><el-input v-model="form.input_schema_text" type="textarea" :rows="4" placeholder='{"keyword":{"type":"string","required":true}}' /></el-form-item>
        <el-form-item label="输出字段 JSON"><el-input v-model="form.output_schema_text" type="textarea" :rows="4" placeholder='{"items":{"type":"array"}}' /></el-form-item>
      </el-form>
      <template #footer><el-button @click="dialogVisible = false">取消</el-button><el-button type="primary" :loading="saving" @click="save">保存登记</el-button></template>
    </el-dialog>
  </div>
</template>

<script lang="ts" setup>
import { onMounted, reactive, ref } from 'vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import { Refresh, Search } from '@element-plus/icons-vue';
import {
  AddCapability,
  ApproveCapability,
  DeleteCapability,
  DisableCapability,
  EnableCapability,
  GetCapabilities,
  UpdateCapability,
  ProbeCapability,
  RejectCapability,
  SubmitCapabilityReview,
  GetCapabilityInvocations,
  GetLocalIAMOptions,
} from './api';
import { GetList } from './api';

const loading = ref(false);
const saving = ref(false);
const apps = ref<any[]>([]);
const localRoles = ref<any[]>([]);
const localDepts = ref<any[]>([]);
const capabilities = ref<any[]>([]);
const invocations = ref<any[]>([]);
const invocationsLoading = ref(false);
const probeDialogVisible = ref(false);
const probeLoading = ref(false);
const probeArgumentsText = ref('{}');
const probeCapability = ref<any | null>(null);
const probeResult = ref<Record<string, any> | null>(null);
const dialogVisible = ref(false);
const editingId = ref<number | null>(null);
const filters = reactive({ app: '' as number | '', review_status: '', search: '' });
const methods = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'];

const emptyForm = () => ({
  app: '' as number | '',
  code: '',
  name: '',
  description: '',
  method: 'GET',
  path: '',
  operation: 'read',
  risk_level: 'low',
  requires_confirmation: false,
  permission_code: '',
  timeout_seconds: 10,
  idempotency_required: false,
  audit_required: true,
  version: 'v1',
  input_schema_text: '{}',
  output_schema_text: '{}',
  access_scope: 'inherit_app',
  target_role: [] as number[],
  target_dept: [] as number[],
});
const form = reactive(emptyForm());

function appLabel(app: any) {
  return `${app.name || '未命名系统'}${app.system_code ? `（${app.system_code}）` : ''}`;
}

function riskType(value: string) {
  return value === 'admin' ? 'danger' : value === 'confirm' ? 'warning' : 'success';
}

function reviewType(value: string) {
  return value === 'approved' ? 'success' : value === 'pending' ? 'warning' : value === 'rejected' ? 'danger' : 'info';
}

function resetForm() {
  Object.assign(form, emptyForm());
  editingId.value = null;
}

function openCreate() {
  resetForm();
  dialogVisible.value = true;
}

function openEdit(row: any) {
  resetForm();
  editingId.value = row.id;
  Object.assign(form, {
    app: row.app,
    code: row.code || '',
    name: row.name || '',
    description: row.description || '',
    method: row.method || 'GET',
    path: row.path || '',
    operation: row.operation || 'read',
    risk_level: row.risk_level || 'low',
    requires_confirmation: !!row.requires_confirmation,
    permission_code: row.permission_code || '',
    timeout_seconds: row.timeout_seconds || 10,
    idempotency_required: !!row.idempotency_required,
    audit_required: row.audit_required !== false,
    version: row.version || 'v1',
    input_schema_text: JSON.stringify(row.input_schema || {}, null, 2),
    output_schema_text: JSON.stringify(row.output_schema || {}, null, 2),
    access_scope: row.access_scope || 'inherit_app',
    target_role: row.target_role || [],
    target_dept: row.target_dept || [],
  });
  dialogVisible.value = true;
}

function handleOperationChange(value: string) {
  if (value === 'read') {
    form.method = 'GET';
    form.risk_level = 'low';
    form.requires_confirmation = false;
  } else {
    if (form.method === 'GET') form.method = 'POST';
    if (form.risk_level === 'low') form.risk_level = 'confirm';
    form.requires_confirmation = true;
    form.idempotency_required = true;
    form.audit_required = true;
  }
}

function handleScopeChange(value: string) {
  if (value !== 'role') form.target_role = [];
  if (value !== 'dept') form.target_dept = [];
}

function scopeLabel(value: string) {
  return ({ inherit_app: '继承系统入口范围', all: '系统可见用户', role: '指定角色', dept: '指定部门' } as Record<string, string>)[value] || '未配置';
}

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

async function loadIAMOptions() {
  const responses: any[] = await GetLocalIAMOptions();
  if (responses?.[0]?.code === 2000) localRoles.value = responses[0].data || [];
  if (responses?.[1]?.code === 2000) localDepts.value = buildDeptTree(responses[1].data || []);
}

function openProbe(row: any) {
  probeCapability.value = row;
  probeArgumentsText.value = '{}';
  probeResult.value = null;
  probeDialogVisible.value = true;
}

async function submitProbe() {
  if (!probeCapability.value) return;
  let argumentsValue: Record<string, unknown>;
  try {
    const parsed = JSON.parse(probeArgumentsText.value || '{}');
    if (!parsed || Array.isArray(parsed) || typeof parsed !== 'object') throw new Error('not-object');
    argumentsValue = parsed;
  } catch {
    ElMessage.warning('输入参数必须是 JSON 对象');
    return;
  }
  probeLoading.value = true;
  try {
    const response: any = await ProbeCapability(probeCapability.value.id, argumentsValue);
    probeResult.value = response?.data?.result || response?.data || {};
    ElMessage.success('只读 API 试调用成功');
    await loadInvocations();
  } catch (error: any) {
    ElMessage.error(error?.msg || '只读 API 试调用失败');
  } finally {
    probeLoading.value = false;
  }
}

function parseSchema(text: string, label: string) {
  try {
    const parsed = JSON.parse(text || '{}');
    if (!parsed || Array.isArray(parsed) || typeof parsed !== 'object') throw new Error('not-object');
    return parsed;
  } catch {
    throw new Error(`${label}必须是 JSON 对象`);
  }
}

async function loadApps() {
  const response: any = await GetList({ page: 1, limit: 200 });
  const data = response?.data;
  apps.value = Array.isArray(data) ? data : data?.results || [];
}

async function loadCapabilities() {
  const params: Record<string, any> = { page: 1, limit: 200 };
  if (filters.app) params.app = filters.app;
  if (filters.review_status) params.review_status = filters.review_status;
  if (filters.search.trim()) params.search = filters.search.trim();
  const response: any = await GetCapabilities(params);
  const data = response?.data;
  capabilities.value = Array.isArray(data) ? data : data?.results || [];
}

async function loadInvocations() {
  invocationsLoading.value = true;
  try {
    const response: any = await GetCapabilityInvocations({ limit: 100 });
    invocations.value = response?.data?.items || [];
  } finally {
    invocationsLoading.value = false;
  }
}

async function loadAll() {
  loading.value = true;
  try {
    await Promise.all([loadApps(), loadCapabilities(), loadInvocations(), loadIAMOptions()]);
  } catch (error: any) {
    ElMessage.error(error?.msg || '能力目录加载失败');
  } finally {
    loading.value = false;
  }
}

function formatDateTime(value: string) {
  if (!value) return '-';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN', { hour12: false });
}

function invocationStatusLabel(value: string) {
  return ({ running: '执行中', completed: '已完成', failed: '已失败', timeout: '已超时' } as Record<string, string>)[value] || value || '未知';
}

function invocationStatusType(value: string) {
  return ({ running: 'warning', completed: 'success', failed: 'danger', timeout: 'danger' } as Record<string, any>)[value] || 'info';
}

async function save() {
  if (!form.app || !form.code.trim() || !form.name.trim() || !form.path.trim()) return ElMessage.warning('请填写所属系统、能力编码、名称和相对路径');
  let input_schema: Record<string, any>;
  let output_schema: Record<string, any>;
  try {
    input_schema = parseSchema(form.input_schema_text, '输入字段');
    output_schema = parseSchema(form.output_schema_text, '输出字段');
  } catch (error: any) {
    return ElMessage.warning(error.message);
  }
  if (form.access_scope === 'role' && !form.target_role.length) return ElMessage.warning('指定角色范围至少选择一个本地角色');
  if (form.access_scope === 'dept' && !form.target_dept.length) return ElMessage.warning('指定部门范围至少选择一个本地部门');
  saving.value = true;
  try {
    const payload: any = {
      app: form.app,
      code: form.code.trim(),
      name: form.name.trim(),
      description: form.description.trim(),
      method: form.method,
      path: form.path.trim(),
      operation: form.operation,
      risk_level: form.risk_level,
      requires_confirmation: form.requires_confirmation,
      permission_code: form.permission_code.trim(),
      timeout_seconds: form.timeout_seconds,
      idempotency_required: form.idempotency_required,
      audit_required: form.audit_required,
      version: form.version.trim() || 'v1',
      access_scope: form.access_scope,
      target_role: form.target_role,
      target_dept: form.target_dept,
      input_schema,
      output_schema,
    };
    if (editingId.value) {
      payload.id = editingId.value;
      await UpdateCapability(payload);
    } else {
      await AddCapability(payload);
    }
    ElMessage.success(editingId.value ? '能力登记已更新，并退回草稿' : '能力登记已创建');
    dialogVisible.value = false;
    await loadCapabilities();
  } catch (error: any) {
    ElMessage.error(error?.msg || '能力登记保存失败');
  } finally {
    saving.value = false;
  }
}

async function submitReview(row: any) {
  await SubmitCapabilityReview(row.id);
  ElMessage.success('已提交审核');
  await loadCapabilities();
}

async function approve(row: any) {
  await ApproveCapability(row.id);
  ElMessage.success('能力已审核通过，请再次确认后启用');
  await loadCapabilities();
}

async function reject(row: any) {
  const { value } = await ElMessageBox.prompt('请输入驳回原因', '驳回能力', { inputPlaceholder: '例如：路径未经过 API 白名单审批' });
  await RejectCapability(row.id, value || '请补充能力定义和安全边界');
  ElMessage.warning('能力已驳回');
  await loadCapabilities();
}

async function enable(row: any) {
  await ElMessageBox.confirm('启用后该能力会进入 Agent/MCP 只读目录，当前仍不会自动执行 API。确定启用吗？', '确认启用', { type: 'warning' });
  await EnableCapability(row.id);
  ElMessage.success('能力已启用');
  await loadCapabilities();
}

async function disable(row: any) {
  await DisableCapability(row.id);
  ElMessage.success('能力已停用');
  await loadCapabilities();
}

async function remove(row: any) {
  await ElMessageBox.confirm(`确定删除“${row.name}”吗？`, '删除能力', { type: 'warning' });
  await DeleteCapability(row.id);
  ElMessage.success('能力已删除');
  await loadCapabilities();
}

defineExpose({ reload: loadAll });
onMounted(loadAll);
</script>

<style scoped lang="scss">
.capability-center { height: 100%; min-height: 0; padding: 4px 4px 24px; overflow: auto; }
.capability-center__toolbar, .capability-center__actions { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.capability-center__toolbar { margin-bottom: 16px; h3 { margin: 0 0 6px; font-size: 20px; color: var(--el-text-color-primary); } p { margin: 0; color: var(--el-text-color-secondary); font-size: 13px; } }
.capability-center__actions { justify-content: flex-end; flex-wrap: wrap; }
.capability-center__alert { margin-bottom: 16px; }
.capability-center__filters { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 12px; }
.capability-center__filters .el-select { width: 180px; }
.capability-center__filters .el-input { width: 300px; }
.capability-center__table { min-width: 1050px; }
.capability-center__table small { display: block; margin-top: 3px; color: var(--el-text-color-secondary); font-size: 12px; }
.capability-center__table code { color: var(--el-color-primary); font-family: Consolas, monospace; font-size: 12px; word-break: break-all; }
.capability-center__name { font-weight: 600; }
.capability-center__enabled { margin-left: 4px; }
.capability-center__audit-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin: 24px 0 12px; }
.capability-center__audit-toolbar h4 { margin: 0 0 4px; color: var(--el-text-color-primary); font-size: 16px; }
.capability-center__audit-toolbar p { margin: 0; color: var(--el-text-color-secondary); font-size: 12px; }
.capability-center__audit-result { display: block; overflow: hidden; color: var(--el-text-color-secondary); font-family: Consolas, monospace; font-size: 11px; text-overflow: ellipsis; white-space: nowrap; }
.capability-center__audit-table { margin-bottom: 8px; }
.capability-center__probe-meta { margin-bottom: 16px; }
.capability-center__probe-grid h4, .capability-center__probe-result h4 { margin: 0 0 8px; color: var(--el-text-color-primary); font-size: 14px; }
.capability-center__probe-grid pre, .capability-center__probe-result pre { min-height: 160px; max-height: 320px; margin: 0; padding: 12px; overflow: auto; border: 1px solid var(--el-border-color-lighter); border-radius: 8px; background: var(--el-fill-color-lighter); color: var(--el-text-color-regular); font-family: Consolas, monospace; font-size: 12px; white-space: pre-wrap; word-break: break-word; }
.capability-center__probe-result { margin-top: 16px; }
.capability-center__form-alert { margin-bottom: 16px; }
.capability-center__form :deep(.el-select), .capability-center__form :deep(.el-input-number) { width: 100%; }
:deep(.capability-center__dialog .el-dialog__body) { max-height: calc(100vh - 180px); overflow: auto; }
@media (max-width: 720px) { .capability-center__toolbar { align-items: flex-start; flex-direction: column; } .capability-center__actions { justify-content: flex-start; } .capability-center__filters .el-input, .capability-center__filters .el-select { width: 100%; } }
</style>
