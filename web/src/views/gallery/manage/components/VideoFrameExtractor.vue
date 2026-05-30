<template>
  <el-dialog
    v-model="visible"
    title="视频抽帧"
    width="920px"
    destroy-on-close
    @closed="handleClosed"
  >
    <div v-if="videoRow" class="extractor-wrap">
      <div class="video-panel">
        <video
          v-if="videoRow.video_url"
          ref="videoRef"
          class="preview-video"
          :src="videoRow.video_url"
          controls
          @loadedmetadata="onVideoLoaded"
          @timeupdate="onTimeUpdate"
        />
        <p v-else class="hint">无法加载视频地址</p>
        <p class="meta">
          时长：{{ formatDuration(duration) }}
          <el-tag v-if="!ffmpegOk" type="warning" size="small" style="margin-left: 8px">ffmpeg 不可用</el-tag>
        </p>
      </div>

      <el-form label-width="100px" class="range-form">
        <el-form-item label="起始时间">
          <el-input-number v-model="startTime" :min="0" :max="duration" :step="0.1" :precision="2" />
          <span class="unit">秒</span>
        </el-form-item>
        <el-form-item label="结束时间">
          <el-input-number v-model="endTime" :min="startTime" :max="duration" :step="0.1" :precision="2" />
          <span class="unit">秒</span>
        </el-form-item>
        <el-form-item label="抽帧间隔">
          <el-slider v-model="fps" :min="0.2" :max="5" :step="0.1" show-input style="max-width: 360px" />
          <span class="unit">帧/秒（越大抽得越多）</span>
        </el-form-item>
        <el-form-item label="当前时刻">
          <el-input-number v-model="currentTime" :min="0" :max="duration" :step="0.1" :precision="2" />
          <el-button size="small" style="margin-left: 8px" @click="seekToCurrent">跳到该时刻</el-button>
          <el-button size="small" @click="addCurrentTimestamp">加入指定时刻</el-button>
        </el-form-item>
        <el-form-item v-if="customTimestamps.length" label="指定时刻">
          <el-tag
            v-for="(t, i) in customTimestamps"
            :key="i"
            closable
            size="small"
            style="margin: 2px"
            @close="customTimestamps.splice(i, 1)"
          >
            {{ formatDuration(t) }}
          </el-tag>
        </el-form-item>
        <el-form-item label="时间戳标签">
          <el-switch
            v-model="addTimestampTag"
            active-text="开启"
            inactive-text="关闭"
            :active-value="true"
            :inactive-value="false"
          />
          <el-tooltip
            content="开启后，保存的图片会自动添加时间戳标签（如 02:33）到标签和标题中"
            placement="top"
          >
            <el-icon style="margin-left: 6px; cursor: help; color: #909399">
              <QuestionFilled />
            </el-icon>
          </el-tooltip>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="previewLoading" :disabled="!ffmpegOk" @click="runPreview">
            生成预览
          </el-button>
          <el-button
            type="success"
            :loading="saveLoading"
            :disabled="!selectedTimes.length || !ffmpegOk"
            @click="saveSelected"
          >
            保存选中到相册（{{ selectedTimes.length }}）
          </el-button>
          <el-button
            v-if="previewFrames.length"
            :type="isAllSelected ? 'warning' : 'info'"
            plain
            @click="toggleSelectAll"
          >
            <el-icon style="margin-right: 4px">
              <component :is="isAllSelected ? 'RemoveFilled' : 'CircleCheckFilled'" />
            </el-icon>
            {{ isAllSelected ? '取消全选' : '全选' }}
          </el-button>
        </el-form-item>
      </el-form>

      <div v-if="previewFrames.length" class="frames-grid">
        <div
          v-for="frame in previewFrames"
          :key="frame.index"
          class="frame-card"
          :class="{ selected: isFrameSelected(frame), error: frame.error }"
        >
          <div class="frame-image-wrapper" @click="toggleFrame(frame)">
            <el-image
              v-if="frame.preview_base64"
              :src="'data:' + (frame.mime_type || 'image/jpeg') + ';base64,' + frame.preview_base64"
              :preview-src-list="[
                'data:' + (frame.mime_type || 'image/jpeg') + ';base64,' + frame.preview_base64
              ]"
              :initial-index="0"
              fit="cover"
              preview-teleported
              @click.stop
            >
              <template #error>
                <div class="frame-error">加载失败</div>
              </template>
            </el-image>
            <div v-else class="frame-error">{{ frame.error || '失败' }}</div>
          </div>
          <div class="frame-label" @click="toggleFrame(frame)">{{ frame.time_label }}</div>
        </div>
      </div>
      <el-empty v-else-if="previewTried" description="暂无预览，请调整时间范围后点击「生成预览」" />
    </div>
  </el-dialog>
