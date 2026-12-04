<template>
  <fs-page class="sso-page">
    <el-tabs v-model="activeTab" class="sso-center-tabs" @tab-change="handleTabChange">
      <el-tab-pane label="SSO 总览" name="summary">
        <div class="sso-summary-pane">
          <ManagementSummary ref="summaryRef" />
        </div>
      </el-tab-pane>
      <el-tab-pane label="应用登记" name="apps">
        <div class="sso-app-pane">
          <fs-crud ref="crudRef" v-bind="crudBinding">
            <template #actionbar-right>
              <el-button
                type="danger"
                v-auth="'ssoAppLink:BatchDelete'"
                :icon="Delete"
                :disabled="selectedRowsCount === 0"
                @click="handleBatchDelete"
              >
                批量删除{{ selectedRowsCount > 0 ? `(${selectedRowsCount})` : '' }}
              </el-button>
            </template>
            <!-- 自定义图标上传插槽 -->
            <template #form_icon_image="{ form }">
              <FsIconUpload v-model="form.icon_image" />
            </template>
          </fs-crud>
        </div>
      </el-tab-pane>
      <el-tab-pane label="集成中心" name="integration">
        <div class="sso-integration-pane">
          <IntegrationCenter
            ref="integrationRef"
            @open-apps="activeTab = 'apps'"
            @open-verification="handleOpenVerification"
          />
        </div>
      </el-tab-pane>
      <el-tab-pane label="接入验证" name="verification">
        <div class="sso-verification-pane">
          <VerificationCenter ref="verificationRef" />
        </div>
      </el-tab-pane>
      <el-tab-pane label="API 能力目录" name="capabilities">
        <div class="sso-capability-pane">
          <CapabilityCenter ref="capabilityRef" />
        </div>
      </el-tab-pane>
      <el-tab-pane label="组织映射" name="organization">
        <div class="sso-organization-pane">
          <OrganizationCenter ref="organizationRef" />
        </div>
      </el-tab-pane>
    </el-tabs>
  </fs-page>
</template>

<script lang="ts" setup name="ssoAppLinkManage">
import { computed, nextTick, ref } from 'vue';
import { useFs } from '@fast-crud/fast-crud';
import { createCrudOptions } from './crud';
import { BatchDelete } from './api';
import { ElMessage, ElMessageBox } from 'element-plus';
import { Delete } from '@element-plus/icons-vue';
import XEUtils from 'xe-utils';
import FsIconUpload from '/@/components/fsIconUpload/index.vue';
import ManagementSummary from './ManagementSummary.vue';
import IntegrationCenter from './IntegrationCenter.vue';
import VerificationCenter from './VerificationCenter.vue';
import CapabilityCenter from './CapabilityCenter.vue';
import OrganizationCenter from './OrganizationCenter.vue';

const { crudBinding, crudRef, crudExpose, selectedRows } = useFs({ createCrudOptions });
const activeTab = ref('summary');
const summaryRef = ref<InstanceType<typeof ManagementSummary>>();
const verificationRef = ref<InstanceType<typeof VerificationCenter>>();
const integrationRef = ref<InstanceType<typeof IntegrationCenter>>();
const capabilityRef = ref<InstanceType<typeof CapabilityCenter>>();
const organizationRef = ref<InstanceType<typeof OrganizationCenter>>();

const selectedRowsCount = computed(() => selectedRows.value.length);

const handleBatchDelete = async () => {
  if (!selectedRows.value.length) return;
  await ElMessageBox.confirm(`确定要批量删除这 ${selectedRows.value.length} 条记录吗？`, '确认', {
    confirmButtonText: '确定', cancelButtonText: '取消', type: 'warning',
  });
  await BatchDelete(XEUtils.pluck(selectedRows.value, 'id'));
  ElMessage.success('批量删除成功');
  selectedRows.value = [];
  await crudExpose.doRefresh();
};

function handleTabChange(name: string) {
  if (name === 'summary') summaryRef.value?.reload();
  if (name === 'apps') crudExpose.doRefresh();
  if (name === 'verification') verificationRef.value?.reload();
  if (name === 'integration') integrationRef.value?.reload();
  if (name === 'capabilities') capabilityRef.value?.reload();
  if (name === 'organization') organizationRef.value?.reload();
}

async function handleOpenVerification(appId: number) {
  activeTab.value = 'verification';
  await nextTick();
  verificationRef.value?.selectApp(appId);
}

</script>

<style scoped lang="scss">
/*
 * FastCrud 默认按内容计算高度。放入 el-tabs 后，如果 tabs 没有形成完整的
 * flex 高度链，fs-crud-container 会退回 300px，表格体只剩一行左右。
 * 这里让页面、tabs、pane、crud 逐级填满主内容区，并把滚动交给表格自身。
 */
.sso-page {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.sso-center-tabs {
  display: flex;
  flex: 1 1 auto;
  /* Element Plus 的 top tabs 将 header 放在 DOM 末尾，需要 reverse 才能视觉置顶。 */
  flex-direction: column-reverse;
  min-height: 0;
  height: 100%;

  :deep(.el-tabs__header) {
    flex: 0 0 auto;
    margin-bottom: 0;
  }

  :deep(.el-tabs__content) {
    flex: 1 1 auto;
    min-height: 0;
    height: 0;
    overflow: hidden;
  }

  :deep(.el-tab-pane) {
    height: 100%;
    min-height: 0;
    overflow: hidden;
  }

  .sso-summary-pane {
    height: 100%;
    min-height: 0;
    overflow: auto;
  }

  .sso-app-pane {
    height: 100%;
    min-height: 0;
    overflow: hidden;
  }

  .sso-verification-pane {
    height: 100%;
    min-height: 0;
    overflow: hidden;
  }

  .sso-integration-pane {
    height: 100%;
    min-height: 0;
    overflow: auto;
  }

  .sso-capability-pane {
    height: 100%;
    min-height: 0;
    overflow: hidden;
  }

  .sso-organization-pane {
    height: 100%;
    min-height: 0;
    overflow: auto;
  }

  :deep(.fs-crud-container) {
    height: 100%;
    min-height: 0;
  }
}
</style>
