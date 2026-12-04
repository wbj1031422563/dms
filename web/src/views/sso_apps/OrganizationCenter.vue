<template>
  <div v-loading="loading" class="sso-organization">
    <div class="sso-organization__toolbar">
      <div>
        <h3>组织与角色映射</h3>
        <p>把 IAM 的身份和组织标识映射到 DMS 本地 RBAC；不在浏览器保存 IAM 凭据，也不会在页面打开时请求 IAM。</p>
      </div>
      <div class="sso-organization__actions">
        <el-button :icon="Refresh" :loading="loading" @click="reload">刷新映射</el-button>
        <el-button type="primary" @click="openRoleDialog()">新增角色映射</el-button>
        <el-button type="success" plain @click="openDeptDialog()">新增部门映射</el-button>
      </div>
    </div>

    <el-alert
      title="映射只影响 DMS 登录后的本地角色/部门同步，不会改变 IAM 原始数据；调整前请先确认目标系统的权限边界。"
      type="info"
      show-icon
      :closable="false"
      class="sso-organization__alert"
    />

    <div class="sso-organization__metrics">
      <el-card shadow="never"><span>角色映射</span><strong>{{ roleMappings.length }}</strong><small>当前加载的映射</small></el-card>
      <el-card shadow="never"><span>部门映射</span><strong>{{ deptMappings.length }}</strong><small>当前加载的映射</small></el-card>
      <el-card shadow="never"><span>自动同步</span><strong>{{ autoSyncCount }}</strong><small>启用中的角色/部门映射</small></el-card>
      <el-card shadow="never"><span>近 24 小时失败</span><strong class="is-danger">{{ syncStats.failed || 0 }}</strong><small>只读统计</small></el-card>
    </div>

    <div class="sso-organization__grid">
      <el-card shadow="never" class="sso-organization__table-card">
        <template #header>
          <div class="sso-organization__card-header"><span>IAM 角色 → DMS 角色</span><el-button link type="primary" @click="openRoleDialog()">新增</el-button></div>
        </template>
        <el-table :data="roleMappings" border stripe size="small" empty-text="暂无角色映射">
          <el-table-column prop="iam_role_code" label="IAM 编码" min-width="150" show-overflow-tooltip />
          <el-table-column prop="iam_role_name" label="IAM 名称" min-width="130" show-overflow-tooltip />
          <el-table-column prop="local_role_name" label="DMS 角色" min-width="130" show-overflow-tooltip />
          <el-table-column label="同步" width="92">
            <template #default="{ row }"><el-tag size="small" :type="row.auto_sync && row.is_active ? 'success' : 'info'">{{ row.auto_sync && row.is_active ? '自动' : '手动' }}</el-tag></template>
          </el-table-column>
          <el-table-column label="状态" width="86">
            <template #default="{ row }"><el-tag size="small" :type="row.is_active ? 'success' : 'info'">{{ row.is_active ? '启用' : '停用' }}</el-tag></template>
          </el-table-column>
          <el-table-column label="操作" width="78" fixed="right"><template #default="{ row }"><el-button link type="primary" @click="openRoleDialog(row)">编辑</el-button></template></el-table-column>
        </el-table>
      </el-card>

      <el-card shadow="never" class="sso-organization__table-card">
        <template #header>
          <div class="sso-organization__card-header"><span>IAM 部门 → DMS 部门</span><el-button link type="primary" @click="openDeptDialog()">新增</el-button></div>
        </template>
        <el-table :data="deptMappings" border stripe size="small" empty-text="暂无部门映射">
          <el-table-column prop="iam_dept_code" label="IAM 编码" min-width="150" show-overflow-tooltip />
          <el-table-column prop="iam_dept_name" label="IAM 名称" min-width="130" show-overflow-tooltip />
          <el-table-column prop="local_dept_name" label="DMS 部门" min-width="130" show-overflow-tooltip />
          <el-table-column label="同步" width="92">
            <template #default="{ row }"><el-tag size="small" :type="row.auto_sync && row.is_active ? 'success' : 'info'">{{ row.auto_sync && row.is_active ? '自动' : '手动' }}</el-tag></template>
          </el-table-column>
          <el-table-column label="状态" width="86">
            <template #default="{ row }"><el-tag size="small" :type="row.is_active ? 'success' : 'info'">{{ row.is_active ? '启用' : '停用' }}</el-tag></template>
          </el-table-column>
          <el-table-column label="操作" width="78" fixed="right"><template #default="{ row }"><el-button link type="primary" @click="openDeptDialog(row)">编辑</el-button></template></el-table-column>
        </el-table>
      </el-card>
    </div>

    <el-alert v-if="loadError" :title="loadError" type="warning" show-icon :closable="false" class="sso-organization__error" />

    <el-dialog v-model="roleDialogVisible" :title="roleForm.id ? '编辑角色映射' : '新增角色映射'" width="min(620px, calc(100vw - 24px))" append-to-body>
      <el-form ref="roleFormRef" :model="roleForm" :rules="roleRules" label-width="112px">
        <el-form-item label="IAM 角色编码" prop="iam_role_code"><el-input v-model="roleForm.iam_role_code" maxlength="128" placeholder="例如 DEPT_MANAGER" /></el-form-item>
        <el-form-item label="IAM 角色名称" prop="iam_role_name"><el-input v-model="roleForm.iam_role_name" maxlength="128" /></el-form-item>
        <el-form-item label="角色类型"><el-input v-model="roleForm.iam_role_type" maxlength="64" placeholder="组织角色 / 应用角色" /></el-form-item>
        <el-form-item label="DMS 本地角色" prop="local_role"><el-select v-model="roleForm.local_role" filterable class="sso-organization__full" placeholder="选择本地 RBAC 角色"><el-option v-for="item in localRoles" :key="item.id" :label="`${item.name} · ${item.key}`" :value="item.id" /></el-select></el-form-item>
        <el-form-item label="同步策略"><el-switch v-model="roleForm.auto_sync" active-text="登录时自动同步" /></el-form-item>
        <el-form-item label="是否启用"><el-switch v-model="roleForm.is_active" /></el-form-item>
        <el-form-item label="优先级"><el-input-number v-model="roleForm.priority" :min="-999" :max="999" /></el-form-item>
        <el-form-item label="备注"><el-input v-model="roleForm.remark" type="textarea" maxlength="500" show-word-limit /></el-form-item>
      </el-form>
      <template #footer><el-button @click="roleDialogVisible = false">取消</el-button><el-button type="primary" :loading="saving" @click="saveRole">保存映射</el-button></template>
    </el-dialog>

    <el-dialog v-model="deptDialogVisible" :title="deptForm.id ? '编辑部门映射' : '新增部门映射'" width="min(620px, calc(100vw - 24px))" append-to-body>
      <el-form ref="deptFormRef" :model="deptForm" :rules="deptRules" label-width="112px">
        <el-form-item label="IAM 部门编码" prop="iam_dept_code"><el-input v-model="deptForm.iam_dept_code" maxlength="128" placeholder="例如 RD_CENTER" /></el-form-item>
        <el-form-item label="IAM 部门名称" prop="iam_dept_name"><el-input v-model="deptForm.iam_dept_name" maxlength="128" /></el-form-item>
        <el-form-item label="部门路径"><el-input v-model="deptForm.iam_dept_path" maxlength="500" placeholder="例如 /集团/研发中心" /></el-form-item>
        <el-form-item label="IAM 上级编码"><el-input v-model="deptForm.iam_parent_dept_code" maxlength="128" /></el-form-item>
        <el-form-item label="DMS 本地部门" prop="local_dept"><el-tree-select v-model="deptForm.local_dept" :data="localDepts" node-key="id" filterable check-strictly class="sso-organization__full" placeholder="选择本地部门" :props="{ label: 'name', value: 'id' }" /></el-form-item>
        <el-form-item label="同步策略"><el-switch v-model="deptForm.auto_sync" active-text="登录时自动同步" /></el-form-item>
        <el-form-item label="是否启用"><el-switch v-model="deptForm.is_active" /></el-form-item>
      </el-form>
      <template #footer><el-button @click="deptDialogVisible = false">取消</el-button><el-button type="primary" :loading="saving" @click="saveDept">保存映射</el-button></template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts" name="ssoOrganizationCenter">