</template>

<script lang="ts" setup>
import { computed, ref, watch } from 'vue';
import { ElMessage } from 'element-plus';
import { QuestionFilled, CircleCheckFilled, RemoveFilled } from '@element-plus/icons-vue';
import {
  ExtractVideoFramesPreview,
  ExtractVideoFramesSave,
  GetVideoMeta
} from '../../api';

const props = defineProps<{
  modelValue: boolean;
  videoRow: Record<string, any> | null;
}>();

const emit = defineEmits<{
  (e: 'update:modelValue', v: boolean): void;
  (e: 'saved'): void;
}>();

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v)
});

const videoRef = ref<HTMLVideoElement | null>(null);
const duration = ref(0);
const ffmpegOk = ref(true);
const startTime = ref(0);
const endTime = ref(0);
const fps = ref(1);
const currentTime = ref(0);
const customTimestamps = ref<number[]>([]);
const previewFrames = ref<any[]>([]);
const previewLoading = ref(false);
const saveLoading = ref(false);
const previewTried = ref(false);
const selectedKeys = ref<Set<string>>(new Set());
const addTimestampTag = ref(false); // 时间戳标签开关

const selectedTimes = computed(() =>
  previewFrames.value
    .filter((f) => f.preview_base64 && selectedKeys.value.has(frameKey(f)))
    .map((f) => f.time)
);

// 计算是否全选
const isAllSelected = computed(() => {
  const validFrames = previewFrames.value.filter((f) => f.preview_base64);
  if (!validFrames.length) return false;
  return validFrames.every((f) => selectedKeys.value.has(frameKey(f)));
});

function frameKey(f: any) {
  return String(f.index) + '_' + String(f.time);
}

