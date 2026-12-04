<template>
  <div v-loading="loading" class="sso-summary">
    <div class="sso-summary__toolbar">
      <div>
        <h3>SSO 管理中心</h3>
        <p>统一查看认证通道、应用接入、验证状态、健康状态和最近认证审计。</p>
      </div>
      <div class="sso-summary__toolbar-actions">
        <el-button plain @click="router.push('/agent-center')">智能能力中心</el-button>
        <el-button :icon="Refresh" @click="reload">刷新概览</el-button>
      </div>
    </div>

    <el-alert
      v-if="attention.length"
      title="接入治理提醒"
      type="warning"
      :closable="false"
      show-icon
      class="sso-summary__alert"
    >
      <template #default>
        <el-space wrap>
          <el-tag
            v-for="item in attention"
            :key="item.code"
            :type="tagType(item.level)"
            size="small"
          >
            {{ item.label }} {{ item.count }}
          </el-tag>
        </el-space>
      </template>
    </el-alert>

    <el-card shadow="never" class="sso-summary__provider-card">
      <template #header>
        <div class="sso-summary__card-header">
          <span>认证能力状态</span>
          <el-tag type="info" size="small">低敏配置清单</el-tag>
        </div>
      </template>
      <div class="sso-summary__provider-note">
        这里仅表示 DMS 本地已登记的能力和配置状态，不代表 IAM/OA 已真实可达；真实免密链路仍需通过 L2 验收。
      </div>
      <div class="sso-summary__providers">
        <div v-for="provider in authProviders" :key="provider.name" class="sso-summary__provider">
          <div class="sso-summary__provider-main">
            <span class="sso-summary__provider-label">{{ provider.label || provider.name }}</span>
            <el-tag :type="providerTagType(provider.state)" size="small">{{ providerStateLabel(provider.state) }}</el-tag>
          </div>
          <div class="sso-summary__provider-meta">
            {{ provider.capabilities?.slice(0, 3).join('、') || '暂无能力说明' }}
          </div>
        </div>
        <el-empty v-if="!authProviders.length" description="暂无认证能力清单" :image-size="48" />
      </div>
    </el-card>

    <el-card shadow="never" class="sso-summary__source-card">
      <template #header>
        <div class="sso-summary__card-header">
          <span>来源能力目录</span>
          <el-tag type="info" size="small">统一能力投影</el-tag>
        </div>
      </template>
      <div class="sso-summary__source-note">
        入口、SSO、只读待办和业务写入分别验收；“可见”不等于“可操作”，写入能力必须经过业务 API 和人工确认。
      </div>
      <div class="sso-summary__sources">
        <div v-for="source in sources" :key="source.source_code" class="sso-summary__source">
          <div class="sso-summary__source-main">
            <div>
              <div class="sso-summary__source-name">{{ source.name }}</div>
              <div class="sso-summary__source-code">{{ source.source_code }}</div>
            </div>
            <el-tag :type="source.sync?.status === 'ready' ? 'success' : 'info'" size="small">
              {{ source.sync?.status === 'ready' ? '同步就绪' : '未配置同步' }}
            </el-tag>
          </div>
          <div class="sso-summary__capabilities">
            <el-tag
              v-for="capability in source.capabilities || []"
              :key="capability.code"
              :type="capabilityTagType(capability.status)"
              size="small"
            >
              {{ capability.code }}：{{ capability.status_label }}
            </el-tag>
          </div>
        </div>
        <el-empty v-if="!sources.length" description="暂无可见来源系统" :image-size="48" />
      </div>
    </el-card>

    <el-card shadow="never" class="sso-summary__runtime-card">
      <template #header>
        <div class="sso-summary__card-header">
          <span>运行环境状态</span>
          <el-tag :type="runtimeTagType(runtimeStatus.overall)" size="small">{{ runtimeStateLabel(runtimeStatus.overall) }}</el-tag>
        </div>
      </template>
      <div class="sso-summary__runtime-note">
        仅展示 DMS 本地运行依赖和接入登记状态；不会主动探测 IAM/OA，也不会显示连接凭据。
      </div>
      <div class="sso-summary__runtime-checks">
        <div v-for="check in runtimeChecks" :key="check.label" class="sso-summary__runtime-check">
          <div class="sso-summary__runtime-check-main">
            <span>{{ check.label }}</span>
            <el-tag :type="runtimeTagType(check.status)" size="small">{{ runtimeCheckLabel(check.status) }}</el-tag>
          </div>
          <div class="sso-summary__runtime-check-meta">
            {{ check.backend || check.vendor || (check.targets !== undefined ? `目标 ${check.targets} 个，应用 ${check.registered_apps ?? 0} 个` : check.pending_count !== undefined ? `待执行 ${check.pending_count} 项` : '') }}
          </div>
        </div>
      </div>
    </el-card>

    <el-card shadow="never" class="sso-summary__organization-card">
      <template #header>
        <div class="sso-summary__card-header">
          <span>组织与角色治理</span>
          <el-tag :type="organizationTagType(organizationGovernance.status)" size="small">
            {{ organizationGovernance.status_label || '待检查' }}
          </el-tag>
        </div>
      </template>
      <div class="sso-summary__organization-note">
        DMS 负责门户菜单、按钮和数据权限；这里仅展示 IAM 身份与组织映射状态，不会在打开页面时访问 IAM。
      </div>
      <div class="sso-summary__organization-metrics">
        <div><span>角色映射</span><strong>{{ organizationGovernance.role_mappings?.active || 0 }}</strong><small>启用 {{ organizationGovernance.role_mappings?.auto_sync || 0 }} 条自动同步</small></div>
        <div><span>部门映射</span><strong>{{ organizationGovernance.dept_mappings?.active || 0 }}</strong><small>启用 {{ organizationGovernance.dept_mappings?.auto_sync || 0 }} 条自动同步</small></div>
        <div><span>近 24 小时同步</span><strong>{{ organizationGovernance.sync_24h?.total || 0 }}</strong><small>成功 {{ organizationGovernance.sync_24h?.success || 0 }} · 失败 {{ organizationGovernance.sync_24h?.failed || 0 }}</small></div>
      </div>
      <el-alert v-if="organizationGovernance.reason" :title="organizationGovernance.reason" type="info" :closable="false" show-icon />
      <div v-if="organizationGovernance.next_actions?.length" class="sso-summary__organization-actions">
        <span>下一步</span>
        <el-tag v-for="action in organizationGovernance.next_actions" :key="action" size="small" type="warning" effect="plain">{{ action }}</el-tag>
      </div>
    </el-card>

    <div class="sso-summary__metrics">
      <el-card v-for="metric in metrics" :key="metric.label" shadow="hover" class="sso-summary__metric">
        <div class="sso-summary__metric-label">{{ metric.label }}</div>
        <div class="sso-summary__metric-value">{{ metric.value }}</div>
        <div class="sso-summary__metric-note">{{ metric.note }}</div>
      </el-card>
    </div>

    <div class="sso-summary__grid">
      <el-card shadow="never">
        <template #header><span>认证通道</span></template>
        <div v-for="item in channels" :key="item.code" class="sso-summary__bar-row">
          <span>{{ item.label }}</span>
          <el-progress :percentage="percentage(item.count, overview.total)" :show-text="false" />
          <strong>{{ item.count }}</strong>
        </div>
      </el-card>

      <el-card shadow="never">
        <template #header><span>验证状态</span></template>
        <div v-for="item in verification" :key="item.code" class="sso-summary__bar-row">
          <span>{{ item.label }}</span>
          <el-progress :percentage="percentage(item.count, overview.total)" :status="verificationStatus(item.code)" :show-text="false" />
          <strong>{{ item.count }}</strong>
        </div>
      </el-card>

      <el-card shadow="never">
        <template #header><span>健康状态</span></template>
        <div v-for="item in health" :key="item.code" class="sso-summary__bar-row">
          <span>{{ item.label }}</span>
          <el-progress :percentage="percentage(item.count, overview.total)" :status="healthStatus(item.code)" :show-text="false" />
          <strong>{{ item.count }}</strong>
        </div>
      </el-card>

      <el-card shadow="never" class="sso-summary__audit-card">
        <template #header>
          <div class="sso-summary__card-header">
            <span>最近 24 小时认证审计</span>
            <el-tag :type="audit24h.failure ? 'danger' : 'success'" size="small">
              成功 {{ audit24h.success }} / 失败 {{ audit24h.failure }}
            </el-tag>
          </div>
        </template>
        <el-table :data="recentAudits" size="small" height="250" empty-text="暂无认证审计">
          <el-table-column prop="created_at" label="时间" width="170">
            <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
          </el-table-column>
          <el-table-column prop="provider_label" label="来源" width="100" />
          <el-table-column prop="action_label" label="动作" width="100" />
          <el-table-column prop="target_system" label="目标系统" min-width="120">
            <template #default="{ row }">{{ row.target_system || row.source_system || '-' }}</template>
          </el-table-column>
          <el-table-column prop="result_label" label="结果" width="80">
            <template #default="{ row }">
              <el-tag :type="row.result === 'success' ? 'success' : 'danger'" size="small">{{ row.result_label }}</el-tag>
            </template>
          </el-table-column>
        </el-table>
      </el-card>
    </div>
  </div>