import { computed, onMounted, reactive, ref } from 'vue';
import { ElMessage, type FormInstance, type FormRules } from 'element-plus';
import { Refresh } from '@element-plus/icons-vue';
import { request } from '/@/utils/service';
import { AddIAMDeptMapping, AddIAMRoleMapping, GetIAMDeptMappings, GetIAMRoleMappings, GetLocalIAMOptions, UpdateIAMDeptMapping, UpdateIAMRoleMapping } from './api';

const loading = ref(false);
const saving = ref(false);
const loadError = ref('');
const roleMappings = ref<any[]>([]);
const deptMappings = ref<any[]>([]);
const localRoles = ref<any[]>([]);
const localDepts = ref<any[]>([]);
const syncStats = ref<any>({ failed: 0 });
const roleDialogVisible = ref(false);
const deptDialogVisible = ref(false);
const roleFormRef = ref<FormInstance>();
const deptFormRef = ref<FormInstance>();

const roleForm = reactive<any>(createRoleForm());
const deptForm = reactive<any>(createDeptForm());
const roleRules: FormRules = {
  iam_role_code: [{ required: true, message: '请输入 IAM 角色编码', trigger: 'blur' }],
  iam_role_name: [{ required: true, message: '请输入 IAM 角色名称', trigger: 'blur' }],
  local_role: [{ required: true, message: '请选择 DMS 本地角色', trigger: 'change' }],
};
const deptRules: FormRules = {
  iam_dept_code: [{ required: true, message: '请输入 IAM 部门编码', trigger: 'blur' }],
  iam_dept_name: [{ required: true, message: '请输入 IAM 部门名称', trigger: 'blur' }],
  local_dept: [{ required: true, message: '请选择 DMS 本地部门', trigger: 'change' }],
};