function formatDuration(sec: number) {
  const s = Math.max(0, Math.floor(sec || 0));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${m}:${String(r).padStart(2, '0')}`;
}

function isFrameSelected(frame: any) {
  return selectedKeys.value.has(frameKey(frame));
}

function toggleFrame(frame: any) {
  if (!frame.preview_base64) return;
  const k = frameKey(frame);
  const next = new Set(selectedKeys.value);
  if (next.has(k)) next.delete(k);
  else next.add(k);
  selectedKeys.value = next;
}

// 全选/取消全选
function toggleSelectAll() {
  const validFrames = previewFrames.value.filter((f) => f.preview_base64);
  if (!validFrames.length) return;
  
  const next = new Set(selectedKeys.value);
  if (isAllSelected.value) {
    // 取消全选
    validFrames.forEach((f) => next.delete(frameKey(f)));
  } else {
    // 全选
    validFrames.forEach((f) => next.add(frameKey(f)));
  }
  selectedKeys.value = next;
}

async function loadMeta() {
  if (!props.videoRow?.id) return;
  try {
    const res: any = await GetVideoMeta(props.videoRow.id);
    const d = res?.data ?? res;
    duration.value = Number(d.duration_seconds) || 0;
    ffmpegOk.value = d.ffmpeg_available !== false;
    endTime.value = duration.value;
  } catch {
    duration.value = Number(props.videoRow.duration_seconds) || 0;
    endTime.value = duration.value;
  }
}

function onVideoLoaded() {
  const v = videoRef.value;
  if (v && v.duration && !isNaN(v.duration)) {
    duration.value = v.duration;
    if (!endTime.value) endTime.value = v.duration;
  }
}

function onTimeUpdate() {
  if (videoRef.value) currentTime.value = Math.round(videoRef.value.currentTime * 100) / 100;
}

function seekToCurrent() {
  if (videoRef.value) videoRef.value.currentTime = currentTime.value;
}

function addCurrentTimestamp() {
  const t = currentTime.value;
  if (!customTimestamps.value.includes(t)) customTimestamps.value.push(t);
}

async function runPreview() {
  if (!props.videoRow?.id) return;
  previewLoading.value = true;
  previewTried.value = true;
  selectedKeys.value = new Set();
  try {
    const payload: any = { max_frames: 30 };
    if (customTimestamps.value.length) {
      payload.timestamps = [...customTimestamps.value];
    } else {
      payload.start_time = startTime.value;
      payload.end_time = endTime.value;
      payload.fps = fps.value;
    }
    const res: any = await ExtractVideoFramesPreview(props.videoRow.id, payload);
    const d = res?.data ?? res;
    previewFrames.value = d.frames || [];
    previewFrames.value.forEach((f: any) => {
      if (f.preview_base64) selectedKeys.value.add(frameKey(f));
    });
    selectedKeys.value = new Set(selectedKeys.value);
    if (!previewFrames.value.length) ElMessage.warning('未生成预览帧');
  } catch (e: any) {
    ElMessage.error(e?.msg || e?.message || '预览失败');
  } finally {
    previewLoading.value = false;
  }
}

async function saveSelected() {
  if (!props.videoRow?.id || !selectedTimes.value.length) return;
  saveLoading.value = true;
  try {
    const res: any = await ExtractVideoFramesSave(props.videoRow.id, {
      times: selectedTimes.value,
      tag_prefix: '抽帧',
      title_prefix: props.videoRow.title || '视频',
      add_timestamp_tag: addTimestampTag.value // 传递时间戳标签开关
    });
    ElMessage.success(res?.msg || '已保存到相册');
    emit('saved');
    visible.value = false;
  } catch (e: any) {
    ElMessage.error(e?.msg || e?.message || '保存失败');
  } finally {
    saveLoading.value = false;
  }
}

function handleClosed() {
  previewFrames.value = [];
  customTimestamps.value = [];
  selectedKeys.value = new Set();
  previewTried.value = false;
  addTimestampTag.value = false; // 重置开关
}

watch(
  () => props.modelValue,
  (v) => {
    if (v && props.videoRow) {
      loadMeta();
      startTime.value = 0;
      currentTime.value = 0;
    }
  }
);
</script>

<style scoped lang="scss">
.extractor-wrap {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.video-panel {
  .preview-video {
    width: 100%;
    max-height: 280px;
    background: #000;
    border-radius: 8px;
  }
  .meta {
    margin: 8px 0 0;
    font-size: 13px;
    color: #64748b;
  }
}
.range-form .unit {
  margin-left: 8px;
  font-size: 12px;
  color: #94a3b8;
}

.range-form {
  :deep(.el-form-item__label) {
    font-weight: 500;
  }
  
  .el-switch {
    --el-switch-on-color: #0d9488;
  }
  
  .el-icon {
    vertical-align: middle;
  }
}
.frames-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 10px;
  max-height: 320px;
  overflow-y: auto;
}
.frame-card {
  border: 2px solid #e2e8f0;
  border-radius: 8px;
  overflow: hidden;
  &.selected {
    border-color: #0d9488;
  }
  &.error {
    opacity: 0.6;
  }
  .frame-image-wrapper {
    cursor: pointer;
    position: relative;
    height: 90px;
    &:hover::after {
      content: '🔍';
      position: absolute;
      top: 50%;
      left: 50%;
      transform: translate(-50%, -50%);
      font-size: 24px;
      background: rgba(0, 0, 0, 0.5);
      color: white;
      width: 40px;
      height: 40px;
      border-radius: 50%;
      display: flex;
      align-items: center;
      justify-content: center;
      pointer-events: none;
    }
    :deep(.el-image) {
      width: 100%;
      height: 100%;
      display: block;
      img {
        width: 100%;
        height: 100%;
        object-fit: cover;
      }
    }
  }
  .frame-label {
    font-size: 11px;
    text-align: center;
    padding: 4px;
    background: #f8fafc;
    cursor: pointer;
  }
  .frame-error {
    height: 90px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 12px;
    color: #94a3b8;
  }
}
</style>
