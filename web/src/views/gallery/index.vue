<template>
  <PageShell class="gallery-page" title="产品图库" description="默认按相册浏览；可切换为全部图片视图进行筛选与检索">
    <template #actions>
      <el-button :loading="showAllImages ? loading : albumsLoading" @click="showAllImages ? loadImages() : loadAlbums()">刷新当前视图</el-button>
    </template>

    <!-- 筛选区：相册 + 结构化 + 搜索 合一 -->
    <PageSection class="gallery-filters" label="图库筛选" data-guide="gallery-filters">
      <PageToolbar class="filters-row filters-view" label="图库视图与下载">
        <div class="view-left">
          <el-checkbox v-model="showAllImages" @change="handleViewToggle">显示全部图片</el-checkbox>
          <span class="view-tip" v-if="!showAllImages">当前：相册视图</span>
          <span class="view-tip" v-else>当前：图片视图</span>
        </div>
        <template v-if="showAllImages" #actions>
          <el-button v-if="selectedAlbum !== null" @click="backToAlbums">返回相册</el-button>
          <el-button
            v-if="selectedImageCount > 0"
            type="primary"
            :loading="downloading"
            @click="downloadSelectedAsZip"
          >
            批量下载（{{ selectedImageCount }}）
          </el-button>
          <el-button
            v-if="selectedAlbum !== null"
            :loading="downloading"
            @click="downloadCurrentAlbumAsZip"
          >
            下载当前相册
          </el-button>
        </template>
      </PageToolbar>

      <!-- 相册视图：相册筛选 + 搜索（前端预查找） -->
      <div v-if="!showAllImages" class="filters-row filters-album-search">
        <el-select
          v-model="albumQuickFilter"
          placeholder="相册筛选"
          class="filter-select"
          @change="handleAlbumFilterChange"
        >
          <el-option label="全部相册" value="" />
          <el-option label="有封面" value="has_cover" />
          <el-option label="无封面" value="no_cover" />
          <el-option label="有图片" value="not_empty" />
          <el-option label="空相册（0 张）" value="empty" />
        </el-select>
        <div class="search-wrap">
          <el-input
            v-model="albumSearchKeyword"
            placeholder="搜索相册名称、描述..."
            clearable
            @clear="handleAlbumFilterChange"
            @keyup.enter="handleAlbumFilterChange"
            class="search-input"
          >
            <template #prefix>
              <el-icon><Search /></el-icon>
            </template>
            <template #append>
              <el-button type="primary" @click="handleAlbumFilterChange">搜索</el-button>
            </template>
          </el-input>
        </div>
        <span class="filter-tip">显示 {{ filteredAlbums.length }} / {{ albums.length }}</span>
      </div>

      <div v-if="showAllImages" class="filters-row filters-album">
        <span class="filter-label">相册</span>
        <div class="filter-chips">
          <button
            type="button"
            class="chip"
            :class="{ active: selectedAlbum === null }"
            @click="handleAlbumChange(null)"
          >
            全部
          </button>
          <button
            v-for="album in albums"
            :key="album.id"
            type="button"
            class="chip"
            :class="{ active: selectedAlbum === album.id }"
            @click="handleAlbumChange(album.id)"
          >
            {{ album.name }}
          </button>
        </div>
      </div>

      <div v-if="showAllImages" class="filters-row filters-struct">
        <el-select
          v-model="selectedEnterpriseId"
          placeholder="企业"
          clearable
          filterable
          class="filter-select"
          @change="handleEnterpriseChange"
        >
          <el-option
            v-for="e in enterpriseOptions"
            :key="e.id"
            :label="e.name"
            :value="e.id"
          />
        </el-select>
        <el-select
          v-model="selectedMachineType"
          placeholder="业务类型"
          clearable
          filterable
          class="filter-select"
          @change="handleBusinessChange"
        >
          <el-option
            v-for="opt in filteredBusinessNames"
            :key="opt"
            :label="opt"
            :value="opt"
          />
        </el-select>
        <el-select
          v-model="selectedPlatform"
          placeholder="平台"
          clearable
          filterable
          class="filter-select"
          @change="handlePlatformFilterChange"
        >
          <el-option
            v-for="opt in filteredPlatformNames"
            :key="opt"
            :label="opt"
            :value="opt"
          />
        </el-select>
        <el-select
          v-model="selectedScene"
          placeholder="机型"
          clearable
          filterable
          class="filter-select"
          @change="handleStructChange"
        >
          <el-option
            v-for="opt in filteredThemeNames"
            :key="opt"
            :label="opt"
            :value="opt"
          />
        </el-select>
        <div class="search-wrap">
          <el-input
            v-model="searchKeyword"
            placeholder="搜索标题、描述、标签..."
            clearable
            @clear="handleSearch"
            @keyup.enter="handleSearch"
            class="search-input"
          >
            <template #prefix>
              <el-icon><Search /></el-icon>
            </template>
            <template #append>
              <el-button type="primary" @click="handleSearch">搜索</el-button>
            </template>
          </el-input>
        </div>
      </div>

      <!-- 标签快捷筛选 -->
      <div v-if="showAllImages && allTags.length" class="filters-row filters-tags">
        <span class="filter-label">标签</span>
        <div class="filter-chips">
          <button
            type="button"
            class="chip chip-tag"
            :class="{ active: !selectedTag }"
            @click="handleTagChange('')"
          >
            全部
          </button>
          <button
            v-for="tag in allTags"
            :key="tag"
            type="button"
            class="chip chip-tag"
            :class="{ active: selectedTag === tag }"
            @click="handleTagChange(tag)"
          >
            {{ tag }}
          </button>
        </div>
      </div>
      <el-alert v-if="filterOptionsError" title="部分筛选选项加载失败，可重试加载" type="warning" :closable="false" show-icon>
        <el-button link type="primary" @click="loadFilterOptions">重试筛选选项</el-button>
      </el-alert>
    </PageSection>

    <!-- 相册视图（默认） -->
    <section v-if="!showAllImages" class="gallery-list-container">
      <PageState v-if="albumsLoading" kind="loading" title="正在加载相册" />
      <PageState v-else-if="albumsError" kind="error" title="相册加载失败" description="请检查网络后重新加载。" action-label="重新加载相册" @action="loadAlbums" />
      <PageState v-else-if="!filteredAlbums.length" :title="albums.length ? '没有匹配的相册' : '暂无相册'" :action-label="albums.length ? '清空相册筛选' : '刷新相册'" @action="albums.length ? resetAlbumFilters() : loadAlbums()" />
      <div v-else class="album-grid">
        <article
          v-for="album in filteredAlbums"
          :key="album.id"
          class="album-card"
          @click="openAlbum(album)"
        >
          <div class="album-cover">
            <img
              v-if="album.cover_image_url"
              :src="album.cover_image_url"
              :alt="album.name"
              class="album-cover-img"
              loading="lazy"
              @error="onImageError"
            />
            <div v-else class="album-cover-placeholder">暂无封面</div>
            <div class="album-cover-overlay">
              <span class="album-name">{{ album.name }}</span>
              <div class="album-cover-actions">
                <span class="album-count">{{ album.image_count || 0 }} 张</span>
                <button
                  type="button"
                  class="album-download"
                  title="下载相册（ZIP）"
                  @click.stop="downloadAlbumAsZip(album)"
                >
                  下载
                </button>
              </div>
            </div>
          </div>
          <div class="album-body">
            <p v-if="album.description" class="album-desc">{{ album.description }}</p>
            <p v-else class="album-desc empty">点击进入相册浏览图片</p>
          </div>
        </article>
      </div>
    </section>

    <!-- 图片视图（全部图片/相册内图片） -->
    <section v-else class="gallery-list-container">
      <PageState v-if="loading" kind="loading" title="正在加载图片" />
      <PageState v-else-if="imagesError" kind="error" title="图片加载失败" description="请检查网络后重新加载。" action-label="重新加载图片" @action="loadImages" />
      <PageState v-else-if="!images.length" title="暂无图片" :action-label="selectedAlbum !== null ? '返回相册' : '清空图片筛选'" @action="selectedAlbum !== null ? backToAlbums() : resetAndLoadImages()" />
      <div v-else class="gallery-grid">
        <article
          v-for="(img, index) in images"
          :key="img.id"
          class="gallery-card"
          @click="openPreview(index)"
        >
          <div class="card-image">
            <button
              type="button"
              class="select-toggle"
              :class="{ checked: isSelected(img.id) }"
              title="选择"
              @click.stop="toggleSelect(img.id)"
            >
              <span v-if="isSelected(img.id)" class="check-mark">✓</span>
            </button>
            <button
              type="button"
              class="download-one"
              title="下载图片"
              @click.stop="downloadOne(img)"
            >
              下载
            </button>
            <img
              :src="img.thumbnail_url || img.image_url || img.video_url"
              :alt="img.title || '图片'"
              class="card-img"
              loading="lazy"
              @error="onImageError"
            />
            <span v-if="img.media_type === 'video'" class="card-badge video-type-badge">视频</span>
            <div v-if="img.album_name" class="card-badge">{{ img.album_name }}</div>
            <div class="card-overlay">
              <span class="overlay-title">{{ img.title || '未命名图片' }}</span>
            </div>
          </div>
          <div class="card-body">
            <h3 class="card-title">{{ img.title || '未命名图片' }}</h3>
            <p v-if="img.caption" class="card-caption">{{ img.caption }}</p>
            <div v-if="img.tags" class="card-tags">
              <span v-for="tag in splitTags(img.tags)" :key="tag" class="tag-dot">{{ tag }}</span>
            </div>
          </div>
        </article>
      </div>
    </section>

    <el-image-viewer
      v-if="showPreview"
      :url-list="previewImageList"
      :initial-index="previewIndex"
      @close="showPreview = false"
    />

    <PageDialog v-model="showVideoPreview" title="视频播放" width="800px" destroy-on-close>
      <video
        v-if="videoPreviewUrl"
        :src="videoPreviewUrl"
        controls
        style="width: 100%; max-height: 450px; background: #000"
      />
    </PageDialog>

    <footer v-if="showAllImages && !imagesError && total > 0" class="gallery-footer">
      <el-pagination
        :current-page="currentPage"
        :page-size="pageSize"
        :total="total"
        :page-sizes="[24, 48, 96]"
        layout="total, sizes, prev, pager, next, jumper"
        @size-change="handleSizeChange"
        @current-change="handlePageChange"
      />
    </footer>
  </PageShell>
