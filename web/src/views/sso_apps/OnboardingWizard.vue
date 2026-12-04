<template>
  <el-dialog
    :model-value="modelValue"
    title="新系统接入向导"
    width="min(860px, calc(100vw - 24px))"
    append-to-body
    destroy-on-close
    @update:model-value="emit('update:modelValue', $event)"
  >
    <el-steps :active="step" finish-status="success" align-center class="sso-onboarding__steps">
      <el-step title="选择路线" description="确定认证方式" />
      <el-step title="填写登记" description="建立应用主数据" />
      <el-step title="确认配置" description="预览接入边界" />
    </el-steps>

    <el-form ref="formRef" :model="form" :rules="rules" label-width="112px" class="sso-onboarding__form">
      <template v-if="step === 0">
        <el-alert
          title="接入向导只创建门户应用登记，不会写入目标系统，也不会保存密钥。"
          type="info"
          :closable="false"
          show-icon
          class="sso-onboarding__alert"
        />
        <el-form-item label="接入方式" prop="access_mode">
          <el-radio-group v-model="form.access_mode">
            <el-radio-button v-for="option in accessOptions" :key="option.value" :value="option.value">
              {{ option.label }}
            </el-radio-button>
          </el-radio-group>
        </el-form-item>
        <div class="sso-onboarding__route-grid">
          <el-card v-for="option in accessOptions" :key="option.value" shadow="never" :class="['sso-onboarding__route-card', { 'is-selected': form.access_mode === option.value }]" @click="form.access_mode = option.value">
            <div class="sso-onboarding__route-title">{{ option.label }}</div>
            <div class="sso-onboarding__route-description">{{ option.description }}</div>
            <el-tag size="small" :type="option.value === 'internal' ? 'success' : 'info'" effect="plain">{{ option.recommendation }}</el-tag>
          </el-card>
        </div>
      </template>

      <template v-else-if="step === 1">
        <el-alert
          :title="routeHint"
          type="success"
          :closable="false"
          show-icon
          class="sso-onboarding__alert"
        />
        <el-form-item label="系统名称" prop="name">
          <el-input v-model="form.name" maxlength="64" show-word-limit placeholder="例如：耗材管理系统" />
        </el-form-item>
        <el-form-item label="系统标识" prop="system_code">
          <el-input v-model="form.system_code" maxlength="64" placeholder="例如：material_system" @blur="normalizeSystemCode">
            <template #append>{{ form.system_code ? `DMS_SSO_${envToken}_SECRET` : '系统唯一编码' }}</template>
          </el-input>
          <div class="sso-onboarding__help">稳定且唯一，建议使用小写英文、数字和下划线；后续日志、配置和 Agent 路由都会使用它。</div>
        </el-form-item>
        <el-form-item label="入口地址" prop="url">
          <el-input v-model="form.url" placeholder="https://target.example.com/" />
        </el-form-item>
        <el-form-item label="部署拓扑" prop="deployment_topology">
          <el-select v-model="form.deployment_topology" style="width: 100%">
            <el-option v-for="option in topologyOptions" :key="option.value" :label="option.label" :value="option.value" />
          </el-select>
          <div class="sso-onboarding__help">用于后续判断反向代理、网络白名单和服务间 API 是否可达。</div>
        </el-form-item>
        <el-form-item label="业务 API 地址" prop="api_base_url">
          <el-input v-model="form.api_base_url" placeholder="可选，例如 https://target.example.com/api" />
          <div class="sso-onboarding__help">后续数据适配器、Agent 或 MCP 应调用此地址，不要让浏览器直接携带目标系统密钥。</div>
        </el-form-item>
        <el-form-item v-if="form.access_mode === 'internal'" label="内部 target" prop="target">
          <el-input v-model="form.target" maxlength="64" placeholder="例如：material_system" />
          <div class="sso-onboarding__help">最终登记为 internal:{{ form.target || '&lt;target&gt;' }}，必须与服务端 INTERNAL_SSO_TARGETS 的键一致。</div>
        </el-form-item>
        <el-form-item v-else-if="form.access_mode === 'iam'" label="IAM appId" prop="target">
          <el-input v-model="form.target" placeholder="填写 IAM 管理端登记的 appId" />
        </el-form-item>
        <template v-else-if="form.access_mode === 'oa'">
          <el-form-item label="OA 应用标识" prop="oa_app_id">
            <el-input v-model="form.oa_app_id" placeholder="填写 OA 应用编号" />
          </el-form-item>
          <el-form-item label="Ticket 地址" prop="getticket_url">
            <el-input v-model="form.getticket_url" placeholder="https://target.example.com/api/ticket" />
          </el-form-item>
        </template>
        <el-form-item label="健康检查地址" prop="health_check_url">
          <el-input v-model="form.health_check_url" placeholder="可选，例如 https://target.example.com/healthz" />
        </el-form-item>
        <el-form-item label="负责人" prop="owner_name">
          <el-input v-model="form.owner_name" placeholder="系统故障或联调问题的负责人" />
        </el-form-item>
        <el-form-item label="责任部门" prop="owner_department">
          <el-input v-model="form.owner_department" placeholder="例如：信息化部" />
        </el-form-item>
        <el-form-item label="用户主数据" prop="user_master_source">
          <el-select v-model="form.user_master_source" style="width: 100%">
            <el-option v-for="option in userSourceOptions" :key="option.value" :label="option.label" :value="option.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="退出地址" prop="logout_url">
          <el-input v-model="form.logout_url" placeholder="可选，例如 https://target.example.com/logout" />
        </el-form-item>
        <el-form-item label="系统版本" prop="version">
          <el-input v-model="form.version" placeholder="可选，例如 v1.2.0" />
        </el-form-item>
      </template>

      <template v-else>
        <el-alert title="确认后会创建一条建设中的应用登记。不会自动启用 SSO，也不会访问目标系统。" type="warning" :closable="false" show-icon class="sso-onboarding__alert" />
        <el-descriptions :column="2" border size="small" class="sso-onboarding__preview">
          <el-descriptions-item label="系统名称">{{ form.name }}</el-descriptions-item>
          <el-descriptions-item label="系统标识">{{ form.system_code }}</el-descriptions-item>
          <el-descriptions-item label="接入方式">{{ accessLabel }}</el-descriptions-item>
          <el-descriptions-item label="初始状态"><el-tag size="small">建设中</el-tag></el-descriptions-item>
          <el-descriptions-item label="入口地址" :span="2">{{ form.url }}</el-descriptions-item>
          <el-descriptions-item label="部署拓扑">{{ topologyLabel }}</el-descriptions-item>
          <el-descriptions-item label="用户主数据">{{ userSourceLabel }}</el-descriptions-item>
          <el-descriptions-item label="业务 API" :span="2">{{ form.api_base_url || '未登记，暂不启用数据适配或 Agent 调用' }}</el-descriptions-item>
          <el-descriptions-item v-if="form.access_mode === 'internal'" label="内部 target">internal:{{ form.target }}</el-descriptions-item>
          <el-descriptions-item v-if="form.access_mode === 'iam'" label="IAM appId">{{ form.target }}</el-descriptions-item>
          <el-descriptions-item v-if="form.access_mode === 'oa'" label="OA 应用标识">{{ form.oa_app_id }}</el-descriptions-item>
          <el-descriptions-item label="环境变量引用" :span="form.access_mode === 'link' || form.access_mode === 'oa' ? 2 : 1">{{ secretRef }}</el-descriptions-item>
          <el-descriptions-item label="健康检查">{{ form.health_check_url || '未登记，后续补充' }}</el-descriptions-item>
          <el-descriptions-item label="负责人">{{ form.owner_name || '未登记' }}</el-descriptions-item>
        </el-descriptions>
        <el-divider content-position="left">接入后的自动检查</el-divider>
        <div class="sso-onboarding__check-list">
          <div v-for="item in previewChecks" :key="item.label" class="sso-onboarding__check-item">
            <el-icon :color="item.ready ? 'var(--el-color-success)' : 'var(--el-color-warning)'"><component :is="item.ready ? CircleCheck : Warning" /></el-icon>
            <span>{{ item.label }}</span>
            <small>{{ item.detail }}</small>
          </div>
        </div>
      </template>
    </el-form>

    <template #footer>
      <el-button @click="close">取消</el-button>
      <el-button v-if="step > 0" @click="step -= 1">上一步</el-button>
      <el-button v-if="step < 2" type="primary" @click="next">下一步</el-button>
      <el-button v-else type="primary" :loading="submitting" @click="submit">创建应用登记</el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts" name="ssoOnboardingWizard">
