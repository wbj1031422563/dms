<template>
  <div v-loading="loading" class="sso-integration">
    <div class="sso-integration__toolbar">
      <div>
        <h3>集成中心</h3>
        <p>以 SSO 应用登记册为主数据，跟踪系统从登记、验证到门户可用的接入阶段。</p>
      </div>
      <div class="sso-integration__actions">
        <el-button @click="emit('open-apps')">打开应用登记</el-button>
        <el-button :icon="Refresh" @click="reload">刷新接入状态</el-button>
      </div>
    </div>

    <el-alert
      title="当前为本地接入治理视图，不代表 IAM/OA 或外部系统已经真实可达。真实免密仍以 L2 生产验收为准。"
      type="info"
      :closable="false"
      show-icon
      class="sso-integration__alert"
    />

    <div class="sso-integration__metrics">
      <el-card v-for="metric in metrics" :key="metric.label" shadow="hover">
        <div class="sso-integration__metric-label">{{ metric.label }}</div>
        <div class="sso-integration__metric-value">{{ metric.value }}</div>
        <div class="sso-integration__metric-note">{{ metric.note }}</div>
      </el-card>
    </div>

    <el-card shadow="never" class="sso-integration__stage-card">
      <template #header><span>接入阶段分布</span></template>
      <el-space wrap>
        <el-tag v-for="stage in stages" :key="stage.code" :type="stageType(stage.code)" effect="plain">
          {{ stage.label }} {{ stage.count }}
        </el-tag>
      </el-space>
    </el-card>

    <el-card shadow="never" class="sso-integration__table-card">
      <template #header>
        <div class="sso-integration__card-header">
          <span>应用接入台账</span>
          <span class="sso-integration__card-note">共 {{ items.length }} 个系统</span>
        </div>
      </template>
      <el-table :data="items" border stripe size="small" max-height="calc(100vh - 430px)" empty-text="暂无应用登记">
        <el-table-column prop="name" label="系统" min-width="170" show-overflow-tooltip>
          <template #default="{ row }">
            <div class="sso-integration__app-name">{{ row.name || '未命名系统' }}</div>
            <small>{{ row.system_code || '未登记 system_code' }}</small>
          </template>
        </el-table-column>
        <el-table-column prop="stage_label" label="接入阶段" width="112">
          <template #default="{ row }"><el-tag :type="stageType(row.stage)" size="small">{{ row.stage_label }}</el-tag></template>
        </el-table-column>
        <el-table-column label="能力" min-width="190">
          <template #default="{ row }">
            <el-space wrap>
              <el-tag v-if="row.capabilities?.portal_entry" type="success" size="small">门户入口</el-tag>
              <el-tag v-if="row.capabilities?.sso" type="success" size="small">可免密</el-tag>
              <el-tag v-if="row.capabilities?.health_check" type="info" size="small">健康检查</el-tag>
              <el-tag v-if="row.capabilities?.verification" type="warning" size="small">需验收</el-tag>
              <el-tag v-if="row.capabilities?.data_adapter" type="info" size="small">数据适配</el-tag>
              <el-tag v-else-if="row.data_adapter_status === 'planned'" type="info" size="small">数据适配规划中</el-tag>
            </el-space>
          </template>
        </el-table-column>
        <el-table-column label="下一步" min-width="245">
          <template #default="{ row }">
            <div v-for="action in row.next_actions || []" :key="action" class="sso-integration__next-action">{{ action }}</div>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="126" fixed="right">
          <template #default="{ row }">
            <el-button v-if="row.capabilities?.verification" link type="warning" @click="emit('open-verification', row.id)">去验证</el-button>
            <el-button link type="primary" @click="openOnboardingPack(row)">接入契约</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="packVisible" :title="`${selectedApp?.name || '系统'} · 接入契约`" width="min(760px, calc(100vw - 24px))" append-to-body>
      <el-alert title="契约内容为低敏接入说明，不包含 secret、ticket、token 或完整异常。" type="success" :closable="false" class="sso-integration__pack-alert" />
      <pre class="sso-integration__pack">{{ JSON.stringify(onboardingPack, null, 2) }}</pre>
      <template #footer>
        <el-button @click="packVisible = false">关闭</el-button>
        <el-button type="primary" @click="copyOnboardingPack">复制契约 JSON</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts" name="ssoIntegrationCenter">