</template>

<script lang="ts" setup>
import { ref, computed, onMounted, watch } from 'vue';
import { useRoute } from 'vue-router';
import { ElMessage } from 'element-plus';
import { Search } from '@element-plus/icons-vue';
import * as api from './api';
import JSZip from 'jszip';
import { saveAs } from 'file-saver';
import PageShell from '/@/components/page/PageShell.vue';
import PageSection from '/@/components/page/PageSection.vue';
import PageToolbar from '/@/components/page/PageToolbar.vue';
import PageState from '/@/components/page/PageState.vue';
import PageDialog from '/@/components/page/PageDialog.vue';

const albums = ref<any[]>([]);
const albumsLoading = ref(false);
const albumsError = ref(false);
const imagesError = ref(false);
const filterOptionsError = ref(false);
let imageRequest = 0;
const images = ref<any[]>([]);
const loading = ref(false);
const total = ref(0);
const currentPage = ref(1);
const pageSize = ref(24);
const selectedAlbum = ref<number | null>(null);
const selectedTag = ref<string>('');
const searchKeyword = ref('');
const selectedEnterpriseId = ref<number | null>(null);
const selectedMachineType = ref<string>('');
const selectedPlatform = ref<string>('');
const selectedScene = ref<string>('');
const showAllImages = ref(false); // 默认相册视图
const selectedImageIds = ref<number[]>([]);
const downloading = ref(false);