import { computed, reactive, ref, watch } from 'vue';
import { ElMessage, type FormInstance, type FormRules } from 'element-plus';
import { CircleCheck, Warning } from '@element-plus/icons-vue';
import { AddObj } from './api';

const props = defineProps<{ modelValue: boolean }>();
const emit = defineEmits<{
  (event: 'update:modelValue', value: boolean): void;
  (event: 'created', id?: number): void;
}>();

const accessOptions = [
  { value: 'internal', label: 'DMS 内部票据', recommendation: '自研系统推荐', description: '同服务器、跨服务器内网系统都可以使用；DMS 负责身份，目标系统保留业务权限。' },
  { value: 'link', label: '普通链接', recommendation: '最快接入', description: '不改造目标系统，只登记入口并跳转；用户需要在目标系统单独登录。' },
  { value: 'iam', label: '统一 IAM', recommendation: '已有 IAM 系统', description: '目标系统已经登记 IAM appId，并且自身实现了 IAM 换票和本地会话。' },
  { value: 'oa', label: 'OA 认证', recommendation: '已有 OA 系统', description: '适用于通过 OA 完成认证的异构系统，需要 OA 应用和 Ticket 配置。' },
];

const formRef = ref<FormInstance>();
const step = ref(0);
const submitting = ref(false);
const form = reactive({
  name: '',
  system_code: '',
  url: '',
  access_mode: 'internal',
  target: '',
  oa_app_id: '',
  getticket_url: '',
  health_check_url: '',
  owner_name: '',
  owner_department: '',
  deployment_topology: 'unknown',
  api_base_url: '',
  logout_url: '',
  version: '',
  user_master_source: 'dms',
});

