import { request } from '/@/utils/service';

export const galleryAlbumApiPrefix = '/api/gallery/albums/';
export const galleryImageApiPrefix = '/api/gallery/images/';
export const galleryEnterpriseApiPrefix = '/api/gallery/enterprises/';
export const galleryMachineTypeApiPrefix = '/api/gallery/machine-types/';
export const galleryPlatformApiPrefix = '/api/gallery/platforms/';
export const galleryThemeApiPrefix = '/api/gallery/themes/';
export const galleryStorageConfigApi = '/api/gallery/storage-config/';
export const galleryDataQualityApi = '/api/gallery/data-quality/';
export const galleryDataQualityRepairApi = '/api/gallery/data-quality/repair/';

export function GetGalleryDataQuality(params?: { limit?: number }) {
  return request({
    url: galleryDataQualityApi,
    method: 'get',
    params: { limit: params?.limit ?? 50 }
  });
}

export function RepairGalleryDataQuality(data: {
  action: 'repair_album_covers';
  album_ids: Array<number | string>;
  confirm?: boolean;
}) {
  return request({
    url: galleryDataQualityRepairApi,
    method: 'post',
    data
  });
}

export const productApiPrefix = '/api/product/products/';
export const productVersionApiPrefix = '/api/product/versions/';
export const productViewTypeApiPrefix = '/api/product/view-types/';
export const productAssetApiPrefix = '/api/product/assets/';

export function GetProductOptions(params?: { status?: boolean; limit?: number; search?: string }) {
  return request({
    url: productApiPrefix,
    method: 'get',
    params: { limit: params?.limit ?? 200, status: params?.status, search: params?.search }
  });
}

export function GetProductVersionOptions(params: { product: number | string; limit?: number }) {
  return request({
    url: productVersionApiPrefix,
    method: 'get',
    params: { limit: params?.limit ?? 200, product: params.product }
  });
}

export function GetProductViewTypeOptions(params?: { status?: boolean; limit?: number }) {
  return request({
    url: productViewTypeApiPrefix,
    method: 'get',
    params: { limit: params?.limit ?? 200, status: params?.status }
  });
}

export function CreateProductAsset(data: {
  product: number | string;
  gallery_image: number | string;
  version?: number | string | null;
  view_type?: number | string | null;
  sort?: number;
  is_main?: boolean;
}) {
  return request({
    url: productAssetApiPrefix,
    method: 'post',
    data
  });
}

export function DeleteProductAsset(id: number | string) {
  return request({
    url: `${productAssetApiPrefix}${id}/`,
    method: 'delete'
  });
}

export function GetEnterpriseList(params?: { status?: boolean }) {
  return request({
    url: galleryEnterpriseApiPrefix,
    method: 'get',
    params: { limit: 200, ...params }
  });
}

export function CreateEnterprise(data: { name: string; sort?: number; status?: boolean }) {
  return request({ url: galleryEnterpriseApiPrefix, method: 'post', data });
}
export function UpdateEnterprise(id: number | string, data: any) {
  return request({ url: `${galleryEnterpriseApiPrefix}${id}/`, method: 'put', data });
}
export function DeleteEnterprise(id: number | string) {
  return request({ url: `${galleryEnterpriseApiPrefix}${id}/`, method: 'delete' });
}

export function GetMachineTypeList(params?: { status?: boolean }) {
  return request({
    url: galleryMachineTypeApiPrefix,
    method: 'get',
    params: { limit: 200, ...params }
  });
}

export function GetPlatformList(params?: { status?: boolean }) {
  return request({
    url: galleryPlatformApiPrefix,
    method: 'get',
    params: { limit: 200, ...params }
  });
}

export function GetThemeList(params?: { status?: boolean }) {
  return request({
    url: galleryThemeApiPrefix,
    method: 'get',
    params: { limit: 200, ...params }
  });
}

export function CreateMachineType(data: { name: string; sort?: number; status?: boolean; enterprise?: number | null }) {
  return request({ url: galleryMachineTypeApiPrefix, method: 'post', data });
}
export function UpdateMachineType(id: number | string, data: any) {
  return request({ url: `${galleryMachineTypeApiPrefix}${id}/`, method: 'put', data });
}
export function DeleteMachineType(id: number | string) {
  return request({ url: `${galleryMachineTypeApiPrefix}${id}/`, method: 'delete' });
}

export function CreatePlatform(data: { name: string; sort?: number; status?: boolean; business?: number | null }) {
  return request({ url: galleryPlatformApiPrefix, method: 'post', data });
}
export function UpdatePlatform(id: number | string, data: any) {
  return request({ url: `${galleryPlatformApiPrefix}${id}/`, method: 'put', data });
}
export function DeletePlatform(id: number | string) {
  return request({ url: `${galleryPlatformApiPrefix}${id}/`, method: 'delete' });
}