// 相册视图：前端预查找（不改后端接口）
const albumSearchKeyword = ref('');
const albumQuickFilter = ref<''
  | 'has_cover'
  | 'no_cover'
  | 'empty'
  | 'not_empty'>('');

const enterpriseList = ref<any[]>([]);
const machineTypeList = ref<any[]>([]);
const platformList = ref<any[]>([]);
const themeList = ref<any[]>([]);
const route = useRoute();

const enterpriseOptions = computed(() =>
  enterpriseList.value.filter((e) => e.status !== false)
);

/** 未选企业时：全部业务；选了企业：该企业下 + 未绑定企业的业务（兼容旧数据） */
const filteredBusinessNames = computed(() => {
  const rows = machineTypeList.value.filter((m) => m.status !== false);
  const entId = selectedEnterpriseId.value;
  if (entId == null) return rows.map((m) => m.name);
  return rows
    .filter((m) => m.enterprise == null || Number(m.enterprise) === Number(entId))
    .map((m) => m.name);
});

/** 未选业务时：全部平台；选了业务：该业务下 + 未绑定业务的平台 */
const filteredPlatformNames = computed(() => {
  const rows = platformList.value.filter((p) => p.status !== false);
  const bizName = selectedMachineType.value;
  if (!bizName) return rows.map((p) => p.name);
  const biz = machineTypeList.value.find((m) => m.name === bizName);
  const bid = biz?.id;
  if (bid == null) return rows.map((p) => p.name);
  return rows
    .filter((p) => p.business == null || Number(p.business) === Number(bid))
    .map((p) => p.name);
});