import { computed, onMounted, ref } from 'vue';
import { ElMessage } from 'element-plus';
import { Refresh } from '@element-plus/icons-vue';
import { GetIntegrationSummary, GetOnboardingPack } from './api';

const emit = defineEmits<{
  (event: 'open-apps'): void;
  (event: 'open-verification', appId: number): void;
}>();
const loading = ref(false);
const summary = ref<any>({ overview: {}, stages: [], items: [] });
const packVisible = ref(false);
const onboardingPack = ref<any>(null);
const selectedApp = ref<any>(null);

const overview = computed(() => summary.value.overview || {});
const stages = computed(() => summary.value.stages || []);
const items = computed(() => summary.value.items || []);
const metrics = computed(() => [
  { label: '登记系统', value: overview.value.total || 0, note: `可进入门户 ${overview.value.ready_for_portal || 0}` },
  { label: '可免密系统', value: overview.value.ready_for_sso || 0, note: '生产验证通过且已发布' },
  { label: '待治理动作', value: overview.value.pending_actions || 0, note: '按当前登记状态汇总' },
  { label: '已启用入口', value: overview.value.enabled || 0, note: '建设中入口不计入' },
]);

function stageType(code: string) {
  if (code === 'ready' || code === 'link_ready') return 'success';
  if (code === 'verification' || code === 'health') return 'warning';
  if (code === 'disabled') return 'info';
  return 'info';
}

async function reload() {
  loading.value = true;
  try {
    const response: any = await GetIntegrationSummary();
    if (response?.code === 2000) summary.value = response.data || summary.value;
  } catch (error: any) {
    ElMessage.error(error?.msg || '集成中心加载失败');
  } finally {
    loading.value = false;
  }
}

async function openOnboardingPack(app: any) {
  selectedApp.value = app;
  loading.value = true;
  try {
    const response: any = await GetOnboardingPack(Number(app.id));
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

defineExpose({ reload });
onMounted(reload);
</script>

<style scoped lang="scss">
.sso-integration { padding: 4px 4px 24px; }
.sso-integration__toolbar, .sso-integration__card-header { display: flex; align-items: center; justify-content: space-between; gap: 16px; }
.sso-integration__toolbar { margin-bottom: 16px; h3 { margin: 0 0 6px; font-size: 20px; color: var(--el-text-color-primary); } p { margin: 0; color: var(--el-text-color-secondary); font-size: 13px; } }
.sso-integration__actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; }
.sso-integration__alert, .sso-integration__stage-card { margin-bottom: 16px; }
.sso-integration__metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 16px; }
.sso-integration__metric-label { color: var(--el-text-color-secondary); font-size: 13px; }
.sso-integration__metric-value { margin: 10px 0 4px; color: var(--el-color-primary); font-size: 28px; font-weight: 700; }
.sso-integration__metric-note, .sso-integration__card-note { color: var(--el-text-color-secondary); font-size: 12px; }
.sso-integration__table-card { min-height: 320px; }
.sso-integration__app-name { color: var(--el-text-color-primary); font-weight: 600; overflow-wrap: anywhere; }
.sso-integration__app-name + small { color: var(--el-text-color-secondary); }
.sso-integration__next-action { line-height: 1.6; overflow-wrap: anywhere; }
.sso-integration__pack-alert { margin-bottom: 12px; }
.sso-integration__pack { max-height: 55vh; margin: 0; padding: 12px; overflow: auto; border-radius: 6px; background: var(--el-fill-color-light); color: var(--el-text-color-regular); white-space: pre-wrap; word-break: break-word; }
@media (max-width: 900px) { .sso-integration__metrics { grid-template-columns: 1fr 1fr; } }
@media (max-width: 620px) { .sso-integration__toolbar, .sso-integration__card-header { align-items: flex-start; flex-direction: column; } .sso-integration__actions { justify-content: flex-start; } .sso-integration__metrics { grid-template-columns: 1fr; } }
</style>
