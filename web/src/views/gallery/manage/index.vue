<template>
  <div class="gallery-manage-page">
    <header class="manage-header">
      <div class="manage-header-top">
        <h1 class="manage-title">图库管理</h1>
        <div v-if="storageConfig.can_manage" class="storage-switch-wrap">
          <span class="storage-switch-label">图库数据源</span>
          <el-radio-group
            v-model="storageConfig.storage_engine"
            size="small"
            :disabled="storageSaving"
            @change="onStorageEngineChange"
          >
            <el-radio-button value="local">本地图库</el-radio-button>
            <el-radio-button value="minio">MinIO</el-radio-button>
          </el-radio-group>
          <template v-if="storageConfig.storage_engine === 'local'">
            <el-select
              v-model="storageConfig.local_root_path"
              class="storage-root-select"
              size="small"
              filterable
              allow-create
              default-first-option
              placeholder="本地存储目录"
              @change="saveStorageConfig"
            >
              <el-option
                v-for="opt in storageRootOptions"
                :key="opt.value"
                :label="opt.label"
                :value="opt.value"
              />
            </el-select>
            <el-button size="small" link type="primary" @click="resetLocalRootDefault">恢复默认</el-button>
          </template>
          <el-button
            v-if="storageConfig.storage_engine === 'minio'"
            type="primary"
            link
            size="small"
            :loading="storageSaving"
            @click="saveStorageConfig"
          >
            应用
          </el-button>
        </div>
      </div>
      <p class="manage-desc">
        管理相册与图片；字典按 企业 → 业务 → 平台 → 机型 维护。
        <template v-if="storageConfig.storage_engine">
          当前数据源：<strong>{{ storageEngineLabel }}</strong>
          <span v-if="storageConfig.storage_engine === 'local'">
            — 磁盘路径 <code>{{ storageConfig.local_root_display || storageConfig.default_local_root_display }}</code>
            （上传落盘 <code>original/</code>、<code>thumb/</code>，库中路径 <code>gallery/original/…</code>，访问
            <code>/media/gallery/…</code>）
          </span>
          <span v-else-if="storageConfig.storage_engine === 'minio' && storageConfig.minio_bucket">
            （桶 {{ storageConfig.minio_bucket }}）
          </span>
        </template>
      </p>
    </header>

    <el-tabs v-model="activeTab" class="manage-tabs">
      <el-tab-pane label="相册与图片" name="gallery">
        <div class="manage-layout">
          <!-- 相册列表 -->
          <aside class="album-sidebar">
            <div class="sidebar-card">
              <div class="sidebar-header">
                <span class="sidebar-title">相册列表</span>
                <div class="sidebar-actions">
                  <el-button link type="primary" size="small" @click="goPublicGallery">查看图库</el-button>
                  <el-button type="primary" size="small" @click="openAlbumDialog()">新建相册</el-button>
                </div>
              </div>
              <nav class="album-nav">
                <div v-if="!albums.length" class="album-nav-empty">暂无相册，请点击「新建相册」</div>
                <button
                  v-for="album in albums"
                  :key="album.id"
                  type="button"
                  class="album-nav-item"
                  :class="{ active: selectedAlbumId === album.id }"
                  @click="handleAlbumSelect(String(album.id))"
                >
                  <span class="album-nav-name">{{ album.name }}</span>
                  <span class="album-nav-count">{{ album.image_count || 0 }}</span>
                  <span v-if="!album.is_public" class="album-nav-private">私有</span>
                  <el-dropdown trigger="click" @click.stop>
                    <span class="album-nav-more" @click.stop>⋯</span>
                    <template #dropdown>
                      <el-dropdown-menu>
                        <el-dropdown-item @click.stop="openAlbumDialog(album)">编辑</el-dropdown-item>
                        <el-dropdown-item divided @click.stop="confirmDeleteAlbum(album)">删除</el-dropdown-item>
                      </el-dropdown-menu>
                    </template>
                  </el-dropdown>
                </button>
              </nav>
            </div>
          </aside>

          <!-- 图片管理 -->
          <main class="image-main">
            <div class="main-card">
              <div class="main-header">
                <div class="main-title-wrap">
                  <span class="main-title">图片管理</span>
                  <span v-if="currentAlbumName" class="main-subtitle">{{ currentAlbumName }}</span>
                </div>
                <div class="main-toolbar">
                  <el-button
                    v-if="images.length"
                    :type="isAllSelected ? 'warning' : 'info'"
                    plain
                    @click="toggleSelectAll"
                  >
                    <el-icon style="margin-right: 4px">
                      <component :is="isAllSelected ? 'RemoveFilled' : 'CircleCheckFilled'" />
                    </el-icon>
                    {{ isAllSelected ? '取消全选' : '全选' }}
                  </el-button>
                  <el-button
                    v-if="selectedCount > 0"
                    type="success"
                    plain
                    @click="openBulkDialog()"
                  >
                    批量编辑（{{ selectedCount }}）
                  </el-button>
                  <el-button
                    v-if="selectedCount > 0"
                    type="primary"
                    plain
                    @click="openBindDialog('bulk')"
                  >
                    批量绑定版本
                  </el-button>
                  <el-button
                    v-if="selectedCount > 0"
                    type="warning"
                    plain
                    @click="openBulkMoveDialog()"
                  >
                    批量移动
                  </el-button>
                  <el-button
                    v-if="selectedCount > 0"
                    type="danger"
                    plain
                    @click="confirmBulkDelete()"
                  >
                    批量删除
                  </el-button>
                  <el-select
                    v-model="uploadEnterpriseId"
                    placeholder="企业"
                    clearable
                    filterable
                    size="default"
                    class="toolbar-select"
                    @change="onUploadEnterpriseChange"
                  >
                    <el-option
                      v-for="e in enterpriseOptions"
                      :key="e.id"
                      :label="e.name"
                      :value="e.id"
                    />
                  </el-select>
                  <el-select
                    v-model="uploadMachineType"
                    placeholder="业务"
                    clearable
                    filterable
                    size="default"
                    class="toolbar-select"
                    @change="onUploadMachineChange"
                  >
                    <el-option
                      v-for="opt in toolbarMachineTypeOptions"
                      :key="opt"
                      :label="opt"
                      :value="opt"
                    />
                  </el-select>
                  <el-select
                    v-model="uploadPlatform"
                    placeholder="平台"
                    clearable
                    filterable
                    size="default"
                    class="toolbar-select"
                    @change="onUploadPlatformChange"
                  >
                    <el-option
                      v-for="opt in toolbarPlatformOptions"
                      :key="opt"
                      :label="opt"
                      :value="opt"
                    />
                  </el-select>
                  <el-select
                    v-model="uploadTheme"
                    placeholder="机型"
                    clearable
                    filterable
                    size="default"
                    class="toolbar-select"
                  >
                    <el-option
                      v-for="opt in toolbarThemeOptions"
                      :key="opt"
                      :label="opt"
                      :value="opt"
                    />
                  </el-select>
                  <el-input
                    v-model="searchKeyword"
                    placeholder="搜索标题、描述、标签..."
                    size="default"
                    clearable
                    @clear="handleSearch"
                    @keyup.enter="handleSearch"
                    class="toolbar-search"
                  >
                    <template #prefix>
                      <el-icon><Search /></el-icon>
                    </template>
                  </el-input>
                  <el-upload
                    v-if="selectedAlbumId"
                    :multiple="true"
                    :show-file-list="false"
                    :http-request="handleUploadRequest"
                    accept="image/*,image/tiff,.tif,.tiff,video/*"
                  >
                    <el-button type="primary">上传图片/视频（含 TIFF）</el-button>
                  </el-upload>
                  <el-button v-else type="primary" disabled>请先选择相册</el-button>
                </div>
              </div>

              <el-skeleton v-if="loadingImages" :rows="6" animated />
              <el-empty v-else-if="!images.length" description="暂无图片或视频" class="main-empty" />
              <div v-else class="image-grid">
                <div v-for="img in images" :key="img.id" class="image-item">
                  <div class="image-item-thumb">
                    <button
                      type="button"
                      class="select-toggle"
                      :class="{ checked: isSelected(img.id) }"
                      title="选择"
                      @click.stop="toggleSelect(img.id)"
                    >
                      <span v-if="isSelected(img.id)" class="check-mark">✓</span>
                    </button>
                    <template v-if="img.media_type === 'video'">
                      <div class="video-thumb-wrap" @click.stop="openVideoPreview(img)">
                        <img
                          v-if="img.thumbnail_url"
                          :src="img.thumbnail_url"
                          class="video-poster"
                          alt=""
                        />
                        <div v-else class="image-error video-fallback"><el-icon><VideoCamera /></el-icon></div>
                        <span class="video-play-badge">▶</span>
                      </div>
                    </template>
                    <el-image
                      v-else
                      :src="img.thumbnail_url || img.image_url"
                      fit="cover"
                      lazy
                      :preview-src-list="previewImageList"
                      :initial-index="getImageIndex(img)"
                    >
                      <template #error>
                        <div class="image-error">
                          <el-icon><Picture /></el-icon>
                        </div>
                      </template>
                    </el-image>
                    <span v-if="img.media_type === 'video'" class="type-badge video-badge">视频</span>
                    <span v-if="img.is_cover" class="cover-badge">封面</span>
                  </div>
                  <div class="image-item-body">
                    <div class="image-item-title">{{ img.title || (img.media_type === 'video' ? '未命名视频' : '未命名图片') }}</div>
                    <div v-if="img.machine_type || img.platform || img.scene" class="image-item-meta">
                      <el-tag v-if="img.machine_type" size="small" effect="plain">{{ img.machine_type }}</el-tag>
                      <el-tag v-if="img.platform" size="small" effect="plain" type="info">{{ img.platform }}</el-tag>
                      <span v-if="img.scene" class="scene-text">{{ img.scene }}</span>
                    </div>
                    <div v-if="img.tags" class="image-item-tags">
                      <span v-for="tag in splitTags(img.tags)" :key="tag" class="mini-tag">{{ tag }}</span>
                    </div>
                    <div class="image-item-actions">
                      <el-button
                        v-if="img.media_type === 'video'"
                        text
                        size="small"
                        type="primary"
                        @click="openFrameExtractor(img)"
                      >
                        抽帧
                      </el-button>
                      <el-button text size="small" @click="setAsCover(img)">封面</el-button>
                      <el-button text size="small" @click="openImageDialog(img)">编辑</el-button>
                      <el-button text size="small" @click="downloadFile(img)">下载</el-button>
                      <el-button text type="danger" size="small" @click="confirmDeleteImage(img)">删除</el-button>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </main>
        </div>
      </el-tab-pane>


      <el-tab-pane label="企业管理" name="enterprise">
        <div class="dict-card">
          <div class="dict-header">
            <span class="dict-title">企业</span>
            <el-button type="primary" @click="openEnterpriseDialog()">新增企业</el-button>
            <el-button v-if="entSelected.length" type="success" size="small" @click="batchToggleEnt(true)">批量启用</el-button>
            <el-button v-if="entSelected.length" type="warning" size="small" @click="batchToggleEnt(false)">批量停用</el-button>
            <el-button v-if="entSelected.length" type="danger" size="small" @click="batchDeleteEnt">批量删除</el-button>
          </div>
          <el-table :data="enterpriseList" stripe class="dict-table" @selection-change="onEntSelect">
            <el-table-column type="selection" width="48" />
            <el-table-column prop="name" label="企业名称" />
            <el-table-column prop="sort" label="排序" width="80" />
            <el-table-column prop="status" label="启用" width="80">
              <template #default="{ row }">
                <el-tag :type="row.status ? 'success' : 'info'">{{ row.status ? '是' : '否' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="140" fixed="right">
              <template #default="{ row }">
                <el-button text size="small" @click="openEnterpriseDialog(row)">编辑</el-button>
                <el-button text type="danger" size="small" @click="confirmDeleteEnterprise(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </el-tab-pane>

      <el-tab-pane label="业务管理" name="machineType">
        <div class="dict-card">
          <div class="dict-header">
            <span class="dict-title">业务类型</span>
            <el-button type="primary" @click="openMachineTypeDialog()">新增业务</el-button>
            <el-button v-if="mtSelected.length" type="success" size="small" @click="batchToggleMT(true)">批量启用</el-button>
            <el-button v-if="mtSelected.length" type="warning" size="small" @click="batchToggleMT(false)">批量停用</el-button>
            <el-button v-if="mtSelected.length" type="danger" size="small" @click="batchDeleteMT">批量删除</el-button>
          </div>
          <el-table :data="machineTypeList" stripe class="dict-table" @selection-change="onMTSelect">
            <el-table-column type="selection" width="48" />
            <el-table-column prop="name" label="业务类型" />
            <el-table-column label="所属企业" min-width="120">
              <template #default="{ row }">
                {{ enterpriseNameById(row.enterprise) }}
              </template>
            </el-table-column>
            <el-table-column prop="sort" label="排序" width="80" />
            <el-table-column prop="status" label="启用" width="80">
              <template #default="{ row }">
                <el-tag :type="row.status ? 'success' : 'info'">{{ row.status ? '是' : '否' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="140" fixed="right">
              <template #default="{ row }">
                <el-button text size="small" @click="openMachineTypeDialog(row)">编辑</el-button>
                <el-button text type="danger" size="small" @click="confirmDeleteMachineType(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </el-tab-pane>

      <el-tab-pane label="平台管理" name="platform">
        <div class="dict-card">
          <div class="dict-header">
            <span class="dict-title">平台</span>
            <el-button type="primary" @click="openPlatformDialog()">新增平台</el-button>
            <el-button v-if="pfSelected.length" type="success" size="small" @click="batchTogglePF(true)">批量启用</el-button>
            <el-button v-if="pfSelected.length" type="warning" size="small" @click="batchTogglePF(false)">批量停用</el-button>
            <el-button v-if="pfSelected.length" type="danger" size="small" @click="batchDeletePF">批量删除</el-button>
          </div>
          <el-table :data="platformList" stripe class="dict-table" @selection-change="onPFSelect">
            <el-table-column type="selection" width="48" />
            <el-table-column prop="name" label="平台名称" />
            <el-table-column label="所属业务" min-width="120">
              <template #default="{ row }">
                {{ businessNameById(row.business) }}
              </template>
            </el-table-column>
            <el-table-column prop="sort" label="排序" width="80" />
            <el-table-column prop="status" label="启用" width="80">
              <template #default="{ row }">
                <el-tag :type="row.status ? 'success' : 'info'">{{ row.status ? '是' : '否' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="140" fixed="right">
              <template #default="{ row }">
                <el-button text size="small" @click="openPlatformDialog(row)">编辑</el-button>
                <el-button text type="danger" size="small" @click="confirmDeletePlatform(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </el-tab-pane>

      <el-tab-pane label="机型管理" name="theme">
        <div class="dict-card">
          <div class="dict-header">
            <span class="dict-title">机型（对应图片「场景/主题」字段）</span>
            <el-button type="primary" @click="openThemeDialog()">新增机型</el-button>
            <el-button v-if="thSelected.length" type="success" size="small" @click="batchToggleTH(true)">批量启用</el-button>
            <el-button v-if="thSelected.length" type="warning" size="small" @click="batchToggleTH(false)">批量停用</el-button>
            <el-button v-if="thSelected.length" type="danger" size="small" @click="batchDeleteTH">批量删除</el-button>
          </div>
          <el-table :data="themeList" stripe class="dict-table" @selection-change="onTHSelect">
            <el-table-column type="selection" width="48" />
            <el-table-column prop="name" label="机型名称" />
            <el-table-column label="所属平台" min-width="120">
              <template #default="{ row }">
                {{ platformNameById(row.parent_platform) }}
              </template>
            </el-table-column>
            <el-table-column prop="sort" label="排序" width="80" />
            <el-table-column prop="status" label="启用" width="80">
              <template #default="{ row }">
                <el-tag :type="row.status ? 'success' : 'info'">{{ row.status ? '是' : '否' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="140" fixed="right">
              <template #default="{ row }">
                <el-button text size="small" @click="openThemeDialog(row)">编辑</el-button>
                <el-button text type="danger" size="small" @click="confirmDeleteTheme(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </el-tab-pane>
      
      <el-tab-pane label="产品管理" name="product" lazy>
        <ProductCrud />
      </el-tab-pane>

      <el-tab-pane label="产品版本" name="productVersion" lazy>
        <VersionCrud />
      </el-tab-pane>

      <el-tab-pane label="视图类型" name="productViewType" lazy>
        <ViewTypeCrud />
      </el-tab-pane>

      <el-tab-pane label="绑定记录" name="productAsset" lazy>
        <BindingCrud />
      </el-tab-pane>

      <el-tab-pane label="数据质量" name="dataQuality" lazy>
        <div class="quality-panel">
          <div class="quality-header">
            <div>
              <div class="quality-title">图库数据质量</div>
              <div class="quality-desc">只读检查历史分类、封面关系、产品版本和绑定记录，不会自动修改数据。</div>
            </div>
            <el-button type="primary" plain :loading="dataQualityLoading" @click="loadDataQuality">重新检查</el-button>
          </div>

          <el-skeleton v-if="dataQualityLoading && !dataQuality" :rows="5" animated />
          <template v-else-if="dataQuality">
            <el-alert
              :type="dataQuality.summary?.healthy ? 'success' : (dataQuality.summary?.error_count ? 'error' : 'warning')"
              :title="dataQuality.summary?.healthy ? '当前未发现数据质量问题' : `发现 ${dataQuality.summary?.issue_types || 0} 类问题，请按影响范围逐项迁移或修复。`"
              show-icon
              :closable="false"
              style="margin-bottom: 16px"
            />
            <div class="quality-metrics">
              <div v-for="metric in qualityMetricCards" :key="metric.label" class="quality-metric-card">
                <span>{{ metric.label }}</span>
                <strong>{{ metric.value }}</strong>
              </div>
            </div>
            <el-table v-if="qualityIssues.length" :data="qualityIssues" stripe class="quality-table">
              <el-table-column label="级别" width="90">
                <template #default="{ row }">
                  <el-tag :type="row.level === 'error' ? 'danger' : 'warning'">
                    {{ row.level === 'error' ? '错误' : '提醒' }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column prop="title" label="问题" min-width="260" />
              <el-table-column prop="count" label="数量" width="90" align="center" />
              <el-table-column label="处理建议" min-width="300">
                <template #default="{ row }">
                  <div>{{ row.action || '请结合详情处理' }}</div>
                  <div v-if="row.items?.length" class="quality-samples">示例：{{ formatQualitySamples(row) }}</div>
                </template>
              </el-table-column>
              <el-table-column label="详情" width="90" fixed="right">
                <template #default="{ row }">
                  <el-button link type="primary" @click="openQualityIssue(row)">查看</el-button>
                </template>
              </el-table-column>
            </el-table>
            <el-empty v-else description="暂无质量问题" />
          </template>
          <el-empty v-else description="点击重新检查获取数据质量报告" />
        </div>
      </el-tab-pane>

    </el-tabs>

    <el-drawer v-model="qualityDetailVisible" title="数据质量详情" size="min(640px, 94vw)">
      <template v-if="selectedQualityIssue">
        <div class="quality-detail-summary">
          <div class="quality-detail-title">{{ selectedQualityIssue.title }}</div>
          <el-tag :type="selectedQualityIssue.level === 'error' ? 'danger' : 'warning'">
            {{ selectedQualityIssue.level === 'error' ? '错误' : '提醒' }} · {{ selectedQualityIssue.count }} 条
          </el-tag>
        </div>
        <div class="quality-detail-action">处理建议：{{ selectedQualityIssue.action || '请结合业务页面处理' }}</div>
        <el-table :data="selectedQualityIssue.items || []" size="small" stripe class="quality-detail-table">
          <el-table-column label="对象" min-width="180">
            <template #default="{ row }">
              {{ row.value || row.name || row.title || row.id || '-' }}
            </template>
          </el-table-column>
          <el-table-column label="数量" width="80" align="center">
            <template #default="{ row }">{{ row.count || '-' }}</template>
          </el-table-column>
          <el-table-column label="说明" min-width="180">
            <template #default="{ row }">{{ row.reason || row.error || (row.images ? '包含图片引用' : '-') }}</template>
          </el-table-column>
        </el-table>

        <div v-if="isQualityRepairableIssue(selectedQualityIssue)" class="quality-repair-box">
          <div class="quality-repair-title">封面关系修复</div>
          <div class="quality-repair-desc">
            系统会优先保留相册当前有效封面，否则选择已有封面标记的第一张图片；最多一次处理 20 个相册。
          </div>
          <el-button type="primary" plain :loading="qualityRepairLoading" @click="previewQualityRepair">
            生成修复预览
          </el-button>
          <template v-if="qualityRepairPreview">
            <el-alert
              type="warning"
              :closable="false"
              show-icon
              title="这是预览结果，确认后才会写入图库数据。"
              class="quality-repair-alert"
            />
            <div v-for="change in qualityRepairPreview.changes || []" :key="change.before.id" class="quality-change-row">
              <span>{{ change.before.name }}</span>
              <span>{{ change.before.cover_image_id || '无' }} → {{ change.after.cover_image_id || '无' }}</span>
            </div>
            <el-button type="warning" :loading="qualityRepairLoading" @click="executeQualityRepair">
              确认修复 {{ qualityRepairPreview.changes?.length || 0 }} 个相册
            </el-button>
          </template>
        </div>
      </template>
    </el-drawer>
    

    <!-- 图片编辑弹窗 -->
    <el-dialog
      v-model="imageDialogVisible"
      title="编辑图片信息"
      width="520px"
    >
      <el-form
        ref="imageFormRef"
        :model="imageForm"
        label-width="90px"
      >
        <el-form-item label="标题">
          <el-input v-model="imageForm.title" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="imageForm.caption" type="textarea" :rows="3" />
        </el-form-item>
        <el-form-item label="标签">
          <el-input v-model="imageForm.tags" placeholder="逗号分隔，例如：展会,田间,细节" />
        </el-form-item>
        <el-form-item label="业务类型">
          <el-select v-model="imageForm.machine_type" clearable filterable @change="onImageMachineTypeChange">
            <el-option v-for="opt in imageMachineTypeOptions" :key="opt" :label="opt" :value="opt" />
          </el-select>
        </el-form-item>
        <el-form-item label="平台">
          <el-select v-model="imageForm.platform" clearable filterable @change="onImagePlatformChange">
            <el-option v-for="opt in imagePlatformOptions" :key="opt" :label="opt" :value="opt" />
          </el-select>
        </el-form-item>
        <el-form-item label="机型">
          <el-select v-model="imageForm.scene" clearable filterable placeholder="选择机型">
            <el-option v-for="opt in imageThemeOptions" :key="opt" :label="opt" :value="opt" />
          </el-select>
        </el-form-item>

        <el-divider content-position="left">绑定到产品版本（可选）</el-divider>
        <el-form-item label="产品">
          <el-select
            v-model="imageBindForm.product"
            filterable
            clearable
            placeholder="选择产品（可选）"
            class="full-width"
            @change="onImageBindProductChange"
          >
            <el-option v-for="p in productOptions" :key="p.id" :label="p.name" :value="p.id" />
          </el-select>
          <el-button link type="primary" style="margin-left: 8px" @click="goProduct">管理产品</el-button>
        </el-form-item>
        <el-form-item label="产品版本">
          <el-select
            v-model="imageBindForm.version"
            filterable
            clearable
            placeholder="选择版本（可选）"
            class="full-width"
          >
            <el-option
              v-for="v in imageBindVersionOptions"
              :key="v.id"
              :label="formatVersionLabel(v)"
              :value="v.id"
            />
          </el-select>
          <el-button link type="primary" style="margin-left: 8px" @click="goProductVersion">管理版本</el-button>
        </el-form-item>
        <el-form-item label="视图类型">
          <el-select
            v-model="imageBindForm.view_type"
            filterable
            clearable
            placeholder="可选：正视/侧视/细节/场景..."
            class="full-width"
          >
            <el-option v-for="t in viewTypeOptions" :key="t.id" :label="t.name" :value="t.id" />
          </el-select>
          <el-button link type="primary" style="margin-left: 8px" @click="goProductViewType">管理视图类型</el-button>
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="imageBindForm.sort" :min="1" />
        </el-form-item>
        <el-form-item label="设为主图">
          <el-switch v-model="imageBindForm.is_main" />
        </el-form-item>
      </el-form>
      <template #footer>
        <span class="dialog-footer">
          <el-button @click="imageDialogVisible = false">取 消</el-button>
          <el-button
            type="primary"
            plain
            :disabled="!editingImageId"
            :loading="bindingSingleInEdit"
            @click="submitBindSingleInEdit"
          >
            绑定版本
          </el-button>
          <el-button type="primary" :loading="savingImage" @click="submitImageForm">保 存</el-button>
        </span>
      </template>
    </el-dialog>

    <!-- 相册表单弹窗 -->
    <el-dialog
      v-model="albumDialogVisible"
      :title="editingAlbum?.id ? '编辑相册' : '新建相册'"
      width="480px"
    >
      <el-form
        ref="albumFormRef"
        :model="albumForm"
        :rules="albumRules"
        label-width="90px"
      >
        <el-form-item label="相册名称" prop="name">
          <el-input v-model="albumForm.name" />
        </el-form-item>
        <el-form-item label="相册编码" prop="slug">
          <el-input v-model="albumForm.slug" />
        </el-form-item>
        <el-form-item label="是否公开" prop="is_public">
          <el-switch v-model="albumForm.is_public" />
        </el-form-item>
        <el-form-item label="排序" prop="sort">
          <el-input-number v-model="albumForm.sort" :min="1" />
        </el-form-item>
        <el-form-item label="状态" prop="status">
          <el-switch v-model="albumForm.status" />
        </el-form-item>
        <el-form-item label="描述" prop="description">
          <el-input v-model="albumForm.description" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>
      <template #footer>
        <span class="dialog-footer">
          <el-button @click="albumDialogVisible = false">取 消</el-button>
          <el-button type="primary" @click="submitAlbumForm">确 定</el-button>
        </span>
      </template>
    </el-dialog>

    <!-- 企业表单弹窗 -->
    <el-dialog
      v-model="enterpriseDialogVisible"
      :title="editingEnterprise?.id ? '编辑企业' : '新增企业'"
      width="400px"
    >
      <el-form ref="enterpriseFormRef" :model="enterpriseForm" label-width="80px">
        <el-form-item label="企业名称" required>
          <el-input v-model="enterpriseForm.name" placeholder="如：雷沃、对标企业A" />
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="enterpriseForm.sort" :min="1" />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="enterpriseForm.status" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="enterpriseDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submitEnterpriseForm">确定</el-button>
      </template>
    </el-dialog>

    <!-- 业务表单弹窗 -->
    <el-dialog
      v-model="machineTypeDialogVisible"
      :title="editingMachineType?.id ? '编辑业务' : '新增业务'"
      width="440px"
    >
      <el-form ref="machineTypeFormRef" :model="machineTypeForm" label-width="96px">
        <el-form-item label="业务名称" required>
          <el-input v-model="machineTypeForm.name" placeholder="如：收获机械、拖拉机" />
        </el-form-item>
        <el-form-item label="所属企业">
          <el-select
            v-model="machineTypeForm.enterprise"
            clearable
            filterable
            placeholder="不选表示不限定企业"
            class="full-width"
          >
            <el-option
              v-for="e in enterpriseOptions"
              :key="e.id"
              :label="e.name"
              :value="e.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="machineTypeForm.sort" :min="1" />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="machineTypeForm.status" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="machineTypeDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submitMachineTypeForm">确定</el-button>
      </template>
    </el-dialog>

    <!-- 平台表单弹窗 -->
    <el-dialog
      v-model="platformDialogVisible"
      :title="editingPlatform?.id ? '编辑平台' : '新增平台'"
      width="400px"
    >
      <el-form ref="platformFormRef" :model="platformForm" label-width="96px">
        <el-form-item label="平台名称" required>
          <el-input v-model="platformForm.name" placeholder="  " />
        </el-form-item>
        <el-form-item label="所属业务">
          <el-select
            v-model="platformForm.business"
            clearable
            filterable
            placeholder="不选表示不限定业务"
            class="full-width"
          >
            <el-option
              v-for="m in machineTypeListFiltered"
              :key="m.id"
              :label="m.name"
              :value="m.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="platformForm.sort" :min="1" />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="platformForm.status" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="platformDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submitPlatformForm">确定</el-button>
      </template>
    </el-dialog>

    <!-- 机型字典表单弹窗 -->
    <el-dialog
      v-model="themeDialogVisible"
      :title="editingTheme?.id ? '编辑机型' : '新增机型'"
      width="440px"
    >
      <el-form ref="themeFormRef" :model="themeForm" label-width="96px">
        <el-form-item label="机型名称" required>
          <el-input v-model="themeForm.name" placeholder="如：GR80、某系列" />
        </el-form-item>
        <el-form-item label="所属平台">
          <el-select
            v-model="themeForm.parent_platform"
            clearable
            filterable
            placeholder="不选表示不限定平台"
            class="full-width"
          >
            <el-option
              v-for="p in platformListFiltered"
              :key="p.id"
              :label="p.name"
              :value="p.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="themeForm.sort" :min="1" />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="themeForm.status" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="themeDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submitThemeForm">确定</el-button>
      </template>
    </el-dialog>

    <!-- 批量编辑弹窗 -->
    <el-dialog v-model="bulkDialogVisible" title="批量编辑图片元信息" width="560px">
      <el-alert
        type="info"
        show-icon
        :closable="false"
        style="margin-bottom: 12px"
        :title="`已选择 ${selectedCount} 张图片：可批量追加标签/设置业务、平台、机型与描述。`"
      />
      <el-form :model="bulkForm" label-width="110px">
        <el-form-item label="追加标签">
          <el-input v-model="bulkForm.append_tags" placeholder="逗号分隔，例如：展会,田间,细节（去重追加）" />
        </el-form-item>
        <el-form-item label="覆盖标签">
          <el-input v-model="bulkForm.tags" placeholder="不为空则覆盖写入 tags（谨慎使用）" />
        </el-form-item>
        <el-form-item label="业务类型">
          <el-select v-model="bulkForm.machine_type" clearable filterable placeholder="选择业务（不选则不改）">
            <el-option v-for="opt in machineTypeOptions" :key="opt" :label="opt" :value="opt" />
          </el-select>
        </el-form-item>
        <el-form-item label="平台">
          <el-select v-model="bulkForm.platform" clearable filterable placeholder="选择平台（不选则不改）">
            <el-option v-for="opt in platformOptions" :key="opt" :label="opt" :value="opt" />
          </el-select>
        </el-form-item>
        <el-form-item label="机型">
          <el-select v-model="bulkForm.theme" clearable filterable placeholder="选择机型（不选则不改）">
            <el-option v-for="opt in themeOptions" :key="opt" :label="opt" :value="opt" />
          </el-select>
        </el-form-item>
        <el-form-item label="统一描述">
          <el-input v-model="bulkForm.caption" type="textarea" :rows="3" placeholder="不为空则统一写入所有选中图片的描述" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="bulkDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="bulkSaving" @click="submitBulkUpdate">保存</el-button>
      </template>
    </el-dialog>

    <!-- 批量移动弹窗 -->
    <el-dialog v-model="bulkMoveDialogVisible" title="批量移动到相册" width="520px">
      <el-form :model="bulkMoveForm" label-width="110px">
        <el-form-item label="目标相册" required>
          <el-select v-model="bulkMoveForm.album" filterable placeholder="选择目标相册">
            <el-option v-for="a in albums" :key="a.id" :label="a.name" :value="a.id" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="bulkMoveDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="bulkMoving" @click="submitBulkMove">移动</el-button>
      </template>
    </el-dialog>

    <!-- 绑定到产品版本弹窗（单张/批量共用） -->
    <el-dialog
      v-model="bindDialogVisible"
      :title="bindMode === 'bulk' ? `批量绑定到产品版本（${selectedCount} 张）` : '绑定到产品版本'"
      width="640px"
    >
      <el-alert
        type="info"
        show-icon
        :closable="false"
        style="margin-bottom: 12px"
        :title="bindMode === 'bulk'
          ? '将选中的图库图片批量绑定到指定产品版本（会新增 ProductAsset 记录，不会覆盖图库图片本体信息）。'
          : '将该图库图片绑定到指定产品版本（会新增 ProductAsset 记录，可用于版本回溯）。'"
      />
      <el-form :model="bindForm" label-width="110px">
        <el-form-item label="产品">
          <el-select
            v-model="bindForm.product"
            filterable
            clearable
            placeholder="选择产品（可选，建议填写）"
            class="full-width"
            @change="onBindProductChange"
          >
            <el-option v-for="p in productOptions" :key="p.id" :label="p.name" :value="p.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="产品版本">
          <el-select
            v-model="bindForm.version"
            filterable
            clearable
            placeholder="选择版本（可选）"
            class="full-width"
          >
            <el-option
              v-for="v in versionOptions"
              :key="v.id"
              :label="formatVersionLabel(v)"
              :value="v.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="视图类型">
          <el-select
            v-model="bindForm.view_type"
            filterable
            clearable
            placeholder="可选：正视/侧视/细节/场景..."
            class="full-width"
          >
            <el-option v-for="t in viewTypeOptions" :key="t.id" :label="t.name" :value="t.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="bindForm.sort" :min="1" />
          <span style="margin-left: 10px; color: #64748b; font-size: 12px">
            用于同一版本内展示顺序
          </span>
        </el-form-item>
        <el-form-item v-if="bindMode === 'single'" label="设为主图">
          <el-switch v-model="bindForm.is_main" />
        </el-form-item>
        <el-form-item v-else label="设为主图">
          <el-switch v-model="bindForm.is_main" disabled />
          <span style="margin-left: 10px; color: #64748b; font-size: 12px">
            批量绑定默认不设主图（避免多个主图冲突）
          </span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="bindDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="binding" @click="submitBind">
          {{ bindMode === 'bulk' ? '批量绑定' : '绑定' }}
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="videoPreviewVisible" title="视频预览" width="720px" destroy-on-close>
      <video
        v-if="videoPreviewRow?.video_url"
        :src="videoPreviewRow.video_url"
        controls
        style="width: 100%; max-height: 400px; background: #000; border-radius: 8px"
      />
    </el-dialog>

    <VideoFrameExtractor
      v-model="frameExtractorVisible"
      :video-row="frameExtractorVideo"
      @saved="loadImages"
    />
  </div>
</template>

<script lang="ts" setup>
import { ref, computed, onMounted, watch } from 'vue';
import ProductCrud from './components/ProductCrud.vue';
import VideoFrameExtractor from './components/VideoFrameExtractor.vue';
import VersionCrud from './components/VersionCrud.vue';
import ViewTypeCrud from './components/ViewTypeCrud.vue';
import BindingCrud from './components/BindingCrud.vue';
import { useRouter } from 'vue-router';
import { GALLERY_PUBLIC_PATH } from '../routes';
import type { FormInstance, FormRules, UploadRequestOptions } from 'element-plus';
import { ElMessage, ElMessageBox } from 'element-plus';
import { Search, Picture, CircleCheckFilled, RemoveFilled, VideoCamera } from '@element-plus/icons-vue';
import * as api from '../api';
import {
  galleryImageApiPrefix,
  GetEnterpriseList,
  GetMachineTypeList,
  GetPlatformList,
  GetThemeList,
  CreateEnterprise,
  UpdateEnterprise,
  DeleteEnterprise,
  CreateMachineType,
  UpdateMachineType,
  DeleteMachineType,
  CreatePlatform,
  UpdatePlatform,
  DeletePlatform,
  CreateTheme,
  UpdateTheme,
  DeleteTheme,
  CreateAlbum,
  UpdateAlbum,
  DeleteAlbum,
  DeleteImage,
  SetImageCover,
  UpdateImage
} from '../api';
import { request } from '/@/utils/service';
import { GetGalleryStorageConfig, UpdateGalleryStorageConfig } from '../api';
import { buildGalleryDownloadName } from '../downloadName';

const router = useRouter();

const storageConfig = ref<{
  storage_engine: 'local' | 'minio';
  local_root_path: string;
  local_root_display?: string;
  default_local_root_display?: string;
  path_help?: string;
  minio_bucket?: string;
  can_manage?: boolean;
}>({
  storage_engine: 'local',
  local_root_path: '',
  can_manage: false
});

const storageRootOptions = ref<{ value: string; label: string }[]>([
  { value: '', label: '默认（backend/media/gallery）' }
]);
const storageSaving = ref(false);

const storageEngineLabel = computed(() =>
  storageConfig.value.storage_engine === 'minio' ? 'MinIO 对象存储' : '本地 MEDIA'
);

async function loadStorageConfig() {
  try {
    const res: any = await GetGalleryStorageConfig();
    const d = res?.data ?? res;
    if (d?.storage_engine) {
      storageConfig.value = {
        storage_engine: d.storage_engine,
        local_root_path: d.local_root_path ?? d.local_media_subdir ?? '',
        local_root_display: d.local_root_display,
        default_local_root_display: d.default_local_root_display,
        path_help: d.path_help,
        minio_bucket: d.minio_bucket,
        can_manage: !!d.can_manage
      };
      const hints = Array.isArray(d.local_root_hints) ? d.local_root_hints : [];
      storageRootOptions.value = hints.length
        ? hints
        : [{ value: '', label: '默认（backend/media/gallery）' }];
    }
  } catch {
    /* 忽略：未初始化配置时仍可用默认本地 */
  }
}

async function saveStorageConfig() {
  if (!storageConfig.value.can_manage) return;
  storageSaving.value = true;
  try {
    const res: any = await UpdateGalleryStorageConfig({
      storage_engine: storageConfig.value.storage_engine,
      local_root_path: storageConfig.value.local_root_path
    });
    const d = res?.data ?? res;
    if (d?.storage_engine) {
      storageConfig.value.local_root_display = d.local_root_display;
      storageConfig.value.minio_bucket = d.minio_bucket;
    }
    ElMessage.success(res?.msg || '图库存储配置已更新');
    await loadAlbums();
    if (selectedAlbumId.value) await loadImages();
  } catch (e: any) {
    ElMessage.error(e?.msg || e?.message || '保存失败');
  } finally {
    storageSaving.value = false;
  }
}

function resetLocalRootDefault() {
  storageConfig.value.local_root_path = '';
  saveStorageConfig();
}

function onStorageEngineChange() {
  if (storageConfig.value.storage_engine === 'minio') {
    ElMessageBox.confirm(
      '切换为 MinIO 后，图片 URL 将从对象存储读取；请确认 MinIO 中已有对应 gallery 路径下的文件，或之后新上传的图片将写入 MinIO。',
      '切换图库数据源',
      { type: 'warning', confirmButtonText: '确定切换', cancelButtonText: '取消' }
    )
      .then(() => saveStorageConfig())
      .catch(() => {
        storageConfig.value.storage_engine = 'local';
      });
  } else {
    saveStorageConfig();
  }
}
const activeTab = ref('gallery');
const dataQualityLoading = ref(false);
const dataQuality = ref<any | null>(null);
const qualityDetailVisible = ref(false);
const selectedQualityIssue = ref<any | null>(null);
const qualityRepairPreview = ref<any | null>(null);
const qualityRepairLoading = ref(false);
const qualityIssues = computed(() => dataQuality.value?.issues || []);
const qualityMetricCards = computed(() => {
  const metrics = dataQuality.value?.metrics || {};
  return [
    { label: '图片', value: metrics.images ?? 0 },
    { label: '相册', value: metrics.albums ?? 0 },
    { label: '产品', value: metrics.products ?? 0 },
    { label: '产品版本', value: metrics.versions ?? 0 },
    { label: '绑定记录', value: metrics.assets ?? 0 }
  ];
});

function formatQualitySamples(issue: any) {
  return (issue.items || [])
    .slice(0, 3)
    .map((item: any) => item.value || item.name || item.title || item.id || '-')
    .join('、');
}

function openQualityIssue(issue: any) {
  selectedQualityIssue.value = issue;
  qualityRepairPreview.value = null;
  qualityDetailVisible.value = true;
}

function isQualityRepairableIssue(issue: any) {
  return ['album_invalid_cover', 'album_cover_pointer_missing', 'album_multiple_covers'].includes(issue?.code);
}

function qualityRepairAlbumIds() {
  return (selectedQualityIssue.value?.items || [])
    .map((item: any) => item.id)
    .filter((id: any) => Number.isInteger(Number(id)) && Number(id) > 0)
    .slice(0, 20);
}

async function previewQualityRepair() {
  const albumIds = qualityRepairAlbumIds();
  if (!albumIds.length) {
    ElMessage.warning('当前问题没有可修复的相册记录。');
    return;
  }
  qualityRepairLoading.value = true;
  try {
    const res: any = await api.RepairGalleryDataQuality({
      action: 'repair_album_covers',
      album_ids: albumIds,
      confirm: false
    });
    qualityRepairPreview.value = res?.data ?? res;
  } catch (e: any) {
    ElMessage.error(e?.msg || e?.message || '生成修复预览失败');
  } finally {
    qualityRepairLoading.value = false;
  }
}

async function executeQualityRepair() {
  const albumIds = qualityRepairAlbumIds();
  if (!albumIds.length) return;
  try {
    await ElMessageBox.confirm(
      `确认修复 ${albumIds.length} 个相册的封面关系吗？该操作会更新封面指针和图片封面标记。`,
      '确认修复',
      { type: 'warning', confirmButtonText: '确认修复', cancelButtonText: '取消' }
    );
  } catch {
    return;
  }
  qualityRepairLoading.value = true;
  try {
    await api.RepairGalleryDataQuality({ action: 'repair_album_covers', album_ids: albumIds, confirm: true });
    ElMessage.success('封面关系修复完成');
    qualityDetailVisible.value = false;
    qualityRepairPreview.value = null;
    await loadDataQuality();
  } catch (e: any) {
    ElMessage.error(e?.msg || e?.message || '封面关系修复失败');
  } finally {
    qualityRepairLoading.value = false;
  }
}

async function loadDataQuality() {
  dataQualityLoading.value = true;
  try {
    const res: any = await api.GetGalleryDataQuality({ limit: 50 });
    dataQuality.value = res?.data ?? res;
  } catch (e: any) {
    ElMessage.error(e?.msg || e?.message || '数据质量检查失败');
    console.error(e);
  } finally {
    dataQualityLoading.value = false;
  }
}

const albums = ref<any[]>([]);
const images = ref<any[]>([]);
const selectedIds = ref<number[]>([]);
const selectedAlbumId = ref<number | null>(null);
const searchKeyword = ref('');
const loadingImages = ref(false);

const enterpriseList = ref<any[]>([]);
const entSelected = ref<any[]>([]);
function onEntSelect(rows: any[]) { entSelected.value = rows; }
const machineTypeList = ref<any[]>([]);
const mtSelected = ref<any[]>([]);
function onMTSelect(rows: any[]) { mtSelected.value = rows; }
async function batchToggleMT(enabled: boolean) {
  const ids = mtSelected.value.map((r: any) => r.id);
  if (!ids.length) return;
  await request({ url: '/api/gallery/machine-types/batch_toggle/', method: 'post', data: { ids, status: enabled } });
  ElMessage.success('操作完成'); mtSelected.value = []; await loadMachineTypes();
}
function batchDeleteMT() {
  ElMessageBox.confirm(`确定删除选中的 ${mtSelected.value.length} 个业务吗？`, '提示', { type: 'warning' })
    .then(async () => {
      await request({ url: '/api/gallery/machine-types/multiple_delete/', method: 'delete', data: mtSelected.value.map((r: any) => r.id) });
      ElMessage.success('删除成功'); mtSelected.value = []; await loadMachineTypes();
    }).catch(() => {});
}

const platformList = ref<any[]>([]);
const pfSelected = ref<any[]>([]);
function onPFSelect(rows: any[]) { pfSelected.value = rows; }
async function batchTogglePF(enabled: boolean) {
  const ids = pfSelected.value.map((r: any) => r.id);
  if (!ids.length) return;
  await request({ url: '/api/gallery/platforms/batch_toggle/', method: 'post', data: { ids, status: enabled } });
  ElMessage.success('操作完成'); pfSelected.value = []; await loadPlatforms();
}
function batchDeletePF() {
  ElMessageBox.confirm(`确定删除选中的 ${pfSelected.value.length} 个平台吗？`, '提示', { type: 'warning' })
    .then(async () => {
      await request({ url: '/api/gallery/platforms/multiple_delete/', method: 'delete', data: pfSelected.value.map((r: any) => r.id) });
      ElMessage.success('删除成功'); pfSelected.value = []; await loadPlatforms();
    }).catch(() => {});
}
const themeList = ref<any[]>([]);
const thSelected = ref<any[]>([]);
function onTHSelect(rows: any[]) { thSelected.value = rows; }
async function batchToggleTH(enabled: boolean) {
  const ids = thSelected.value.map((r: any) => r.id);
  if (!ids.length) return;
  await request({ url: '/api/gallery/themes/batch_toggle/', method: 'post', data: { ids, status: enabled } });
  ElMessage.success('操作完成'); thSelected.value = []; await loadThemes();
}
function batchDeleteTH() {
  ElMessageBox.confirm(`确定删除选中的 ${thSelected.value.length} 个机型吗？`, '提示', { type: 'warning' })
    .then(async () => {
      await request({ url: '/api/gallery/themes/multiple_delete/', method: 'delete', data: thSelected.value.map((r: any) => r.id) });
      ElMessage.success('删除成功'); thSelected.value = []; await loadThemes();
    }).catch(() => {});
}

const enterpriseOptions = computed(() => enterpriseList.value.filter((e) => e.status !== false));
const machineTypeListFiltered = computed(() => machineTypeList.value.filter((m) => m.status !== false));
const platformListFiltered = computed(() => platformList.value.filter((p) => p.status !== false));

const machineTypeOptions = computed(() => machineTypeListFiltered.value.map((m) => m.name));
const platformOptions = computed(() => platformListFiltered.value.map((p) => p.name));
const themeOptions = computed(() => themeList.value.filter((t) => t.status !== false).map((t) => t.name));

const uploadEnterpriseId = ref<number | null>(null);
const uploadMachineType = ref<string>('');
const uploadPlatform = ref<string>('');
const uploadTheme = ref<string>('');

/** 上传工具栏：选企业后收窄业务；未选企业则全部业务 */
const toolbarMachineTypeOptions = computed(() => {
  const rows = machineTypeListFiltered.value;
  const entId = uploadEnterpriseId.value;
  if (entId == null) return rows.map((m) => m.name);
  return rows
    .filter((m) => m.enterprise == null || Number(m.enterprise) === Number(entId))
    .map((m) => m.name);
});

const toolbarPlatformOptions = computed(() => {
  const rows = platformListFiltered.value;
  if (!uploadMachineType.value) return rows.map((p) => p.name);
  const biz = machineTypeList.value.find((m) => m.name === uploadMachineType.value);
  const bid = biz?.id;
  if (bid == null) return rows.map((p) => p.name);
  return rows
    .filter((p) => p.business == null || Number(p.business) === Number(bid))
    .map((p) => p.name);
});

const toolbarThemeOptions = computed(() => {
  const rows = themeList.value.filter((t) => t.status !== false);
  if (!uploadPlatform.value) return rows.map((t) => t.name);
  const pf = platformList.value.find((p) => p.name === uploadPlatform.value);
  const pid = pf?.id;
  if (pid == null) return rows.map((t) => t.name);
  return rows
    .filter((th) => th.parent_platform == null || Number(th.parent_platform) === Number(pid))
    .map((t) => t.name);
});

const enterpriseDialogVisible = ref(false);
const editingEnterprise = ref<any | null>(null);
const enterpriseForm = ref({ name: '', sort: 1, status: true });
const enterpriseFormRef = ref<FormInstance>();

const machineTypeDialogVisible = ref(false);
const editingMachineType = ref<any | null>(null);
const machineTypeForm = ref<{ name: string; sort: number; status: boolean; enterprise: number | null }>({
  name: '',
  sort: 1,
  status: true,
  enterprise: null
});
const machineTypeFormRef = ref<FormInstance>();

const platformDialogVisible = ref(false);
const editingPlatform = ref<any | null>(null);
const platformForm = ref<{ name: string; sort: number; status: boolean; business: number | null }>({
  name: '',
  sort: 1,
  status: true,
  business: null
});
const platformFormRef = ref<FormInstance>();

const themeDialogVisible = ref(false);
const editingTheme = ref<any | null>(null);
const themeForm = ref<{ name: string; sort: number; status: boolean; parent_platform: number | null }>({
  name: '',
  sort: 1,
  status: true,
  parent_platform: null
});
const themeFormRef = ref<FormInstance>();

const albumDialogVisible = ref(false);
const editingAlbum = ref<any | null>(null);
const albumFormRef = ref<FormInstance>();
const albumForm = ref<any>({
  name: '',
  slug: '',
  description: '',
  is_public: true,
  sort: 1,
  status: true
});

const albumRules: FormRules = {
  name: [{ required: true, message: '请输入相册名称', trigger: 'blur' }],
  slug: [{ required: true, message: '请输入相册编码', trigger: 'blur' }]
};

const imageDialogVisible = ref(false);
const savingImage = ref(false);
const editingImageId = ref<number | null>(null);
const imageFormRef = ref<FormInstance>();
const imageForm = ref<any>({
  title: '',
  caption: '',
  tags: '',
  machine_type: '',
  platform: '',
  scene: ''
});

// 编辑图片时使用级联选项。停用或历史值仍保留当前值，避免打开旧图片后无法保存；
// 新选择只允许来自当前字典，并根据业务 -> 平台 -> 机型关系收窄范围。
const imageMachineTypeOptions = computed(() => {
  const current = imageForm.value.machine_type;
  const names = machineTypeListFiltered.value.map((item) => item.name);
  return current && !names.includes(current) ? [...names, current] : names;
});

const imagePlatformOptions = computed(() => {
  const current = imageForm.value.platform;
  const machine = machineTypeList.value.find((item) => item.name === imageForm.value.machine_type);
  const rows = platformListFiltered.value.filter(
    (item) => !machine || item.business == null || Number(item.business) === Number(machine.id)
  );
  const names = rows.map((item) => item.name);
  return current && !names.includes(current) ? [...names, current] : names;
});

const imageThemeOptions = computed(() => {
  const current = imageForm.value.scene;
  const platform = platformList.value.find((item) => item.name === imageForm.value.platform);
  const rows = themeList.value
    .filter((item) => item.status !== false)
    .filter((item) => !platform || item.parent_platform == null || Number(item.parent_platform) === Number(platform.id));
  const names = rows.map((item) => item.name);
  return current && !names.includes(current) ? [...names, current] : names;
});

function onImageMachineTypeChange() {
  const machine = machineTypeList.value.find((item) => item.name === imageForm.value.machine_type);
  const platform = platformList.value.find((item) => item.name === imageForm.value.platform);
  if (platform && machine && platform.business != null && Number(platform.business) !== Number(machine.id)) {
    imageForm.value.platform = '';
    imageForm.value.scene = '';
  }
}

function onImagePlatformChange() {
  const platform = platformList.value.find((item) => item.name === imageForm.value.platform);
  const theme = themeList.value.find((item) => item.name === imageForm.value.scene);
  if (theme && platform && theme.parent_platform != null && Number(theme.parent_platform) !== Number(platform.id)) {
    imageForm.value.scene = '';
  }
}

const previewImageList = computed(() =>
  images.value
    .filter((img) => img.media_type !== 'video')
    .map((img) => img.image_url || img.thumbnail_url)
    .filter((url) => !!url)
);

const frameExtractorVisible = ref(false);
const frameExtractorVideo = ref<any | null>(null);
const videoPreviewVisible = ref(false);
const videoPreviewRow = ref<any | null>(null);

function openFrameExtractor(img: any) {
  frameExtractorVideo.value = img;
  frameExtractorVisible.value = true;
}

function openVideoPreview(img: any) {
  videoPreviewRow.value = img;
  videoPreviewVisible.value = true;
}

const currentAlbumName = computed(() => {
  const a = albums.value.find((item) => item.id === selectedAlbumId.value);
  return a ? a.name : '';
});

const selectedCount = computed(() => selectedIds.value.length);

// 计算是否全选
const isAllSelected = computed(() => {
  if (!images.value.length) return false;
  return images.value.every((img) => selectedIds.value.includes(Number(img.id)));
});

function isSelected(id: any) {
  const n = Number(id);
  return selectedIds.value.includes(n);
}

function toggleSelect(id: any) {
  const n = Number(id);
  const idx = selectedIds.value.indexOf(n);
  if (idx >= 0) {
    selectedIds.value.splice(idx, 1);
  } else {
    selectedIds.value.push(n);
  }
}

function clearSelection() {
  selectedIds.value = [];
}

// 全选/取消全选
function toggleSelectAll() {
  if (!images.value.length) return;
  
  if (isAllSelected.value) {
    // 取消全选
    selectedIds.value = [];
  } else {
    // 全选
    selectedIds.value = images.value.map((img) => Number(img.id));
  }
}

// ---- 批量编辑/移动/删除 ----
const bulkDialogVisible = ref(false);
const bulkSaving = ref(false);
const bulkForm = ref<any>({
  append_tags: '',
  tags: '',
  machine_type: '',
  platform: '',
  theme: '',
  caption: ''
});

function openBulkDialog() {
  if (selectedCount.value <= 0) {
    ElMessage.warning('请先选择图片');
    return;
  }
  bulkDialogVisible.value = true;
}

async function submitBulkUpdate() {
  if (selectedCount.value <= 0) return;
  bulkSaving.value = true;
  try {
    await api.BulkUpdateImages({
      ids: selectedIds.value,
      append_tags: (bulkForm.value.append_tags || '').trim() || undefined,
      tags: (bulkForm.value.tags || '').trim() || undefined,
      machine_type: bulkForm.value.machine_type || undefined,
      platform: bulkForm.value.platform || undefined,
      theme: bulkForm.value.theme || undefined,
      caption: (bulkForm.value.caption || '').trim() || undefined
    });
    ElMessage.success('批量更新成功');
    bulkDialogVisible.value = false;
    await loadImages();
    clearSelection();
  } catch (e) {
    ElMessage.error('批量更新失败');
    console.error(e);
  } finally {
    bulkSaving.value = false;
  }
}

const bulkMoveDialogVisible = ref(false);
const bulkMoving = ref(false);
const bulkMoveForm = ref<any>({ album: null });

function openBulkMoveDialog() {
  if (selectedCount.value <= 0) {
    ElMessage.warning('请先选择图片');
    return;
  }
  bulkMoveForm.value.album = null;
  bulkMoveDialogVisible.value = true;
}

async function submitBulkMove() {
  if (selectedCount.value <= 0) return;
  if (!bulkMoveForm.value.album) {
    ElMessage.warning('请选择目标相册');
    return;
  }
  bulkMoving.value = true;
  try {
    await api.BulkMoveImages({ ids: selectedIds.value, album: bulkMoveForm.value.album });
    ElMessage.success('批量移动成功');
    bulkMoveDialogVisible.value = false;
    await loadAlbums();
    await loadImages();
    clearSelection();
  } catch (e) {
    ElMessage.error('批量移动失败');
    console.error(e);
  } finally {
    bulkMoving.value = false;
  }
}

function confirmBulkDelete() {
  if (selectedCount.value <= 0) {
    ElMessage.warning('请先选择图片');
    return;
  }
  ElMessageBox.confirm(`确定删除选中的 ${selectedCount.value} 张图片吗？此操作不可恢复。`, '提示', {
    type: 'warning'
  })
    .then(async () => {
      try {
        await api.BulkDeleteImages({ ids: selectedIds.value });
        ElMessage.success('批量删除成功');
        await loadImages();
        await loadAlbums();
        clearSelection();
      } catch (e) {
        ElMessage.error('批量删除失败');
        console.error(e);
      }
    })
    .catch(() => {});
}

function normalizeListResponse(res: any): any[] {
  // 兼容不同返回形态：request wrapper 可能返回 {data: []} 或 {data: {data: []}}
  const d = res?.data;
  if (Array.isArray(d)) return d;
  if (Array.isArray(d?.data)) return d.data;
  if (Array.isArray(d?.results)) return d.results;
  if (Array.isArray(d?.data?.results)) return d.data.results;
  if (Array.isArray(res)) return res;
  return [];
}

// ---- 绑定到产品版本（单张/批量） ----
const bindDialogVisible = ref(false);
const binding = ref(false);
const bindMode = ref<'single' | 'bulk'>('single');
const bindTargetImageId = ref<number | null>(null);

const productList = ref<any[]>([]);
const versionList = ref<any[]>([]);
const viewTypeList = ref<any[]>([]);

const productOptions = computed(() => productList.value || []);
const versionOptions = computed(() => versionList.value || []);
const viewTypeOptions = computed(() => viewTypeList.value || []);

const bindForm = ref<any>({
  product: null,
  version: null,
  view_type: null,
  sort: 1,
  is_main: false
});

// ---- 编辑弹窗内：单条精准绑定 ----
const bindingSingleInEdit = ref(false);
const imageBindVersionList = ref<any[]>([]);
const imageBindVersionOptions = computed(() => imageBindVersionList.value || []);
const imageBindForm = ref<any>({
  product: null,
  version: null,
  view_type: null,
  sort: 1,
  is_main: false
});

function formatVersionLabel(v: any) {
  // ProductVersion 模型字段: version(版本号), code(版本编码), release_date(发布日期)
  const label = v?.code || v?.version || `#${v?.id}`;
  const dt = v?.release_date ? String(v.release_date) : '';
  return dt ? `${label} - ${dt}` : label;
}

async function loadProductOptions() {
  try {
    const res = await api.GetProductOptions({ limit: 500, status: true });
    productList.value = normalizeListResponse(res);
  } catch (e) {
    console.error('加载产品选项失败', e);
  }
}

async function loadViewTypeOptions() {
  try {
    const res = await api.GetProductViewTypeOptions({ limit: 200, status: true });
    viewTypeList.value = normalizeListResponse(res);
  } catch (e) {
    console.error('加载视图类型失败', e);
  }
}

async function loadVersionOptions(productId: any) {
  versionList.value = [];
  if (!productId) return;
  try {
    const res = await api.GetProductVersionOptions({ product: productId, limit: 500 });
    versionList.value = normalizeListResponse(res);
    // 默认选当前版本（若存在）
    const cur = versionList.value.find((x) => x?.is_current);
    if (cur && !bindForm.value.version) bindForm.value.version = cur.id;
  } catch (e) {
    console.error('加载版本列表失败', e);
  }
}

async function loadImageBindVersionOptions(productId: any) {
  imageBindVersionList.value = [];
  if (!productId) return;
  try {
    const res = await api.GetProductVersionOptions({ product: productId, limit: 500 });
    imageBindVersionList.value = normalizeListResponse(res);
    const cur = imageBindVersionList.value.find((x) => x?.is_current);
    if (cur && !imageBindForm.value.version) imageBindForm.value.version = cur.id;
  } catch (e) {
    console.error('加载版本列表失败（编辑内绑定）', e);
  }
}

function onBindProductChange() {
  bindForm.value.version = null;
  loadVersionOptions(bindForm.value.product);
}

function openBindDialog(mode: 'single' | 'bulk', img?: any) {
  bindMode.value = mode;
  bindTargetImageId.value = mode === 'single' ? Number(img?.id ?? 0) || null : null;
  if (mode === 'bulk' && selectedCount.value <= 0) {
    ElMessage.warning('请先选择图片');
    return;
  }
  // 每次打开绑定弹窗都重置产品上下文，避免把上一张图片的产品误带入当前操作。
  bindForm.value.product = null;
  bindForm.value.version = null;
  versionList.value = [];
  bindForm.value.sort = 1;
  bindForm.value.view_type = null;
  bindForm.value.is_main = false;
  bindDialogVisible.value = true;
}

function onImageBindProductChange() {
  imageBindForm.value.version = null;
  loadImageBindVersionOptions(imageBindForm.value.product);
}

async function submitBindSingleInEdit() {
  if (!editingImageId.value) return;
  const productId = imageBindForm.value.product;
  const versionId = imageBindForm.value.version || null;
  if (!productId) {
    ElMessage.warning('请选择产品后再绑定（版本为可选项）');
    return;
  }

  bindingSingleInEdit.value = true;
  try {
    await api.CreateProductAsset({
      product: productId,
      version: versionId || undefined,
      view_type: imageBindForm.value.view_type || undefined,
      sort: Number(imageBindForm.value.sort || 1),
      is_main: !!imageBindForm.value.is_main,
      gallery_image: editingImageId.value
    });
    ElMessage.success('绑定成功');
  } catch (e) {
    ElMessage.error('绑定失败（可能已绑定/重复约束冲突）');
    console.error(e);
  } finally {
    bindingSingleInEdit.value = false;
  }
}

async function submitBind() {
  const productId = bindForm.value.product;
  const versionId = bindForm.value.version || null;
  if (!productId) {
    ElMessage.warning('请选择产品后再绑定（版本为可选项）');
    return;
  }

  const payloadBase: any = {
    product: productId,
    version: versionId || undefined,
    view_type: bindForm.value.view_type || undefined,
    sort: Number(bindForm.value.sort || 1),
    is_main: bindMode.value === 'single' ? !!bindForm.value.is_main : false
  };

  const ids: number[] =
    bindMode.value === 'single'
      ? bindTargetImageId.value
        ? [bindTargetImageId.value]
        : []
      : selectedIds.value.slice();

  if (!ids.length) {
    ElMessage.warning('未找到要绑定的图片');
    return;
  }

  binding.value = true;
  let ok = 0;
  const failed: Array<{ id: number; err: any }> = [];
  try {
    // 顺序提交：更稳（避免并发太高导致后端压力/重复冲突难追踪）
    for (const gid of ids) {
      try {
        await api.CreateProductAsset({ ...payloadBase, gallery_image: gid });
        ok += 1;
      } catch (e: any) {
        failed.push({ id: gid, err: e });
      }
    }

    if (ok > 0) {
      ElMessage.success(bindMode.value === 'bulk' ? `批量绑定成功：${ok} 张` : '绑定成功');
    }
    if (failed.length) {
      ElMessage.warning(`有 ${failed.length} 张绑定失败（可能已绑定/重复约束冲突）`);
      console.warn('绑定失败明细', failed);
    }

    bindDialogVisible.value = false;
    // 绑定关系变化不影响图库图片列表显示；这里仅做轻量刷新，确保 UI 状态一致
    await loadImages();
    if (bindMode.value === 'bulk') clearSelection();
  } finally {
    binding.value = false;
  }
}

async function loadMachineTypes() {
  try {
    const res = await GetMachineTypeList();
    machineTypeList.value = normalizeListResponse(res);
  } catch (e) {
    console.error('加载机型列表失败', e);
  }
}

async function loadPlatforms() {
  try {
    const res = await GetPlatformList();
    platformList.value = normalizeListResponse(res);
  } catch (e) {
    console.error('加载平台列表失败', e);
  }
}

async function loadThemes() {
  try {
    const res = await GetThemeList();
    themeList.value = normalizeListResponse(res);
  } catch (e) {
    console.error('加载主题列表失败', e);
  }
}

async function loadEnterprises() {
  try {
    const res = await GetEnterpriseList();
    enterpriseList.value = normalizeListResponse(res);
  } catch (e) {
    console.error('加载企业列表失败', e);
  }
}

function enterpriseNameById(id: any) {
  if (id == null || id === '') return '—';
  const e = enterpriseList.value.find((x) => Number(x.id) === Number(id));
  return e?.name ?? '—';
}

function businessNameById(id: any) {
  if (id == null || id === '') return '—';
  const m = machineTypeList.value.find((x) => Number(x.id) === Number(id));
  return m?.name ?? '—';
}

function platformNameById(id: any) {
  if (id == null || id === '') return '—';
  const p = platformList.value.find((x) => Number(x.id) === Number(id));
  return p?.name ?? '—';
}

function onUploadEnterpriseChange() {
  uploadMachineType.value = '';
  uploadPlatform.value = '';
  uploadTheme.value = '';
}

function onUploadMachineChange() {
  uploadPlatform.value = '';
  uploadTheme.value = '';
}

function onUploadPlatformChange() {
  uploadTheme.value = '';
}

function openEnterpriseDialog(row?: any) {
  if (row) {
    editingEnterprise.value = row;
    enterpriseForm.value = { name: row.name, sort: row.sort ?? 1, status: row.status ?? true };
  } else {
    editingEnterprise.value = null;
    enterpriseForm.value = { name: '', sort: 1, status: true };
  }
  enterpriseDialogVisible.value = true;
}

async function submitEnterpriseForm() {
  if (!enterpriseForm.value.name?.trim()) {
    ElMessage.warning('请输入企业名称');
    return;
  }
  try {
    if (editingEnterprise.value?.id) {
      await UpdateEnterprise(editingEnterprise.value.id, enterpriseForm.value);
      ElMessage.success('更新成功');
    } else {
      await CreateEnterprise(enterpriseForm.value);
      ElMessage.success('新增成功');
    }
    enterpriseDialogVisible.value = false;
    await loadEnterprises();
  } catch (e) {
    ElMessage.error('保存失败');
    console.error(e);
  }
}

function confirmDeleteEnterprise(row: any) {
  ElMessageBox.confirm(`确定删除企业「${row.name}」吗？`, '提示', { type: 'warning' })
    .then(async () => {
      try {
        await DeleteEnterprise(row.id);
        ElMessage.success('删除成功');
        await loadEnterprises();
        entSelected.value = [];
      } catch (e) {
        ElMessage.error('删除失败');
        console.error(e);
      }
    })
    .catch(() => {});
}

async function batchToggleEnt(enabled: boolean) {
  const ids = entSelected.value.map((r: any) => r.id);
  if (!ids.length) return;
  try {
    const res: any = await request({ url: '/api/gallery/enterprises/batch_toggle/', method: 'post', data: { ids, status: enabled } });
    ElMessage.success(res?.msg || '批量操作完成');
    entSelected.value = [];
    await loadEnterprises();
  } catch (e) { ElMessage.error('操作失败'); }
}

function batchDeleteEnt() {
  const ids = entSelected.value.map((r: any) => r.id);
  ElMessageBox.confirm(`确定删除选中的 ${ids.length} 个企业吗？`, '提示', { type: 'warning' })
    .then(async () => {
      try {
        await request({ url: '/api/gallery/enterprises/multiple_delete/', method: 'delete', data: ids });
        ElMessage.success('删除成功');
        entSelected.value = [];
        await loadEnterprises();
      } catch (e) { ElMessage.error('删除失败'); }
    }).catch(() => {});
}

function openThemeDialog(row?: any) {
  if (row) {
    editingTheme.value = row;
    themeForm.value = {
      name: row.name,
      sort: row.sort ?? 1,
      status: row.status ?? true,
      parent_platform: row.parent_platform ?? null
    };
  } else {
    editingTheme.value = null;
    themeForm.value = { name: '', sort: 1, status: true, parent_platform: null };
  }
  themeDialogVisible.value = true;
}

async function submitThemeForm() {
  if (!themeForm.value.name?.trim()) {
    ElMessage.warning('请输入主题名称');
    return;
  }
  try {
    if (editingTheme.value?.id) {
      await UpdateTheme(editingTheme.value.id, themeForm.value);
      ElMessage.success('更新成功');
    } else {
      await CreateTheme(themeForm.value);
      ElMessage.success('新增成功');
    }
    themeDialogVisible.value = false;
    await loadThemes();
  } catch (e) {
    ElMessage.error('保存失败');
    console.error(e);
  }
}

function confirmDeleteTheme(row: any) {
  ElMessageBox.confirm(`确定删除机型「${row.name}」吗？`, '提示', { type: 'warning' })
    .then(async () => {
      try {
        await DeleteTheme(row.id);
        ElMessage.success('删除成功');
        await loadThemes();
      } catch (e) {
        ElMessage.error('删除失败');
        console.error(e);
      }
    })
    .catch(() => {});
}

function openMachineTypeDialog(row?: any) {
  if (row) {
    editingMachineType.value = row;
    machineTypeForm.value = {
      name: row.name,
      sort: row.sort ?? 1,
      status: row.status ?? true,
      enterprise: row.enterprise ?? null
    };
  } else {
    editingMachineType.value = null;
    machineTypeForm.value = { name: '', sort: 1, status: true, enterprise: null };
  }
  machineTypeDialogVisible.value = true;
}

async function submitMachineTypeForm() {
  if (!machineTypeForm.value.name?.trim()) {
    ElMessage.warning('请输入业务名称');
    return;
  }
  try {
    if (editingMachineType.value?.id) {
      await UpdateMachineType(editingMachineType.value.id, machineTypeForm.value);
      ElMessage.success('更新成功');
    } else {
      await CreateMachineType(machineTypeForm.value);
      ElMessage.success('新增成功');
    }
    machineTypeDialogVisible.value = false;
    await loadMachineTypes();
  } catch (e) {
    ElMessage.error('保存失败');
    console.error(e);
  }
}

function confirmDeleteMachineType(row: any) {
  ElMessageBox.confirm(`确定删除机型「${row.name}」吗？`, '提示', { type: 'warning' })
    .then(async () => {
      try {
        await DeleteMachineType(row.id);
        ElMessage.success('删除成功');
        await loadMachineTypes();
      } catch (e) {
        ElMessage.error('删除失败');
        console.error(e);
      }
    })
    .catch(() => {});
}

function openPlatformDialog(row?: any) {
  if (row) {
    editingPlatform.value = row;
    platformForm.value = {
      name: row.name,
      sort: row.sort ?? 1,
      status: row.status ?? true,
      business: row.business ?? null
    };
  } else {
    editingPlatform.value = null;
    platformForm.value = { name: '', sort: 1, status: true, business: null };
  }
  platformDialogVisible.value = true;
}

async function submitPlatformForm() {
  if (!platformForm.value.name?.trim()) {
    ElMessage.warning('请输入平台名称');
    return;
  }
  try {
    if (editingPlatform.value?.id) {
      await UpdatePlatform(editingPlatform.value.id, platformForm.value);
      ElMessage.success('更新成功');
    } else {
      await CreatePlatform(platformForm.value);
      ElMessage.success('新增成功');
    }
    platformDialogVisible.value = false;
    await loadPlatforms();
  } catch (e) {
    ElMessage.error('保存失败');
    console.error(e);
  }
}

function confirmDeletePlatform(row: any) {
  ElMessageBox.confirm(`确定删除平台「${row.name}」吗？`, '提示', { type: 'warning' })
    .then(async () => {
      try {
        await DeletePlatform(row.id);
        ElMessage.success('删除成功');
        await loadPlatforms();
      } catch (e) {
        ElMessage.error('删除失败');
        console.error(e);
      }
    })
    .catch(() => {});
}

async function loadAlbums() {
  try {
    const res = await api.GetManageAlbumList();
    albums.value = normalizeListResponse(res);
    if (!selectedAlbumId.value && albums.value.length) {
      selectedAlbumId.value = albums.value[0].id;
      loadImages();
    }
  } catch (e) {
    ElMessage.error('加载相册失败');
    console.error(e);
  }
}

async function loadImages() {
  if (!selectedAlbumId.value) {
    images.value = [];
    return;
  }
  loadingImages.value = true;
  try {
    const res = await api.GetPublicImageList({
      album: selectedAlbumId.value,
      page: 1,
      limit: 999,
      search: searchKeyword.value || undefined
    });
    images.value = normalizeListResponse(res);
    // 切换相册/搜索后，清空选中，避免误操作
    clearSelection();
  } catch (e) {
    ElMessage.error('加载图片失败');
    console.error(e);
  } finally {
    loadingImages.value = false;
  }
}

function handleAlbumSelect(index: string) {
  selectedAlbumId.value = Number(index);
  loadImages();
}

function handleSearch() {
  loadImages();
}

function goPublicGallery() {
  router.push(GALLERY_PUBLIC_PATH);
}

function goProduct() {
  activeTab.value = 'product';
  loadProductsList();
}

function goProductVersion() {
  activeTab.value = 'productVersion';
  loadProductVersionsList();
}

function goProductViewType() {
  activeTab.value = 'productViewType';
  loadProductViewTypesList();
}

function goProductAsset() {
  activeTab.value = 'productAsset';
  loadProductAssetsList();
}

function splitTags(tags: string): string[] {
  return (tags || '')
    .split(/[，,]/)
    .map((t) => t.trim())
    .filter((t) => !!t);
}

function getImageIndex(img: any) {
  const url = img.image_url || img.thumbnail_url;
  return previewImageList.value.indexOf(url);
}

function openAlbumDialog(album?: any) {
  if (album) {
    editingAlbum.value = album;
    albumForm.value = {
      name: album.name,
      slug: album.slug,
      description: album.description,
      is_public: album.is_public,
      sort: album.sort,
      status: album.status
    };
  } else {
    editingAlbum.value = null;
    albumForm.value = {
      name: '',
      slug: '',
      description: '',
      is_public: true,
      sort: 1,
      status: true
    };
  }
  albumDialogVisible.value = true;
}

async function submitAlbumForm() {
  if (!albumFormRef.value) return;
  await albumFormRef.value.validate(async (valid) => {
    if (!valid) return;
    try {
      if (editingAlbum.value?.id) {
        await api.UpdateAlbum(editingAlbum.value.id, albumForm.value);
        ElMessage.success('相册更新成功');
      } else {
        await api.CreateAlbum(albumForm.value);
        ElMessage.success('相册创建成功');
      }
      albumDialogVisible.value = false;
      await loadAlbums();
    } catch (e) {
      ElMessage.error('保存相册失败');
      console.error(e);
    }
  });
}

function confirmDeleteAlbum(album: any) {
  ElMessageBox.confirm(`确定删除相册「${album.name}」及其下所有图片吗？`, '提示', {
    type: 'warning'
  })
    .then(async () => {
      try {
        await api.DeleteAlbum(album.id);
        ElMessage.success('删除成功');
        if (selectedAlbumId.value === album.id) {
          selectedAlbumId.value = null;
        }
        await loadAlbums();
        await loadImages();
      } catch (e) {
        ElMessage.error('删除失败');
        console.error(e);
      }
    })
    .catch(() => {});
}

function downloadFile(img: any) {
  // 视频优先用 video_url，图片用 image_url
  const isVideo = img.media_type === 'video';
  const url = isVideo ? (img.video_url || img.image_url) : (img.image_url || img.thumbnail_url);
  if (!url) { ElMessage.warning('无可下载的文件'); return; }
  const filename = buildGalleryDownloadName(img.title, url, isVideo, `${isVideo ? 'video' : 'image'}_${img.id || ''}`);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.target = '_blank';
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
}

function confirmDeleteImage(img: any) {
  ElMessageBox.confirm('确定删除该图片吗？', '提示', {
    type: 'warning'
  })
    .then(async () => {
      try {
        await api.DeleteImage(img.id);
        ElMessage.success('删除成功');
        await loadImages();
      } catch (e) {
        ElMessage.error('删除失败');
        console.error(e);
      }
    })
    .catch(() => {});
}

async function setAsCover(img: any) {
  try {
    await api.SetImageCover(img.id);
    ElMessage.success('已设为封面');
    await loadImages();
    await loadAlbums();
  } catch (e) {
    ElMessage.error('设置封面失败');
    console.error(e);
  }
}

function openImageDialog(img: any) {
  editingImageId.value = img?.id ?? null;
  imageForm.value = {
    title: img?.title || '',
    caption: img?.caption || '',
    tags: img?.tags || '',
    machine_type: img?.machine_type || '',
    platform: img?.platform || '',
    scene: img?.scene || ''
  };

  // 每次打开图片编辑都重置绑定上下文，避免上一张图片的产品被误用于当前图片。
  imageBindForm.value.product = null;
  imageBindForm.value.version = null;
  imageBindForm.value.sort = 1;
  imageBindForm.value.view_type = null;
  imageBindForm.value.is_main = false;
  imageBindVersionList.value = [];

  imageDialogVisible.value = true;
}

async function submitImageForm() {
  if (!editingImageId.value) return;
  savingImage.value = true;
  try {
    await api.UpdateImage(editingImageId.value, imageForm.value);
    ElMessage.success('保存成功');
    imageDialogVisible.value = false;
    await loadImages();
  } catch (e) {
    ElMessage.error('保存失败');
    console.error(e);
  } finally {
    savingImage.value = false;
  }
}

// 自定义上传：调用 /api/gallery/images/bulk-upload/
async function handleUploadRequest(options: UploadRequestOptions) {
  if (!selectedAlbumId.value) {
    ElMessage.warning('请先选择相册');
    return;
  }
  const formData = new FormData();
  formData.append('album', String(selectedAlbumId.value));
  formData.append('images', options.file as File);
  if (uploadMachineType.value) formData.append('machine_type', uploadMachineType.value);
  if (uploadPlatform.value) formData.append('platform', uploadPlatform.value);
  if (uploadTheme.value) formData.append('theme', uploadTheme.value);

  try {
    await request({
      url: galleryImageApiPrefix + 'bulk-upload/',
      method: 'post',
      headers: {
        'Content-Type': 'multipart/form-data'
      },
      data: formData
    });
    ElMessage.success('上传成功');
    await loadImages();
    options.onSuccess && options.onSuccess({} as any);
  } catch (e) {
    ElMessage.error('上传失败');
    console.error(e);
    options.onError && options.onError(e as any);
  }
}

// 这些函数由子组件内部处理，此处仅作为占位避免报错
function loadProductsList() {
  // ProductCrud 组件自行处理数据加载
}

function loadProductVersionsList() {
  // VersionCrud 组件自行处理数据加载
}

function loadProductViewTypesList() {
  // ViewTypeCrud 组件自行处理数据加载
}

function loadProductAssetsList() {
  // BindingCrud 组件自行处理数据加载
}

onMounted(() => {
  loadStorageConfig();
  loadAlbums();
  loadEnterprises();
  loadMachineTypes();
  loadPlatforms();
  loadThemes();
  loadProductOptions();
  loadViewTypeOptions();
});

watch(activeTab, (tab) => {
  if (tab === 'dataQuality' && !dataQuality.value) loadDataQuality();
});

let searchTimer: any = null;
watch(searchKeyword, () => {
  if (searchTimer) clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    handleSearch();
  }, 500);
});
</script>

<style scoped lang="scss">
$accent: #0d9488;
$text: #1e293b;
$text-muted: #64748b;
$bg: #f8fafc;
$card-bg: #ffffff;
$border: #e2e8f0;
$radius: 12px;
$radius-sm: 8px;
$shadow: 0 1px 3px rgba(0, 0, 0, 0.06);

.full-width {
  width: 100%;
}

.gallery-manage-page {
  padding: 24px 20px 40px;
  background: $bg;
  min-height: 100vh;
}

.manage-header {
  margin-bottom: 24px;

  .manage-header-top {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 6px;
  }

  .manage-title {
    font-size: 24px;
    font-weight: 700;
    color: $text;
    margin: 0;
  }

  .manage-desc {
    font-size: 14px;
    color: $text-muted;
    margin: 0;
  }
}

.storage-switch-wrap {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.storage-switch-label {
  font-size: 13px;
  color: $text-muted;
}

.storage-root-select {
  width: 220px;
}

.manage-desc code {
  font-size: 12px;
  background: #f1f5f9;
  padding: 1px 4px;
  border-radius: 4px;
}

.manage-tabs {
  :deep(.el-tabs__nav) {
    display: flex;
    align-items: center;
    width: 100%;
  }

  :deep(.el-tabs__header) {
    margin-bottom: 20px;
  }

  :deep(.el-tabs__item.is-active) {
    color: $accent;
    font-weight: 600;
  }

  :deep(.el-tabs__active-bar) {
    background-color: $accent;
  }

  :deep(.el-tabs__nav-wrap::after) {
    background: $border;
  }

  :deep(.el-tabs__indicator) {
    background-color: $accent;
  }

  :deep(.el-tabs__item:hover),
  :deep(.el-tabs__active-bar) {
    color: $accent;
  }

  :deep(.el-tabs__ink-bar) {
    background: $accent;
  }
}

.manage-layout {
  display: grid;
  grid-template-columns: 280px 1fr;
  gap: 24px;
  align-items: start;
}

.album-sidebar {
  position: sticky;
  top: 24px;
}

.sidebar-card {
  background: $card-bg;
  border-radius: $radius;
  border: 1px solid $border;
  box-shadow: $shadow;
  overflow: hidden;
}

.sidebar-header {
  padding: 16px 18px;
  border-bottom: 1px solid $border;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}

.sidebar-title {
  font-size: 15px;
  font-weight: 600;
  color: $text;
}

.sidebar-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.album-nav {
  max-height: 60vh;
  overflow-y: auto;
}

.album-nav-empty {
  padding: 24px 18px;
  font-size: 13px;
  color: $text-muted;
  text-align: center;
}

.album-nav-item {
  display: flex;
  align-items: center;
  width: 100%;
  padding: 12px 18px;
  border: none;
  background: none;
  text-align: left;
  font-size: 14px;
  color: $text;
  cursor: pointer;
  transition: background 0.2s ease;
  border-bottom: 1px solid #f1f5f9;

  &:last-child {
    border-bottom: none;
  }

  &:hover {
    background: #f8fafc;
  }

  &.active {
    background: rgba(13, 148, 136, 0.08);
    color: $accent;
    font-weight: 500;
  }
}

.album-nav-name {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.album-nav-count {
  font-size: 12px;
  color: $text-muted;
  margin-left: 6px;
  flex-shrink: 0;
}

.album-nav-private {
  font-size: 11px;
  color: #dc2626;
  margin-left: 4px;
  flex-shrink: 0;
}

.album-nav-more {
  margin-left: 8px;
  padding: 2px 6px;
  cursor: pointer;
  font-size: 16px;
  color: $text-muted;
  border-radius: 4px;
  line-height: 1;

  &:hover {
    color: $text;
    background: #e2e8f0;
  }
}

.image-main {
  min-width: 0;
}

.main-card {
  background: $card-bg;
  border-radius: $radius;
  border: 1px solid $border;
  box-shadow: $shadow;
  overflow: hidden;
  min-height: 420px;
}

.main-header {
  padding: 18px 22px;
  border-bottom: 1px solid $border;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 14px;
}

.main-title-wrap {
  display: flex;
  align-items: center;
  gap: 8px;
}

.main-title {
  font-size: 16px;
  font-weight: 600;
  color: $text;
}

.main-subtitle {
  font-size: 13px;
  color: $text-muted;
  padding: 2px 10px;
  background: #f1f5f9;
  border-radius: 6px;
}

.main-toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}

.toolbar-select {
  width: 120px;
}

.toolbar-search {
  width: 220px;
  min-width: 160px;
}

.image-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 16px;
  padding: 20px 22px 28px;
}

.image-item {
  border: 1px solid $border;
  border-radius: $radius-sm;
  overflow: hidden;
  background: #fff;
}

.video-thumb-wrap {
  position: relative;
  width: 100%;
  height: 160px;
  cursor: pointer;
  background: #0f172a;
  .video-poster {
    width: 100%;
    height: 100%;
    object-fit: cover;
  }
  .video-play-badge {
    position: absolute;
    left: 50%;
    top: 50%;
    transform: translate(-50%, -50%);
    color: #fff;
    font-size: 28px;
    text-shadow: 0 2px 8px rgba(0, 0, 0, 0.5);
    pointer-events: none;
  }
}

.type-badge.video-badge {
  position: absolute;
  left: 8px;
  bottom: 8px;
  background: rgba(99, 102, 241, 0.9);
  color: #fff;
  font-size: 11px;
  padding: 2px 6px;
  border-radius: 4px;
  z-index: 2;
}

.image-item-thumb {
  position: relative;
  aspect-ratio: 4 / 3;
  background: #f1f5f9;

  :deep(.el-image) {
    width: 100%;
    height: 100%;
  }
}

.select-toggle {
  position: absolute;
  top: 8px;
  left: 8px;
  z-index: 2;
  width: 22px;
  height: 22px;
  border: 2px solid #fff;
  border-radius: 4px;
  background: rgba(0, 0, 0, 0.35);
  cursor: pointer;

  &.checked {
    background: $accent;
    border-color: $accent;
  }
}

.check-mark {
  color: #fff;
  font-size: 14px;
  line-height: 18px;
}

.cover-badge {
  position: absolute;
  top: 8px;
  right: 8px;
  z-index: 2;
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 4px;
  background: $accent;
  color: #fff;
}

.image-item-body {
  padding: 10px 12px 12px;
}

.image-item-title {
  font-size: 13px;
  font-weight: 500;
  color: $text;
  margin-bottom: 6px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.image-item-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-bottom: 6px;
}

.image-item-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-bottom: 8px;
}

.mini-tag {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 4px;
  background: #f1f5f9;
  color: $text-muted;
}

.image-item-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.dict-card {
  background: $card-bg;
  border-radius: $radius;
  border: 1px solid $border;
  padding: 16px 18px 20px;
}

.quality-panel {
  padding: 22px;
  background: #fff;
  border: 1px solid $border;
  border-radius: $radius;
  box-shadow: $shadow;
}

.quality-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 18px;
}

.quality-title {
  color: $text;
  font-size: 17px;
  font-weight: 650;
}

.quality-desc {
  margin-top: 5px;
  color: $text-muted;
  font-size: 13px;
}

.quality-metrics {
  display: grid;
  grid-template-columns: repeat(5, minmax(120px, 1fr));
  gap: 12px;
  margin-bottom: 18px;
}

.quality-metric-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 14px 16px;
  background: #f8fafc;
  border: 1px solid $border;
  border-radius: $radius-sm;

  span {
    color: $text-muted;
    font-size: 12px;
  }

  strong {
    color: $text;
    font-size: 23px;
    line-height: 1;
  }
}

.quality-samples {
  margin-top: 5px;
  color: $text-muted;
  font-size: 12px;
}

.quality-detail-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}

.quality-detail-title {
  color: $text;
  font-size: 16px;
  font-weight: 650;
}

.quality-detail-action {
  margin-bottom: 14px;
  color: $text-muted;
  font-size: 13px;
  line-height: 1.6;
}

.quality-detail-table {
  margin-bottom: 18px;
}

.quality-repair-box {
  padding: 16px;
  background: #fff9ed;
  border: 1px solid #f6d998;
  border-radius: $radius-sm;
}

.quality-repair-title {
  color: #8a5b00;
  font-size: 14px;
  font-weight: 650;
}

.quality-repair-desc {
  margin: 7px 0 12px;
  color: #8c7448;
  font-size: 12px;
  line-height: 1.6;
}

.quality-repair-alert {
  margin: 14px 0 10px;
}

.quality-change-row {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 0;
  border-bottom: 1px solid #f3e3bd;
  color: #6b5b3c;
  font-size: 12px;
}

@media (max-width: 900px) {
  .quality-metrics {
    grid-template-columns: repeat(2, minmax(120px, 1fr));
  }

  .quality-header {
    align-items: flex-start;
    flex-direction: column;
  }
}

.dict-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 14px;
}

.dict-title {
  font-size: 15px;
  font-weight: 600;
  color: $text;
}

.dict-table {
  width: 100%;
}

.main-empty {
  padding: 48px 0;
}

.image-error {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
  color: $text-muted;
  font-size: 28px;
}
</style>