/** 未选平台时：全部机型；选了平台：该平台下 + 未绑定平台的机型 */
const filteredThemeNames = computed(() => {
  const rows = themeList.value.filter((t) => t.status !== false);
  const pfName = selectedPlatform.value;
  if (!pfName) return rows.map((t) => t.name);
  const pf = platformList.value.find((p) => p.name === pfName);
  const pid = pf?.id;
  if (pid == null) return rows.map((t) => t.name);
  return rows
    .filter((th) => th.parent_platform == null || Number(th.parent_platform) === Number(pid))
    .map((t) => t.name);
});

const showPreview = ref(false);
const previewIndex = ref(0);

const previewImageList = computed(() => {
  return images.value
    .filter((img) => img.media_type !== 'video')
    .map((img) => img.image_url || img.thumbnail_url)
    .filter((url) => !!url);
});

const currentAlbumName = computed(() => {
  if (selectedAlbum.value === null) return '';
  const a = albums.value.find((x) => x.id === selectedAlbum.value);
  return a?.name || '';
});

const selectedImageCount = computed(() => selectedImageIds.value.length);

const filteredAlbums = computed(() => {
  const kw = (albumSearchKeyword.value || '').trim().toLowerCase();
  const quick = albumQuickFilter.value;
  return (albums.value || []).filter((a) => {
    const name = String(a?.name ?? '');
    const desc = String(a?.description ?? '');
    const cover = !!a?.cover_image_url;
    const count = Number(a?.image_count ?? 0);

    if (kw) {
      const hay = `${name} ${desc}`.toLowerCase();
      if (!hay.includes(kw)) return false;
    }

    if (quick === 'has_cover' && !cover) return false;
    if (quick === 'no_cover' && cover) return false;
    if (quick === 'empty' && count !== 0) return false;
    if (quick === 'not_empty' && count <= 0) return false;
    return true;
  });
});

function isSelected(id: any) {
  const n = Number(id);
  return selectedImageIds.value.includes(n);
}

function toggleSelect(id: any) {
  const n = Number(id);
  const idx = selectedImageIds.value.indexOf(n);
  if (idx >= 0) selectedImageIds.value.splice(idx, 1);
  else selectedImageIds.value.push(n);
}

function clearSelection() {
  selectedImageIds.value = [];

}

function onImageError(e: Event) {
  const target = e.target as HTMLImageElement;
  if (target) target.style.display = 'none';
  
}

async function loadAlbums() {
  albumsLoading.value = true;
  albumsError.value = false;
  try {
    const res = await api.GetPublicAlbumList({ limit: 100 });
    albums.value = (res?.data ?? []) as any[];
  } catch {
    albumsError.value = true;
  } finally {
    albumsLoading.value = false;
  }
}

function normalizeList(res: any): any[] {
  const d = res?.data;
  if (Array.isArray(d)) return d;
  if (Array.isArray(d?.data)) return d.data;
  if (Array.isArray(res)) return res;
  return [];
}

async function loadFilterOptions() {
  filterOptionsError.value = false;
  try {
    const [entRes, mtRes, pfRes, thRes] = await Promise.all([
      api.GetEnterpriseList(),
      api.GetMachineTypeList(),
      api.GetPlatformList(),
      api.GetThemeList()
    ]);
    enterpriseList.value = normalizeList(entRes);
    machineTypeList.value = normalizeList(mtRes);
    platformList.value = normalizeList(pfRes);
    themeList.value = normalizeList(thRes);
  } catch {
    filterOptionsError.value = true;
  }
}

