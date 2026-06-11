<template>
  <div class="fs-icon-upload">
    <el-upload
      :show-file-list="false"
      :before-upload="handleBeforeUpload"
      :http-request="() => {}"
      accept="image/*"
      action="#"
    >
      <div class="icon-upload-box">
        <img v-if="modelValue" :src="previewSrc" class="icon-upload-preview" />
        <el-icon v-else class="icon-upload-placeholder"><Plus /></el-icon>
      </div>
      <el-button text type="primary" size="small" style="margin-left:12px">
        {{ modelValue ? '更换图片' : '上传图片' }}
      </el-button>
    </el-upload>
    <el-button v-if="modelValue" text type="danger" size="small" @click="$emit('update:modelValue', '')">清除</el-button>

    <!-- 裁剪弹窗 -->
    <el-dialog v-model="cropperVisible" title="裁剪图标（80×80）" width="520px" destroy-on-close>
      <div class="cropper-container">
        <vue-cropper
          ref="cropperRef"
          :img="cropperImg"
          :auto-crop="true"
          :auto-crop-width="80"
          :auto-crop-height="80"
          :fixed-box="true"
          :fixed="true"
          :fixed-number="[1, 1]"
          output-type="png"
        />
      </div>
      <template #footer>
        <el-button @click="cropperVisible = false">取消</el-button>
        <el-button type="primary" @click="handleCropConfirm">裁剪并上传</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script lang="ts" setup>
import { ref, computed } from 'vue';
import { Plus } from '@element-plus/icons-vue';
import { VueCropper } from 'vue-cropper';
import 'vue-cropper/dist/index.css';
import { UploadIcon as ssoUploadIcon } from '/@/views/sso_apps/api';
import { ElMessage } from 'element-plus';
import { getMediaURL } from '/@/utils/baseUrl';

const props = withDefaults(
	defineProps<{
		modelValue: string;
		uploadFn?: (file: File) => Promise<any>;
	}>(),
	{ uploadFn: undefined }
);
const emit = defineEmits(['update:modelValue']);

const previewSrc = computed(() => (props.modelValue ? getMediaURL(props.modelValue) : ''));

/** 实际使用的上传函数：优先用传入的，否则用 SSO 默认的 */
function resolveUploadFn(): (file: File) => Promise<any> {
	return props.uploadFn ?? ssoUploadIcon;
}

const cropperVisible = ref(false);
const cropperImg = ref('');
const cropperRef = ref<any>(null);

const handleBeforeUpload = (file: File) => {
  const reader = new FileReader();
  reader.onload = (e: any) => {
    cropperImg.value = e.target.result;
    cropperVisible.value = true;
  };
  reader.readAsDataURL(file);
  return false; // 阻止默认上传
};

const handleCropConfirm = async () => {
  if (!cropperRef.value) return;
  cropperRef.value.getCropBlob(async (blob: Blob) => {
    try {
      const file = new File([blob], `icon_${Date.now()}.png`, { type: 'image/png' });
      const uploadFn = resolveUploadFn();
      const res: any = await uploadFn(file);
      if (res?.code === 2000 && res.data?.url) {
        emit('update:modelValue', res.data.url);
        ElMessage.success('图标上传成功');
      }
    } catch {
      ElMessage.error('上传失败');
    }
    cropperVisible.value = false;
  });
};
</script>

<style scoped>
.fs-icon-upload { display: flex; align-items: center; gap: 8px; }
.icon-upload-box {
  width: 60px; height: 60px;
  border: 1px dashed var(--el-border-color);
  border-radius: 8px;
  display: flex; align-items: center; justify-content: center;
  overflow: hidden; cursor: pointer;
}
.icon-upload-preview { width: 100%; height: 100%; object-fit: contain; }
.icon-upload-placeholder { font-size: 24px; color: var(--el-text-color-secondary); }
.cropper-container { height: 320px; }
</style>
