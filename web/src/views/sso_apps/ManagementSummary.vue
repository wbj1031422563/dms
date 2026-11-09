<template>
  <div v-loading="loading" class="sso-summary">
    <div class="sso-summary__toolbar">
      <div>
        <h3>SSO 管理中心</h3>
        <p>统一查看认证通道、应用接入、验证状态、健康状态和最近认证审计。</p>
      </div>
      <el-button :icon="Refresh" @click="reload">刷新概览</el-button>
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
import { GetManagementSummary } from './api';

const loading = ref(false);
const summary = ref<any>({
  overview: { total: 0, enabled: 0, ready_for_sso: 0, building: 0, health_unhealthy: 0 },
  channels: [], verification: [], health: [], attention: [],
  audit_24h: { total: 0, success: 0, failure: 0, providers: [] }, recent_audits: [],
});

const overview = computed(() => summary.value.overview);
const channels = computed(() => summary.value.channels || []);
const verification = computed(() => summary.value.verification || []);
const health = computed(() => summary.value.health || []);
const attention = computed(() => (summary.value.attention || []).filter((item: any) => item.count > 0));
const audit24h = computed(() => summary.value.audit_24h || { total: 0, success: 0, failure: 0 });
const recentAudits = computed(() => summary.value.recent_audits || []);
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

function formatDate(value: string) {
  if (!value) return '-';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

async function reload() {
  loading.value = true;
  try {
    const response: any = await GetManagementSummary();
    if (response.code === 2000) summary.value = response.data || summary.value;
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
.sso-summary__alert { margin-bottom: 16px; }
.sso-summary__metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 16px; }
.sso-summary__metric-label { color: var(--el-text-color-secondary); font-size: 13px; }
.sso-summary__metric-value { margin: 10px 0 4px; font-size: 28px; font-weight: 700; color: var(--el-color-primary); }
.sso-summary__metric-note { color: var(--el-text-color-secondary); font-size: 12px; }
.sso-summary__grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
.sso-summary__bar-row { display: grid; grid-template-columns: 92px 1fr 32px; align-items: center; gap: 10px; margin: 13px 0; color: var(--el-text-color-regular); font-size: 13px; }
.sso-summary__bar-row strong { text-align: right; color: var(--el-text-color-primary); }
.sso-summary__audit-card { grid-column: 1 / -1; }
@media (max-width: 900px) { .sso-summary__metrics, .sso-summary__grid { grid-template-columns: 1fr 1fr; } }
@media (max-width: 620px) { .sso-summary__metrics, .sso-summary__grid { grid-template-columns: 1fr; } .sso-summary__audit-card { grid-column: auto; } }
</style>