async function loadImages() {
  const requestId = ++imageRequest;
  loading.value = true;
  imagesError.value = false;
  clearSelection();
  try {
    const res = await api.GetPublicImageList({
      page: currentPage.value,
      limit: pageSize.value,
      album: selectedAlbum.value || undefined,
      search: searchKeyword.value || undefined,
      tags: selectedTag.value || undefined,
      machine_type: selectedMachineType.value || undefined,
      platform: selectedPlatform.value || undefined,
      theme: selectedScene.value || undefined,
      // 仅选了企业、未选业务/平台时：后端按该企业下属业务收紧结果；直接选平台时不传 enterprise（与现策略一致）
      enterprise:
        selectedEnterpriseId.value != null &&
        !selectedMachineType.value &&
        !selectedPlatform.value
          ? selectedEnterpriseId.value
          : undefined
    });
    if (requestId !== imageRequest) return;
    images.value = (res?.data ?? []) as any[];
    total.value = res?.total ?? 0;
    clearSelection();
  } catch {
    if (requestId !== imageRequest) return;
    imagesError.value = true;
    clearSelection();
    ElMessage.error('加载图片失败');
  } finally {
    if (requestId === imageRequest) loading.value = false;
  }
}

function handleAlbumChange(albumId: number | null) {
  selectedAlbum.value = albumId;
  currentPage.value = 1;
  loadImages();
}

function handleTagChange(tag: string) {
  selectedTag.value = tag;
  currentPage.value = 1;
  loadImages();
}

function handleStructChange() {
  currentPage.value = 1;
  loadImages();
}

function handleEnterpriseChange() {
  selectedMachineType.value = '';
  selectedPlatform.value = '';
  selectedScene.value = '';
  handleStructChange();
}

function handleBusinessChange() {
  selectedPlatform.value = '';
  selectedScene.value = '';
  handleStructChange();
}

function handlePlatformFilterChange() {
  selectedScene.value = '';
  handleStructChange();
}

const allTags = computed(() => {
  const set = new Set<string>();
  images.value.forEach((img) => {
    splitTags(img.tags || '').forEach((t) => set.add(t));
  });
  return Array.from(set).slice(0, 20);
});

function handleSearch() {
  currentPage.value = 1;
  loadImages();
}

