<template>
  <fs-page>
    <el-tabs v-model="activeTab" class="sso-center-tabs" @tab-change="handleTabChange">
      <el-tab-pane label="SSO 总览" name="summary">
        <ManagementSummary ref="summaryRef" />
      </el-tab-pane>
      <el-tab-pane label="应用登记" name="apps">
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
      </el-tab-pane>
    </el-tabs>
  </fs-page>
</template>

<script lang="ts" setup name="ssoAppLinkManage">
import { computed, ref } from 'vue';
import { useFs } from '@fast-crud/fast-crud';
import { createCrudOptions } from './crud';
import { BatchDelete } from './api';
import { ElMessage, ElMessageBox } from 'element-plus';
import { Delete } from '@element-plus/icons-vue';
import XEUtils from 'xe-utils';
import FsIconUpload from '/@/components/fsIconUpload/index.vue';
import ManagementSummary from './ManagementSummary.vue';

const { crudBinding, crudRef, crudExpose, selectedRows } = useFs({ createCrudOptions });
const activeTab = ref('summary');
const summaryRef = ref<InstanceType<typeof ManagementSummary>>();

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
}

</script>