const topologyOptions = [
  { value: 'same_host', label: '同服务器/同主机' },
  { value: 'reachable_network', label: '跨服务器可联通' },
  { value: 'external_network', label: '跨网络或外部系统' },
  { value: 'unknown', label: '待确认' },
];
const userSourceOptions = [
  { value: 'dms', label: 'DMS 门户' },
  { value: 'provider', label: 'IAM/OA 认证中心' },
  { value: 'target', label: '子系统本地' },
];

const rules: FormRules = {
  name: [{ required: true, message: '请输入系统名称', trigger: 'blur' }],
  system_code: [{ required: true, message: '请输入稳定且唯一的系统标识', trigger: 'blur' }, { pattern: /^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/, message: '只能使用字母开头的字母、数字、下划线、点、冒号或短横线', trigger: 'blur' }],
  url: [{ required: true, message: '请输入 http(s) 入口地址', trigger: 'blur' }, { pattern: /^https?:\/\/\S+$/i, message: '入口地址必须是 http:// 或 https://', trigger: 'blur' }],
  target: [{ required: true, message: '请输入认证目标标识', trigger: 'blur' }],
  getticket_url: [{ pattern: /^https?:\/\/\S+$/i, message: 'Ticket 地址必须是 http:// 或 https://', trigger: 'blur' }],
  health_check_url: [{ pattern: /^https?:\/\/\S+$/i, message: '健康检查地址必须是 http:// 或 https://', trigger: 'blur' }],
};

const envToken = computed(() => normalizeToken(form.system_code || form.target));
const secretRef = computed(() => form.access_mode === 'internal' ? `DMS_SSO_${envToken.value}_SECRET` : form.access_mode === 'link' ? '无需 SSO 密钥' : '由对应 IAM/OA 管理端维护');
const accessLabel = computed(() => accessOptions.find(item => item.value === form.access_mode)?.label || form.access_mode);
const topologyLabel = computed(() => topologyOptions.find(item => item.value === form.deployment_topology)?.label || form.deployment_topology);
const userSourceLabel = computed(() => userSourceOptions.find(item => item.value === form.user_master_source)?.label || form.user_master_source);
const routeHint = computed(() => {
  if (form.access_mode === 'internal') return '内部票据系统会先以“建设中”登记，完成服务端 target 配置和 L0-L2 验证后再发布为可免密。';
  if (form.access_mode === 'iam') return 'IAM 系统需要目标系统自身完成 IAM appId 注册和换票实现，DMS 不保存 IAM 密钥。';
  if (form.access_mode === 'oa') return 'OA 接入需要目标系统和 OA 管理端完成 Ticket 联调，当前只登记门户入口和接入信息。';
  return '普通链接不会触发单点登录，适合暂时不能改造的旧系统。';
});
const previewChecks = computed(() => [
  { label: '门户入口信息', ready: Boolean(form.name && form.system_code && form.url), detail: '名称、system_code 和入口地址' },
  { label: '认证目标', ready: form.access_mode === 'link' || Boolean(form.target || (form.access_mode === 'oa' && form.oa_app_id)), detail: form.access_mode === 'internal' ? '将登记为 internal:<target>' : '目标系统认证标识' },
  { label: '服务端密钥', ready: form.access_mode !== 'internal', detail: form.access_mode === 'internal' ? `需要配置 ${secretRef.value}` : '不由 DMS 向导保存' },
  { label: '健康检查', ready: Boolean(form.health_check_url), detail: form.health_check_url ? '创建后可在管理中心执行检查' : '建议补充 /healthz 地址' },
  { label: '业务 API', ready: Boolean(form.api_base_url), detail: form.api_base_url ? '后续可供数据适配器或 Agent 使用' : '未登记时只提供门户跳转和 SSO' },
  { label: '真实链路验证', ready: false, detail: '创建后仍需完成 L0/L1/L2，不能直接发布为可免密' },
]);