</template>

<script setup lang="ts" name="ssoManagementSummary">
import { computed, onMounted, ref } from 'vue';
import { ElMessage } from 'element-plus';
import { Refresh } from '@element-plus/icons-vue';
import { useRouter } from 'vue-router';
import { GetAuthConfig, GetManagementSummary, GetRuntimeStatus, GetSourceRegistry } from './api';

const loading = ref(false);
const router = useRouter();
const summary = ref<any>({
  overview: { total: 0, enabled: 0, ready_for_sso: 0, building: 0, health_unhealthy: 0 },
  channels: [], verification: [], health: [], attention: [],
  audit_24h: { total: 0, success: 0, failure: 0, providers: [] }, recent_audits: [],
  organization_governance: { status: 'not_configured', status_label: '尚未配置', role_mappings: {}, dept_mappings: {}, sync_24h: {}, next_actions: [] },
});
const authProviders = ref<any[]>([]);
const runtimeStatus = ref<any>({ overall: 'unknown', checks: {} });
const sources = ref<any[]>([]);

const overview = computed(() => summary.value.overview);
const channels = computed(() => summary.value.channels || []);
const verification = computed(() => summary.value.verification || []);
const health = computed(() => summary.value.health || []);
const attention = computed(() => (summary.value.attention || []).filter((item: any) => item.count > 0));
const audit24h = computed(() => summary.value.audit_24h || { total: 0, success: 0, failure: 0 });
const recentAudits = computed(() => summary.value.recent_audits || []);
const runtimeChecks = computed(() => Object.values(runtimeStatus.value.checks || {}) as any[]);
const organizationGovernance = computed(() => summary.value.organization_governance || { status: 'not_configured', status_label: '尚未配置', role_mappings: {}, dept_mappings: {}, sync_24h: {}, next_actions: [] });
const metrics = computed(() => [
  { label: '登记应用', value: overview.value.total, note: `已启用 ${overview.value.enabled}` },
  { label: '可免密发布', value: overview.value.ready_for_sso, note: '已验证且处于可免密状态' },
  { label: '待治理事项', value: attention.value.reduce((total: number, item: any) => total + item.count, 0), note: '去重前的状态提醒数量' },
  { label: '24小时认证', value: audit24h.value.total, note: `失败 ${audit24h.value.failure}` },
]);