function handleAlbumFilterChange() {
  // 纯前端过滤：无需请求后端
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function resetAlbumFilters() {
  albumSearchKeyword.value = '';
  albumQuickFilter.value = '';
}

function resetAndLoadImages() {
  resetImageFilters();
  loadImages();
}

function handlePageChange(page: number) {
  currentPage.value = page;
  loadImages();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function handleSizeChange(size: number) {
  pageSize.value = size;
  currentPage.value = 1;
  loadImages();
}

function splitTags(tags: string): string[] {
  return (tags || '')
    .split(/[，,]/)
    .map((t) => t.trim())
    .filter((t) => !!t);
}

const videoPreviewUrl = ref('');
const showVideoPreview = ref(false);

function openPreview(index: number) {
  const img = images.value[index];
  if (img?.media_type === 'video' && img.video_url) {
    videoPreviewUrl.value = img.video_url;
    showVideoPreview.value = true;
    return;
  }
  previewIndex.value = index;
  showPreview.value = true;
}

function resetImageFilters() {
  selectedTag.value = '';
  searchKeyword.value = '';
  selectedEnterpriseId.value = null;
  selectedMachineType.value = '';
  selectedPlatform.value = '';
  selectedScene.value = '';
  currentPage.value = 1;
  pageSize.value = 24;
}

function handleViewToggle() {
  // 切到图片视图：加载图片
  if (showAllImages.value) {
    resetImageFilters();
    selectedAlbum.value = null;
    images.value = [];
    total.value = 0;
    loadImages();
    return;
  }
  // 切回相册视图：清空图片相关状态
  backToAlbums();
}

function backToAlbums() {
  imageRequest++;
  loading.value = false;
  imagesError.value = false;
  showAllImages.value = false;
  selectedAlbum.value = null;
  images.value = [];
  total.value = 0;
  resetImageFilters();
  showPreview.value = false;
  clearSelection();
}

function openAlbum(album: any) {
  selectedAlbum.value = album?.id ?? null;
  showAllImages.value = true;
  resetImageFilters();
  loadImages();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function sanitizeFileName(name: string) {
  return (name || 'file').replace(/[\\\\/:*?\"<>|]/g, '_').trim();
}

function guessExtFromUrl(url: string) {
  try {
    const u = new URL(url, window.location.origin);
    const p = u.pathname || '';
    const m = p.match(/\\.([a-zA-Z0-9]+)$/);
    return (m?.[1] || 'jpg').toLowerCase();
  } catch {
    const m = (url || '').match(/\\.([a-zA-Z0-9]+)(\\?|#|$)/);
    return (m?.[1] || 'jpg').toLowerCase();
  }
}

async function fetchBlob(url: string) {
  const resp = await fetch(url, { credentials: 'include' });
  if (!resp.ok) throw new Error(`下载失败：${resp.status}`);
  return await resp.blob();
}

async function downloadOne(img: any) {
  const isVideo = img?.media_type === 'video';
  const url = isVideo ? (img?.video_url || img?.image_url) : (img?.image_url || img?.thumbnail_url || img?.video_url);
  if (!url) {
    ElMessage.warning('媒体地址为空');
    return;
  }
  try {
    downloading.value = true;
    const blob = await fetchBlob(url);
    let ext = guessExtFromUrl(url);
    // 视频文件强制用正确的扩展名
    if (img?.media_type === 'video' && !/^(mp4|webm|mov|avi|mkv|m4v)$/i.test(ext)) {
      ext = 'mp4';
    }
    const base = sanitizeFileName(img?.title || `image_${img?.id || ''}`) || 'image';
    saveAs(blob, `${base}.${ext}`);
  } catch {
    ElMessage.error('下载失败');
  } finally {
    downloading.value = false;
  }
}

async function downloadImagesAsZip(list: any[], zipName: string) {
  if (!list?.length) {
    ElMessage.warning('没有可下载的图片');
    return;
  }
  downloading.value = true;
  try {
    const zip = new JSZip();
    const folder = zip.folder(sanitizeFileName(zipName) || 'gallery')!;
    let ok = 0;
    for (const img of list) {
      const isVideo = img?.media_type === 'video';
  const url = isVideo ? (img?.video_url || img?.image_url) : (img?.image_url || img?.thumbnail_url || img?.video_url);
      if (!url) continue;
      try {
        const blob = await fetchBlob(url);
        let ext2 = guessExtFromUrl(url);
        if (img?.media_type === 'video' && !/^(mp4|webm|mov|avi|mkv|m4v)$/i.test(ext2)) {
          ext2 = 'mp4';
        }
        const base = sanitizeFileName(img?.title || `image_${img?.id || ''}`) || `image_${img?.id || ''}`;
        folder.file(`${base}.${ext2}`, blob);
        ok += 1;
      } catch {
        // 单张失败不阻断其余文件打包。
      }
    }
    if (!ok) {
      ElMessage.error('下载失败：未能获取任何图片文件');
      return;
    }
    const content = await zip.generateAsync({ type: 'blob' });
    saveAs(content, `${sanitizeFileName(zipName)}.zip`);
    ElMessage.success(`已打包下载 ${ok} 张图片`);
  } catch {
    ElMessage.error('批量下载失败');
  } finally {
    downloading.value = false;
  }
}

async function downloadSelectedAsZip() {
  const ids = new Set(selectedImageIds.value);
  const list = images.value.filter((x) => ids.has(Number(x.id)));
  const name = selectedAlbum.value ? `相册_${currentAlbumName.value || selectedAlbum.value}` : '图片批量下载';
  await downloadImagesAsZip(list, name);
}

async function downloadCurrentAlbumAsZip() {
  if (selectedAlbum.value === null) return;
  await downloadAlbumAsZip({ id: selectedAlbum.value, name: currentAlbumName.value || `album_${selectedAlbum.value}` });
}

async function downloadAlbumAsZip(album: any) {
  const albumId = album?.id;
  if (!albumId) return;
  try {
    downloading.value = true;
    const res = await api.GetAlbumImages(albumId);
    const list = (res?.data ?? []) as any[];
    downloading.value = false;
    await downloadImagesAsZip(list, `相册_${album?.name || albumId}`);
  } catch {
    downloading.value = false;
    ElMessage.error('获取相册图片失败');
  }
}

async function applyRouteTarget() {
  const albumId = Number(route.query.album_id);
  const imageId = Number(route.query.image_id);
  const querySearch = String(route.query.search || '').trim();
  if (Number.isFinite(albumId) && albumId > 0) {
    selectedAlbum.value = albumId;
    showAllImages.value = true;
    resetImageFilters();
    await loadImages();
    if (Number.isFinite(imageId) && imageId > 0) {
      const index = images.value.findIndex((item) => Number(item.id) === imageId);
      if (index >= 0) openPreview(index);
    }
    return;
  }
  if (querySearch) {
    showAllImages.value = true;
    resetImageFilters();
    searchKeyword.value = querySearch;
    await loadImages();
  }
}

onMounted(async () => {
  await loadAlbums();
  await applyRouteTarget();
  loadFilterOptions();
});

let searchTimer: any = null;
watch(searchKeyword, () => {
  if (searchTimer) clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    if (!searchKeyword.value) {
      handleSearch();
    }
  }, 500);
});
</script>

<style scoped lang="scss">
// 触达的页面与卡片主题统一跟随平台 tokens。
$accent: var(--dms-color-primary);
$accent-hover: var(--el-color-primary-dark-2);
$text: var(--dms-text-primary);
$text-muted: var(--dms-text-secondary);
$bg: var(--dms-page-bg);
$card-bg: var(--dms-card-bg);
$border: var(--dms-card-border);
$radius: var(--dms-radius-lg);
$radius-sm: var(--dms-radius-md);
$shadow: var(--dms-shadow-card);
$shadow-hover: var(--dms-shadow-card-hover);

.gallery-filters {
  max-width: 1200px;
  width: 100%;
  margin: 0 auto;
}

.filters-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;

  &:not(:first-child) {
    margin-top: 16px;
    padding-top: 16px;
    border-top: 1px solid $border;
  }
}

.filters-view {
  justify-content: space-between;

  .view-left {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }

  .view-right {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .view-tip {
    font-size: 12px;
    color: $text-muted;
  }
}

.filter-label {
  flex-shrink: 0;
  font-size: 13px;
  font-weight: 500;
  color: $text-muted;
  min-width: 48px;
}

.filter-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.chip {
  padding: 6px 14px;
  border-radius: 20px;
  border: 1px solid $border;
  background: #fff;
  font-size: 13px;
  color: $text;
  cursor: pointer;
  transition: all 0.2s ease;

  &:hover {
    border-color: $accent;
    color: $accent;
  }

  &.active {
    background: $accent;
    border-color: $accent;
    color: #fff;
  }
}

.chip-tag {
  padding: 4px 12px;
  font-size: 12px;
}

.filters-struct {
  .filter-select {
    width: 160px;
  }

  .search-wrap {
    flex: 1;
    min-width: 260px;
  }

  .search-input {
    max-width: 360px;
  }
}

.filters-album-search {
  .filter-select {
    width: 160px;
  }

  .search-wrap {
    flex: 1;
    min-width: 260px;
  }

  .search-input {
    max-width: 420px;
  }

  .filter-tip {
    font-size: 12px;
    color: $text-muted;
    flex-shrink: 0;
  }
}

.gallery-list-container {
  max-width: 1280px;
  width: 100%;
  margin: 0 auto;
  min-height: 360px;
}

.gallery-skeleton,
.gallery-empty {
  margin: 24px 0;
}

.gallery-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 24px;
}

.album-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 24px;
}

.album-card {
  background: $card-bg;
  border-radius: $radius;
  overflow: hidden;
  box-shadow: $shadow;
  border: 1px solid $border;
  cursor: pointer;
  transition: transform 0.25s ease, box-shadow 0.25s ease;

  &:hover {
    transform: translateY(-4px);
    box-shadow: $shadow-hover;
  }
}

.album-cover {
  position: relative;
  width: 100%;
  aspect-ratio: 16 / 9;
  background: #f1f5f9;
  overflow: hidden;

  .album-cover-img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
  }

  .album-cover-placeholder {
    width: 100%;
    height: 100%;
    display: flex;
    align-items: center;
    justify-content: center;
    color: $text-muted;
    font-size: 13px;
  }

  .album-cover-overlay {
    position: absolute;
    inset: 0;
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 10px;
    padding: 14px 16px;
    background: linear-gradient(to top, rgba(0, 0, 0, 0.62) 0%, rgba(0, 0, 0, 0) 60%);
  }

  .album-name {
    color: #fff;
    font-size: 15px;
    font-weight: 600;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .album-cover-actions {
    display: inline-flex;
    align-items: center;
    gap: 10px;
    flex-shrink: 0;
  }

  .album-count {
    color: #fff;
    font-size: 12px;
    padding: 2px 10px;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.18);
    border: 1px solid rgba(255, 255, 255, 0.2);
    flex-shrink: 0;
  }

  .album-download {
    border: 1px solid rgba(255, 255, 255, 0.25);
    background: rgba(255, 255, 255, 0.14);
    color: #fff;
    font-size: 12px;
    padding: 2px 10px;
    border-radius: 999px;
    cursor: pointer;
    transition: all 0.15s ease;

    &:hover {
      background: rgba(255, 255, 255, 0.22);
      transform: translateY(-1px);
    }
  }
}

.album-body {
  padding: 14px 16px 16px;

  .album-desc {
    margin: 0;
    font-size: 13px;
    color: $text-muted;
    line-height: 1.6;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;

    &.empty {
      color: #94a3b8;
    }
  }
}

.gallery-card {
  background: $card-bg;
  border-radius: $radius;
  overflow: hidden;
  box-shadow: $shadow;
  border: 1px solid $border;
  transition: transform 0.25s ease, box-shadow 0.25s ease;
  cursor: pointer;

  &:hover {
    transform: translateY(-4px);
    box-shadow: $shadow-hover;

    .card-overlay {
      opacity: 1;
    }
  }

  .card-image {
    position: relative;
    width: 100%;
    aspect-ratio: 4 / 3;
    overflow: hidden;
    background: #f1f5f9;

    .select-toggle {
      position: absolute;
      left: 10px;
      top: 10px;
      width: 28px;
      height: 28px;
      border-radius: 10px;
      border: 1px solid rgba(0, 0, 0, 0.14);
      background: rgba(255, 255, 255, 0.92);
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      transition: all 0.15s ease;
      z-index: 3;

      &:hover {
        border-color: $accent;
      }

      &.checked {
        background: $accent;
        border-color: $accent;
        color: #fff;
      }

      .check-mark {
        font-size: 14px;
        font-weight: 800;
        line-height: 1;
      }
    }

    .download-one {
      position: absolute;
      right: 10px;
      top: 10px;
      padding: 4px 10px;
      border-radius: 999px;
      border: 1px solid rgba(0, 0, 0, 0.14);
      background: rgba(255, 255, 255, 0.92);
      font-size: 12px;
      cursor: pointer;
      z-index: 3;
      transition: all 0.15s ease;

      &:hover {
        border-color: $accent;
        color: $accent;
      }
    }

    .card-img {
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }

    .card-badge {
      position: absolute;
      left: 45px;  /* 增加左边距，使card-badge与select-toggle分离 */
      top: 12px;
      background: rgba(0, 0, 0, 0.65);
      color: #fff;
      padding: 4px 10px;
      border-radius: 6px;
      font-size: 12px;
      font-weight: 500;
    }

    .card-overlay {
      position: absolute;
      inset: 0;
      background: linear-gradient(to top, rgba(0, 0, 0, 0.6) 0%, transparent 50%);
      display: flex;
      align-items: flex-end;
      padding: 16px;
      opacity: 0;
      transition: opacity 0.25s ease;
    }

    .overlay-title {
      color: #fff;
      font-size: 14px;
      font-weight: 500;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
  }

  .card-body {
    padding: 16px;

    .card-title {
      font-size: 15px;
      font-weight: 600;
      color: $text;
      margin: 0 0 6px 0;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .card-caption {
      font-size: 13px;
      color: $text-muted;
      line-height: 1.5;
      margin: 0 0 10px 0;
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }

    .card-tags {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;

      .tag-dot {
        font-size: 12px;
        color: $text-muted;
        padding: 2px 8px;
        background: #f1f5f9;
        border-radius: 4px;
      }
    }
  }
}

.gallery-footer {
  max-width: 1280px;
  margin: 28px auto 0;
  padding: 20px;
  background: $card-bg;
  border-radius: $radius;
  box-shadow: $shadow;
  border: 1px solid $border;
  display: flex;
  justify-content: center;
}

@media (max-width: 768px) {
  .gallery-filters {
    padding: var(--dms-space-4);
  }

  .filters-row {
    flex-direction: column;
    align-items: stretch;
  }

  .filter-select {
    width: 100% !important;
  }

  .search-wrap {
    min-width: 0 !important;
  }

  .search-input {
    max-width: none !important;
  }

  .gallery-grid {
    grid-template-columns: 1fr;
    gap: 16px;
  }

  .album-grid {
    grid-template-columns: 1fr;
    gap: 16px;
  }
}
</style>