watch(() => props.modelValue, (visible) => {
  if (visible) {
    step.value = 0;
    submitting.value = false;
  }
});

function normalizeToken(value: string) {
  return String(value || '').toUpperCase().replace(/[^A-Z0-9]+/g, '_').replace(/^_+|_+$/g, '') || 'SYSTEM';
}

function normalizeSystemCode() {
  form.system_code = form.system_code.trim().toLowerCase().replace(/\s+/g, '_');
  if (form.access_mode === 'internal' && !form.target) form.target = form.system_code;
}

async function next() {
  if (step.value === 0) {
    step.value = 1;
    return;
  }
  if (form.access_mode === 'oa' && (!form.oa_app_id.trim() || !/^https?:\/\/\S+$/i.test(form.getticket_url.trim()))) {
    ElMessage.warning('OA 接入需要填写 OA 应用标识和有效的 Ticket 地址');
    return;
  }
  const fields = step.value === 1 ? ['name', 'system_code', 'url', ...(form.access_mode === 'internal' || form.access_mode === 'iam' ? ['target'] : []), ...(form.access_mode === 'oa' ? ['oa_app_id', 'getticket_url'] : [])] : [];
  const valid = await formRef.value?.validateField(fields).catch(() => false);
  if (valid !== false) step.value += 1;
}

function close() {
  if (!submitting.value) emit('update:modelValue', false);
}

async function submit() {
  const valid = await formRef.value?.validate().catch(() => false);
  if (valid === false) {
    step.value = 1;
    return;
  }
  submitting.value = true;
  try {
    const response: any = await AddObj({
      name: form.name.trim(),
      system_code: form.system_code.trim(),
      url: form.url.trim(),
      access_mode: form.access_mode,
      release_state: 'building',
      iam_target_system_id: form.access_mode === 'internal' ? `internal:${form.target.trim()}` : form.access_mode === 'iam' ? form.target.trim() : '',
      oa_app_id: form.oa_app_id.trim(),
      getticket_url: form.getticket_url.trim(),
      health_check_url: form.health_check_url.trim(),
      api_base_url: form.api_base_url.trim(),
      logout_url: form.logout_url.trim(),
      deployment_topology: form.deployment_topology,
      user_master_source: form.user_master_source,
      version: form.version.trim(),
      integration_contract_version: 'sso-onboarding-v1',
      owner_name: form.owner_name.trim(),
      owner_department: form.owner_department.trim(),
      scene_group: 'other',
      scope_type: 3,
      is_enabled: true,
    });
    if (response?.code !== 2000) throw new Error(response?.msg || '应用登记创建失败');
    const id = Number(response?.data?.id || response?.data?.data?.id || 0) || undefined;
    ElMessage.success('应用登记已创建，请继续完成接入验证');
    emit('created', id);
    emit('update:modelValue', false);
  } catch (error: any) {
    ElMessage.error(error?.message || error?.msg || '应用登记创建失败');
  } finally {
    submitting.value = false;
  }
}
</script>

<style scoped lang="scss">
.sso-onboarding__steps { margin: 4px 18px 24px; }
.sso-onboarding__form { min-height: 360px; padding: 0 8px; }
.sso-onboarding__alert { margin-bottom: 18px; }
.sso-onboarding__route-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin: 20px 0 8px 112px; }
.sso-onboarding__route-card { cursor: pointer; transition: border-color .2s, box-shadow .2s; }
.sso-onboarding__route-card:hover, .sso-onboarding__route-card.is-selected { border-color: var(--el-color-primary); box-shadow: 0 0 0 1px var(--el-color-primary-light-5); }
.sso-onboarding__route-title { margin-bottom: 8px; color: var(--el-text-color-primary); font-weight: 600; }
.sso-onboarding__route-description, .sso-onboarding__help { color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.6; }
.sso-onboarding__route-description { min-height: 42px; margin-bottom: 12px; }
.sso-onboarding__help { margin-top: 4px; }
.sso-onboarding__preview { margin-bottom: 20px; }
.sso-onboarding__check-list { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px 18px; }
.sso-onboarding__check-item { display: grid; grid-template-columns: 20px auto; align-items: center; column-gap: 6px; padding: 9px 10px; border: 1px solid var(--el-border-color-lighter); border-radius: 6px; }
.sso-onboarding__check-item small { grid-column: 2; color: var(--el-text-color-secondary); font-size: 12px; }
@media (max-width: 680px) { .sso-onboarding__route-grid, .sso-onboarding__check-list { grid-template-columns: 1fr; } .sso-onboarding__route-grid { margin-left: 0; } :deep(.el-form-item__label) { width: 88px !important; } }
</style>