function percentage(count: number, total: number) {
  return total ? Math.round((count / total) * 100) : 0;
}

function tagType(level: string) {
  return level === 'danger' ? 'danger' : level === 'info' ? 'info' : 'warning';
}

function verificationStatus(code: string) {
  return code === 'verified' ? 'success' : code === 'expired' ? 'exception' : undefined;
}

function healthStatus(code: string) {
  return code === 'healthy' ? 'success' : code === 'unhealthy' ? 'exception' : undefined;
}

function providerStateLabel(state: string) {
  return state === 'ready' ? '已就绪' : state === 'provider_ready' ? '配置就绪' : state === 'configuration_required' ? '待配置' : state === 'disabled' ? '已停用' : '待确认';
}

function providerTagType(state: string) {
  return state === 'ready' || state === 'provider_ready' ? 'success' : state === 'disabled' ? 'info' : 'warning';
}

function runtimeStateLabel(state: string) {
  return state === 'ready' ? '运行正常' : state === 'waiting_target' ? '等待目标系统' : state === 'blocked' ? '存在阻塞' : '待检查';
}

function runtimeCheckLabel(state: string) {
  return state === 'ok' ? '正常' : state === 'configured' ? '已配置' : state === 'not_configured' ? '待登记' : state === 'mismatch' ? '登记不一致' : state === 'pending' ? '待迁移' : state === 'missing_seed' ? '待初始化' : '异常';
}

function runtimeTagType(state: string) {
  return state === 'ok' || state === 'configured' || state === 'ready' ? 'success' : state === 'not_configured' || state === 'waiting_target' || state === 'pending' ? 'warning' : state === 'mismatch' || state === 'blocked' || state === 'error' ? 'danger' : 'info';
}

function organizationTagType(state: string) {
  return state === 'ready' ? 'success' : state === 'partial' ? 'warning' : state === 'unavailable' ? 'danger' : 'info';
}

function capabilityTagType(state: string) {
  return state === 'ready' ? 'success' : state === 'degraded' ? 'danger' : state === 'testing' ? 'warning' : 'info';
}