const autoSyncCount = computed(() => roleMappings.value.filter((item) => item.auto_sync && item.is_active).length + deptMappings.value.filter((item) => item.auto_sync && item.is_active).length);

function createRoleForm() {
  return { id: undefined, iam_role_code: '', iam_role_name: '', iam_role_type: '', local_role: undefined, auto_sync: true, is_active: true, priority: 0, remark: '' };
}

function createDeptForm() {
  return { id: undefined, iam_dept_code: '', iam_dept_name: '', iam_dept_path: '', iam_parent_dept_code: '', local_dept: undefined, auto_sync: false, is_active: true };
}

function resetForm(target: any, source: any) {
  Object.assign(target, source);
}

function listData(response: any) {
  return Array.isArray(response?.data) ? response.data : Array.isArray(response?.data?.results) ? response.data.results : [];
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

async function reload() {
  loading.value = true;
  loadError.value = '';
  try {
    const [rolesResponse, deptsResponse, options]: any[] = await Promise.all([
      GetIAMRoleMappings({ page: 1, limit: 200 }),
      GetIAMDeptMappings({ page: 1, limit: 200 }),
      GetLocalIAMOptions(),
    ]);
    const statsResponse: any = await request({ url: '/api/iam/roles/sync/stats/', method: 'get' }).catch(() => null);
    if (rolesResponse?.code === 2000) roleMappings.value = listData(rolesResponse);
    if (deptsResponse?.code === 2000) deptMappings.value = listData(deptsResponse);
    if (options?.[0]?.code === 2000) localRoles.value = options[0].data || [];
    if (options?.[1]?.code === 2000) localDepts.value = buildDeptTree(options[1].data || []);
    if (statsResponse?.code === 2000) syncStats.value = statsResponse.data?.last_24h || syncStats.value;
  } catch (error: any) {
    loadError.value = error?.msg || '组织映射加载失败，请确认当前账号具有 SSO 管理权限。';
  } finally {
    loading.value = false;
  }
}

function openRoleDialog(row?: any) {
  resetForm(roleForm, row ? { ...createRoleForm(), ...row } : createRoleForm());
  roleDialogVisible.value = true;
}

function openDeptDialog(row?: any) {
  resetForm(deptForm, row ? { ...createDeptForm(), ...row } : createDeptForm());
  deptDialogVisible.value = true;
}

async function saveRole() {
  if (!(await roleFormRef.value?.validate().catch(() => false))) return;
  saving.value = true;
  try {
    const response: any = roleForm.id ? await UpdateIAMRoleMapping({ ...roleForm }) : await AddIAMRoleMapping({ ...roleForm });
    if (response?.code !== 2000) throw new Error(response?.msg || '角色映射保存失败');
    ElMessage.success('角色映射已保存');
    roleDialogVisible.value = false;
    await reload();
  } catch (error: any) {
    ElMessage.error(error?.msg || error?.message || '角色映射保存失败');
  } finally {
    saving.value = false;
  }
}

async function saveDept() {
  if (!(await deptFormRef.value?.validate().catch(() => false))) return;
  saving.value = true;
  try {
    const response: any = deptForm.id ? await UpdateIAMDeptMapping({ ...deptForm }) : await AddIAMDeptMapping({ ...deptForm });
    if (response?.code !== 2000) throw new Error(response?.msg || '部门映射保存失败');
    ElMessage.success('部门映射已保存');
    deptDialogVisible.value = false;
    await reload();
  } catch (error: any) {
    ElMessage.error(error?.msg || error?.message || '部门映射保存失败');
  } finally {
    saving.value = false;
  }
}

defineExpose({ reload });
onMounted(reload);
</script>

<style scoped lang="scss">
.sso-organization { padding: 4px 4px 24px; }
.sso-organization__toolbar, .sso-organization__card-header { display: flex; align-items: center; justify-content: space-between; gap: 16px; }
.sso-organization__toolbar { margin-bottom: 16px; h3 { margin: 0 0 6px; color: var(--el-text-color-primary); font-size: 20px; } p { margin: 0; color: var(--el-text-color-secondary); font-size: 13px; } }
.sso-organization__actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; }
.sso-organization__alert, .sso-organization__error { margin-bottom: 16px; }
.sso-organization__metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 16px; }
.sso-organization__metrics .el-card { min-width: 0; }
.sso-organization__metrics span, .sso-organization__metrics small { display: block; color: var(--el-text-color-secondary); font-size: 12px; }
.sso-organization__metrics strong { display: block; margin: 8px 0 4px; color: var(--el-color-primary); font-size: 26px; }
.sso-organization__metrics strong.is-danger { color: var(--el-color-danger); }
.sso-organization__grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
.sso-organization__table-card { min-width: 0; }
.sso-organization__full { width: 100%; }
@media (max-width: 1000px) { .sso-organization__metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); } .sso-organization__grid { grid-template-columns: 1fr; } }
@media (max-width: 620px) { .sso-organization__toolbar, .sso-organization__card-header { align-items: flex-start; flex-direction: column; } .sso-organization__actions { justify-content: flex-start; width: 100%; } .sso-organization__metrics { grid-template-columns: 1fr; } }
</style>