export function CreateTheme(data: { name: string; sort?: number; status?: boolean; parent_platform?: number | null }) {
  return request({ url: galleryThemeApiPrefix, method: 'post', data });
}
export function UpdateTheme(id: number | string, data: any) {
  return request({ url: `${galleryThemeApiPrefix}${id}/`, method: 'put', data });
}
export function DeleteTheme(id: number | string) {
  return request({ url: `${galleryThemeApiPrefix}${id}/`, method: 'delete' });
}

export function GetPublicAlbumList(params?: { page?: number; limit?: number }) {
  return request({
    url: galleryAlbumApiPrefix,
    method: 'get',
    params: {
      page: params?.page || 1,
      limit: params?.limit || 100,
      status: true,
      is_public: true
    }
  });
}

export function GetManageAlbumList(params?: { page?: number; limit?: number }) {
  return request({
    url: galleryAlbumApiPrefix,
    method: 'get',
    params: {
      page: params?.page || 1,
      limit: params?.limit || 100
    }
  });
}

export function GetAlbumImages(albumId: number | string) {
  return request({
    url: `${galleryAlbumApiPrefix}${albumId}/images/`,
    method: 'get'
  });
}

export function GetPublicImageList(params?: {
  page?: number;
  limit?: number;
  album?: number | string;
  search?: string;
  tags?: string;
  machine_type?: string;
  platform?: string;
  scene?: string;
  theme?: string;
  enterprise?: number | string;
}) {
  return request({
    url: galleryImageApiPrefix,
    method: 'get',
    params: {
      page: params?.page || 1,
      limit: params?.limit || 24,
      album: params?.album,
      search: params?.search,
      tags: params?.tags,
      machine_type: params?.machine_type,
      platform: params?.platform,
      scene: params?.scene,
      theme: params?.theme,
      enterprise: params?.enterprise
    }
  });
}

export function CreateAlbum(data: any) {
  return request({
    url: galleryAlbumApiPrefix,
    method: 'post',
    data
  });
}

export function UpdateAlbum(id: number | string, data: any) {
  return request({
    url: `${galleryAlbumApiPrefix}${id}/`,
    method: 'put',
    data
  });
}

export function DeleteAlbum(id: number | string) {
  return request({
    url: `${galleryAlbumApiPrefix}${id}/`,
    method: 'delete'
  });
}

export function DeleteImage(id: number | string) {
  return request({
    url: `${galleryImageApiPrefix}${id}/`,
    method: 'delete'
  });
}

export function SetImageCover(id: number | string) {
  return request({
    url: `${galleryImageApiPrefix}${id}/set_cover/`,
    method: 'post'
  });
}

export function UpdateImage(id: number | string, data: any) {
  return request({
    url: `${galleryImageApiPrefix}${id}/`,
    method: 'patch',
    data
  });
}

export function GetImagePrevNext(imageId: number | string, albumId?: number | string) {
  return request({
    url: `${galleryImageApiPrefix}${imageId}/prev_next/`,
    method: 'get',
    params: { album: albumId }
  });
}

export function BulkUpdateImages(data: {
  ids: Array<number | string>;
  tags?: string;
  append_tags?: string;
  machine_type?: string;
  platform?: string;
  scene?: string;
  theme?: string;
  title?: string;
  caption?: string;
}) {
  return request({
    url: `${galleryImageApiPrefix}bulk-update/`,
    method: 'post',
    data
  });
}

export function BulkMoveImages(data: { ids: Array<number | string>; album: number | string }) {
  return request({
    url: `${galleryImageApiPrefix}bulk-move/`,
    method: 'post',
    data
  });
}

export function BulkDeleteImages(data: { ids: Array<number | string> }) {
  return request({
    url: `${galleryImageApiPrefix}bulk-delete/`,
    method: 'post',
    data
  });
}

/** 图库存储源：local=本地 MEDIA，minio=MinIO */
export function GetGalleryStorageConfig() {
  return request({
    url: galleryStorageConfigApi,
    method: 'get'
  });
}

export function GetVideoMeta(imageId: number | string) {
  return request({
    url: `${galleryImageApiPrefix}${imageId}/video-meta/`,
    method: 'get'
  });
}

export function ExtractVideoFramesPreview(
  imageId: number | string,
  data: {
    start_time?: number;
    end_time?: number;
    fps?: number;
    max_frames?: number;
    timestamps?: number[];
  }
) {
  return request({
    url: `${galleryImageApiPrefix}${imageId}/extract-frames/preview/`,
    method: 'post',
    data
  });
}

export function ExtractVideoFramesSave(
  imageId: number | string,
  data: {
    times: number[];
    tag_prefix?: string;
    title_prefix?: string;
    add_timestamp_tag?: boolean;  // 是否添加时间戳标签
  }
) {
  return request({
    url: `${galleryImageApiPrefix}${imageId}/extract-frames/save/`,
    method: 'post',
    data
  });
}

export function UpdateGalleryStorageConfig(data: {
  storage_engine: 'local' | 'minio';
  /** 相对 backend 的路径，如 media/gallery；留空为默认 */
  local_root_path?: string;
  /** @deprecated 兼容旧字段 */
  local_media_subdir?: string;
}) {
  return request({
    url: galleryStorageConfigApi,
    method: 'put',
    data
  });
}