function formatDate(value: string) {
  if (!value) return '-';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

async function reload() {
  loading.value = true;
  try {
    const [response, authResponse, runtimeResponse, sourceResponse]: any[] = await Promise.all([
      GetManagementSummary(),
      GetAuthConfig().catch(() => null),
      GetRuntimeStatus().catch(() => null),
      GetSourceRegistry().catch(() => null),
    ]);
    if (response.code === 2000) summary.value = response.data || summary.value;
    if (authResponse?.code === 2000) authProviders.value = authResponse.data?.providers || [];
    if (runtimeResponse?.code === 2000) runtimeStatus.value = runtimeResponse.data || runtimeStatus.value;
    if (sourceResponse?.code === 2000) sources.value = sourceResponse.data?.sources || [];
  } catch (error: any) {
    ElMessage.error(error?.msg || 'SSO 管理中心概览加载失败');
  } finally {
    loading.value = false;
  }
}

defineExpose({ reload });
onMounted(reload);
</script>

<style scoped lang="scss">
.sso-summary { padding: 4px 4px 24px; }
.sso-summary__toolbar, .sso-summary__card-header { display: flex; align-items: center; justify-content: space-between; gap: 16px; }
.sso-summary__toolbar { margin-bottom: 16px; h3 { margin: 0 0 6px; font-size: 20px; color: var(--el-text-color-primary); } p { margin: 0; color: var(--el-text-color-secondary); font-size: 13px; } }
.sso-summary__toolbar-actions { display: flex; gap: 8px; }
.sso-summary__alert { margin-bottom: 16px; }
.sso-summary__provider-card { margin-bottom: 16px; }
.sso-summary__provider-note { margin-bottom: 12px; color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.6; }
.sso-summary__providers { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }
.sso-summary__provider { min-width: 0; padding: 12px; border: 1px solid var(--el-border-color-lighter); border-radius: 6px; background: var(--el-fill-color-lighter); }
.sso-summary__provider-main { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.sso-summary__provider-label { min-width: 0; overflow: hidden; color: var(--el-text-color-primary); font-size: 13px; font-weight: 600; text-overflow: ellipsis; white-space: nowrap; }
.sso-summary__provider-meta { margin-top: 8px; color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.5; word-break: break-word; }
.sso-summary__source-card { margin-bottom: 16px; }
.sso-summary__source-note { margin-bottom: 12px; color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.6; }
.sso-summary__sources { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
.sso-summary__source { min-width: 0; padding: 12px; border: 1px solid var(--el-border-color-lighter); border-radius: 6px; background: var(--el-fill-color-lighter); }
.sso-summary__source-main { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; }
.sso-summary__source-name { color: var(--el-text-color-primary); font-size: 13px; font-weight: 600; }
.sso-summary__source-code { margin-top: 4px; color: var(--el-text-color-secondary); font-size: 11px; overflow-wrap: anywhere; }
.sso-summary__capabilities { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 12px; }
.sso-summary__runtime-card { margin-bottom: 16px; }
.sso-summary__runtime-note { margin-bottom: 12px; color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.6; }
.sso-summary__runtime-checks { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 10px; }
.sso-summary__runtime-check { min-width: 0; padding: 10px 12px; border: 1px solid var(--el-border-color-lighter); border-radius: 6px; }
.sso-summary__runtime-check-main { display: flex; align-items: center; justify-content: space-between; gap: 8px; color: var(--el-text-color-primary); font-size: 13px; }
.sso-summary__runtime-check-meta { min-height: 18px; margin-top: 7px; color: var(--el-text-color-secondary); font-size: 12px; overflow-wrap: anywhere; }
.sso-summary__metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 16px; }
.sso-summary__metric-label { color: var(--el-text-color-secondary); font-size: 13px; }
.sso-summary__metric-value { margin: 10px 0 4px; font-size: 28px; font-weight: 700; color: var(--el-color-primary); }
.sso-summary__metric-note { color: var(--el-text-color-secondary); font-size: 12px; }
.sso-summary__grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
.sso-summary__bar-row { display: grid; grid-template-columns: 92px 1fr 32px; align-items: center; gap: 10px; margin: 13px 0; color: var(--el-text-color-regular); font-size: 13px; }
.sso-summary__bar-row strong { text-align: right; color: var(--el-text-color-primary); }
.sso-summary__audit-card { grid-column: 1 / -1; }
@media (max-width: 1100px) { .sso-summary__providers, .sso-summary__sources { grid-template-columns: 1fr 1fr; } .sso-summary__runtime-checks { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (max-width: 900px) { .sso-summary__metrics, .sso-summary__grid { grid-template-columns: 1fr 1fr; } }
@media (max-width: 620px) { .sso-summary__toolbar-actions { width: 100%; } .sso-summary__toolbar-actions .el-button { flex: 1; } .sso-summary__providers, .sso-summary__sources, .sso-summary__runtime-checks, .sso-summary__metrics, .sso-summary__grid { grid-template-columns: 1fr; } .sso-summary__audit-card { grid-column: auto; } }
</style>
