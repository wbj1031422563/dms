<template>
  <div v-loading="loading" class="sso-verification">
    <div class="sso-verification__toolbar">
      <div>
        <h3>接入验证中心</h3>
        <p>先完成 L0/L1 静态检查，再登记 L2 真实用户验收；自动检查不会发起外部登录。</p>
      </div>
      <div class="sso-verification__actions">
        <el-select v-model="selectedAppId" clearable filterable placeholder="选择系统" class="sso-verification__app-select" @change="loadRecords">
          <el-option v-for="app in apps" :key="app.id" :label="appLabel(app)" :value="app.id" />
        </el-select>
        <el-select v-model="environment" class="sso-verification__env-select" @change="loadRecords">
          <el-option label="测试环境" value="test" />
          <el-option label="生产环境" value="production" />
        </el-select>
        <el-button :disabled="!selectedAppId" @click="runCheck('l0')">L0 配置检查</el-button>
        <el-button :disabled="!selectedAppId" @click="runCheck('l1')">L1 协议检查</el-button>
        <el-button :disabled="!selectedAppId" @click="openOnboardingPack">接入契约</el-button>
        <el-button type="primary" :disabled="!selectedAppId" @click="openManualDialog">登记 L2/L3</el-button>
        <el-button :icon="Refresh" @click="loadAll">刷新</el-button>
      </div>
    </div>

    <el-alert
      title="发布规则：L0/L1 通过不等于免密上线；测试环境 L2 只进入联调中，必须完成生产环境 L2 后才允许发布为可免密。"
      type="info"
      :closable="false"
      show-icon
      class="sso-verification__alert"
    />

    <div class="sso-verification__metrics">
      <el-card v-for="metric in metrics" :key="metric.label" shadow="hover" class="sso-verification__metric">
        <div class="sso-verification__metric-label">{{ metric.label }}</div>
        <div class="sso-verification__metric-value">{{ metric.value }}</div>
        <div class="sso-verification__metric-note">{{ metric.note }}</div>
      </el-card>
    </div>

    <el-card shadow="never" class="sso-verification__records">
      <template #header>
        <div class="sso-verification__card-header">
          <span>验证历史</span>
          <el-tag size="small" type="info">最多展示最近 200 条</el-tag>
        </div>
      </template>
      <el-table :data="records" stripe border height="100%" empty-text="暂无验证记录">
        <el-table-column prop="app_name" label="系统" min-width="150" show-overflow-tooltip />
        <el-table-column prop="system_code" label="系统标识" min-width="130" show-overflow-tooltip>
          <template #default="{ row }">{{ row.system_code || '-' }}</template>
        </el-table-column>
        <el-table-column prop="level_label" label="验证级别" width="125" />
        <el-table-column prop="environment_label" label="环境" width="100" />
        <el-table-column prop="protocol_label" label="协议" width="110" />
        <el-table-column prop="result_label" label="结果" width="90">
          <template #default="{ row }">
            <el-tag :type="resultType(row.result)" size="small">{{ row.result_label }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="summary" label="结果摘要" min-width="280" show-overflow-tooltip />
        <el-table-column prop="executed_by" label="验证人" width="110">
          <template #default="{ row }">{{ row.executed_by || '-' }}</template>
        </el-table-column>
        <el-table-column prop="executed_at" label="验证时间" width="175">
          <template #default="{ row }">{{ formatDate(row.executed_at) }}</template>
        </el-table-column>
        <el-table-column label="详情" width="80" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openDetails(row)">查看</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="detailVisible" title="验证检查项" width="680px" class="sso-verification__dialog">
      <template v-if="detailRecord">
        <el-descriptions :column="2" border size="small" class="sso-verification__detail">
          <el-descriptions-item label="系统">{{ detailRecord.app_name }}</el-descriptions-item>
          <el-descriptions-item label="结果">{{ detailRecord.result_label }}</el-descriptions-item>
          <el-descriptions-item label="摘要" :span="2">{{ detailRecord.summary || '-' }}</el-descriptions-item>
        </el-descriptions>
        <el-table :data="detailChecks" size="small" border class="sso-verification__check-table">
          <el-table-column prop="label" label="检查项" width="180" />
          <el-table-column prop="passed" label="结果" width="90">
            <template #default="{ row }">
              <el-tag :type="row.passed ? 'success' : 'danger'" size="small">{{ row.passed ? '通过' : '未通过' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="detail" label="说明" min-width="260" />
        </el-table>
      </template>
    </el-dialog>

    <el-dialog v-model="manualVisible" title="登记人工验收结果" width="620px" class="sso-verification__dialog">
      <el-form label-width="110px">
        <el-form-item label="系统">
          <el-input :model-value="selectedAppLabel" disabled />
        </el-form-item>
        <el-form-item label="验证级别">
          <el-radio-group v-model="manualForm.level">
            <el-radio value="l2">L2 真实用户验收</el-radio>
            <el-radio value="l3">L3 运行治理</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="结果">
          <el-radio-group v-model="manualForm.result">
            <el-radio value="passed">通过</el-radio>
            <el-radio value="failed">失败</el-radio>
            <el-radio value="pending">待处理</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="结果摘要" required>
          <el-input v-model="manualForm.summary" type="textarea" :rows="3" maxlength="255" show-word-limit placeholder="例如：测试账号进入系统并按工号匹配成功" />
        </el-form-item>
        <el-form-item label="证据地址">
          <el-input v-model="manualForm.evidence_url" placeholder="可选，填写受控的 HTTP(S) 记录地址" />
        </el-form-item>
        <el-form-item label="错误码">
          <el-input v-model="manualForm.error_code" placeholder="失败时填写稳定错误码，不填写异常堆栈" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="manualVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitManualRecord">保存记录</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="packVisible" title="新系统接入契约" width="820px" class="sso-verification__dialog">
      <template v-if="onboardingPack">
        <el-alert
          title="这是一份低敏接入包：只包含路由、协议路径、状态和布尔配置结果，不包含 ticket、token、secret。"
          type="info"
          :closable="false"
          show-icon
          class="sso-verification__pack-alert"
        />
        <el-descriptions :column="2" border size="small" class="sso-verification__detail">
          <el-descriptions-item label="契约版本">{{ onboardingPack.contract_version }}</el-descriptions-item>
          <el-descriptions-item label="接入路线">{{ onboardingPack.route?.route_mode }}</el-descriptions-item>
          <el-descriptions-item label="系统标识">{{ onboardingPack.system?.system_code || '-' }}</el-descriptions-item>
          <el-descriptions-item label="内部 target">{{ onboardingPack.system?.target || '-' }}</el-descriptions-item>
          <el-descriptions-item label="门户启动路由">{{ onboardingPack.route?.portal_launch }}</el-descriptions-item>
          <el-descriptions-item v-if="onboardingPack.standalone_entry" label="独立入口">
            {{ onboardingPack.standalone_entry.enabled ? onboardingPack.standalone_entry.browser_path : '未启用' }}
          </el-descriptions-item>
          <el-descriptions-item label="目标配置">
            {{ onboardingPack.internal_target?.registered ? '已登记' : '待登记' }}
          </el-descriptions-item>
        </el-descriptions>
        <el-divider content-position="left">接入步骤</el-divider>
        <el-table :data="onboardingPack.steps || []" size="small" border>
          <el-table-column prop="label" label="步骤" min-width="300" />
          <el-table-column prop="required" label="要求" width="90">
            <template #default="{ row }">{{ row.required ? '必需' : '按路线' }}</template>
          </el-table-column>
        </el-table>
        <el-divider content-position="left">协议检查结果</el-divider>
        <el-table :data="packCheckRows" size="small" border>
          <el-table-column prop="level" label="级别" width="80" />
          <el-table-column prop="summary" label="摘要" min-width="260" />
          <el-table-column prop="result" label="结果" width="90" />
        </el-table>
      </template>
      <template #footer>
        <el-button @click="packVisible = false">关闭</el-button>
        <el-button type="primary" @click="copyOnboardingPack">复制契约 JSON</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts" name="ssoVerificationCenter">
import { computed, onMounted, reactive, ref } from 'vue';
import { ElMessage } from 'element-plus';
import { Refresh } from '@element-plus/icons-vue';
import { GetList, GetOnboardingPack, GetVerificationRecords, RecordVerification, ValidateRegistration } from './api';

const loading = ref(false);
const saving = ref(false);
const apps = ref<any[]>([]);
const records = ref<any[]>([]);
const selectedAppId = ref<number | ''>('');
const environment = ref<'test' | 'production'>('test');
const detailVisible = ref(false);
const detailRecord = ref<any>(null);
const manualVisible = ref(false);
const packVisible = ref(false);
const onboardingPack = ref<any>(null);
const manualForm = reactive({
  level: 'l2' as 'l2' | 'l3',
  result: 'passed' as 'passed' | 'failed' | 'pending',
  summary: '',
  evidence_url: '',
  error_code: '',
});

const selectedAppLabel = computed(() => {
  const app = apps.value.find((item) => item.id === selectedAppId.value);
  return app ? appLabel(app) : '';
});
const detailChecks = computed(() => Object.values(detailRecord.value?.checks || {}));
const packCheckRows = computed(() => {
  return ['l0', 'l1'].map((level) => {
    const check = onboardingPack.value?.checks?.[level] || {};
    return { level: level.toUpperCase(), summary: check.summary || '-', result: check.result || '-' };
  });
});
const metrics = computed(() => [
  { label: '验证记录', value: records.value.length, note: '当前筛选范围内' },
  { label: '通过记录', value: records.value.filter((item) => item.result === 'passed').length, note: '包括 L0/L1/L2/L3' },
  { label: '失败记录', value: records.value.filter((item) => item.result === 'failed').length, note: '需要处理或回滚' },
  { label: '待处理', value: records.value.filter((item) => item.result === 'pending').length, note: '等待真实验收' },
]);

function appLabel(app: any) {
  return `${app.name || '未命名系统'}${app.system_code ? `（${app.system_code}）` : ''}`;
}

function resultType(result: string) {
  return result === 'passed' ? 'success' : result === 'failed' ? 'danger' : 'warning';
}

function formatDate(value: string) {
  if (!value) return '-';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

async function loadApps() {
  const response: any = await GetList({ page: 1, limit: 200 });
  const data = response?.data;
  apps.value = Array.isArray(data) ? data : data?.results || [];
}

async function loadRecords() {
  const response: any = await GetVerificationRecords(selectedAppId.value, environment.value);
  records.value = Array.isArray(response?.data) ? response.data : [];
}

async function loadAll() {
  loading.value = true;
  try {
    await loadApps();
    await loadRecords();
  } catch (error: any) {
    ElMessage.error(error?.msg || '验证中心加载失败');
  } finally {
    loading.value = false;
  }
}

async function runCheck(level: 'l0' | 'l1') {
  if (!selectedAppId.value) return ElMessage.warning('请先选择系统');
  loading.value = true;
  try {
    const response: any = await ValidateRegistration(Number(selectedAppId.value), level, environment.value);
    const record = response?.data?.record;
    if (record?.result === 'passed') ElMessage.success(response.msg || `${level.toUpperCase()} 检查通过`);
    else if (record?.result === 'pending') ElMessage.warning(response.msg || '等待协议配置');
    else ElMessage.warning(response.msg || `${level.toUpperCase()} 检查存在问题`);
    await loadRecords();
    if (record) openDetails(record);
  } catch (error: any) {
    ElMessage.error(error?.msg || '验证检查失败');
  } finally {
    loading.value = false;
  }
}

function openDetails(record: any) {
  detailRecord.value = record;
  detailVisible.value = true;
}

function openManualDialog() {
  if (!selectedAppId.value) return ElMessage.warning('请先选择系统');
  manualForm.level = 'l2';
  manualForm.result = 'passed';
  manualForm.summary = '';
  manualForm.evidence_url = '';
  manualForm.error_code = '';
  manualVisible.value = true;
}

async function openOnboardingPack() {
  if (!selectedAppId.value) return ElMessage.warning('请先选择系统');
  loading.value = true;
  try {
    const response: any = await GetOnboardingPack(Number(selectedAppId.value));
    onboardingPack.value = response?.data || null;
    packVisible.value = true;
  } catch (error: any) {
    ElMessage.error(error?.msg || '接入契约加载失败');
  } finally {
    loading.value = false;
  }
}

async function copyOnboardingPack() {
  if (!onboardingPack.value) return;
  try {
    await navigator.clipboard.writeText(JSON.stringify(onboardingPack.value, null, 2));
    ElMessage.success('契约 JSON 已复制');
  } catch {
    ElMessage.warning('当前浏览器不允许自动复制，请手动查看契约内容');
  }
}

async function submitManualRecord() {
  if (!selectedAppId.value) return;
  if (!manualForm.summary.trim()) return ElMessage.warning('请填写验证结果摘要');
  saving.value = true;
  try {
    const response: any = await RecordVerification(Number(selectedAppId.value), {
      ...manualForm,
      environment: environment.value,
      summary: manualForm.summary.trim(),
      evidence_url: manualForm.evidence_url.trim(),
      error_code: manualForm.error_code.trim(),
    });
    ElMessage.success(response?.msg || '验证结果已登记');
    manualVisible.value = false;
    await loadRecords();
  } catch (error: any) {
    ElMessage.error(error?.msg || '验证结果登记失败');
  } finally {
    saving.value = false;
  }
}

async function selectApp(appId: number) {
  selectedAppId.value = appId;
  await loadRecords();
}

defineExpose({ reload: loadAll, selectApp });
onMounted(loadAll);
</script>

<style scoped lang="scss">
.sso-verification { height: 100%; padding: 4px 4px 24px; overflow: auto; }
.sso-verification__toolbar, .sso-verification__card-header { display: flex; align-items: center; justify-content: space-between; gap: 16px; }
.sso-verification__toolbar { margin-bottom: 16px; h3 { margin: 0 0 6px; font-size: 20px; color: var(--el-text-color-primary); } p { margin: 0; color: var(--el-text-color-secondary); font-size: 13px; } }
.sso-verification__actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; }
.sso-verification__app-select { width: 250px; }
.sso-verification__env-select { width: 110px; }
.sso-verification__alert { margin-bottom: 16px; }
.sso-verification__metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 16px; }
.sso-verification__metric-label { color: var(--el-text-color-secondary); font-size: 13px; }
.sso-verification__metric-value { margin: 10px 0 4px; color: var(--el-color-primary); font-size: 28px; font-weight: 700; }
.sso-verification__metric-note { color: var(--el-text-color-secondary); font-size: 12px; }
.sso-verification__records { min-height: 420px; }
.sso-verification__records :deep(.el-card__body) { height: calc(100% - 58px); min-height: 340px; }
.sso-verification__records :deep(.el-table) { min-height: 320px; }
.sso-verification__detail { margin-bottom: 16px; }
.sso-verification__check-table { max-height: 360px; }
:deep(.sso-verification__dialog.el-dialog) { max-width: calc(100vw - 24px); margin: 12px auto; }
:deep(.sso-verification__dialog .el-dialog__body) { max-height: calc(100vh - 180px); overflow: auto; }
@media (max-width: 1100px) { .sso-verification__toolbar { align-items: flex-start; flex-direction: column; } .sso-verification__actions { justify-content: flex-start; } }
@media (max-width: 720px) { .sso-verification__metrics { grid-template-columns: 1fr 1fr; } .sso-verification__app-select { width: 100%; } }
@media (max-width: 480px) { .sso-verification__metrics { grid-template-columns: 1fr; } .sso-verification__actions { display: grid; grid-template-columns: 1fr 1fr; width: 100%; } .sso-verification__env-select { width: 100%; } }
</style>
