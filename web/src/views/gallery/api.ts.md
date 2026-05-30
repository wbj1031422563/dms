import { request } from '/@/utils/service';

export const galleryImageApiPrefix = '/api/gallery/images/';

// ===== Album =====
export function GetManageAlbumList(params?: any) {
  return request({ url: '/api/gallery/albums/', method: 'get', params: { limit: 100, ...params } });
}

export function GetPublicImageList(params?: any) {
  return request({ url: '/api/gallery/images/', method: 'get', params });
}

export function CreateAlbum(data: any) {
  return request({ url: '/api/gallery/albums/', method: 'post', data });
}

export function UpdateAlbum(id: any, data: any) {
  return request({ url: `/api/gallery/albums/${id}/`, method: 'put', data });
}

export function DeleteAlbum(id: any) {
  return request({ url: `/api/gallery/albums/${id}/`, method: 'delete' });
}

// ===== Image =====
export function DeleteImage(id: any) {
  return request({ url: `/api/gallery/images/${id}/`, method: 'delete' });
}

export function SetImageCover(id: any) {
  return request({ url: `/api/gallery/images/${id}/set-cover/`, method: 'post' });
}

export function UpdateImage(id: any, data: any) {
  return request({ url: `/api/gallery/images/${id}/`, method: 'patch', data });
}

export function BulkUpdateImages(data: any) {
  return request({ url: '/api/gallery/images/bulk-update/', method: 'post', data });
}

export function BulkDeleteImages(data: any) {
  return request({ url: '/api/gallery/images/bulk-delete/', method: 'post', data });
}

export function BulkMoveImages(data: any) {
  return request({ url: '/api/gallery/images/bulk-move/', method: 'post', data });
}

// ===== Enterprise =====
export function GetEnterpriseList(params?: any) {
  return request({ url: '/api/gallery/enterprises/', method: 'get', params });
}

export function CreateEnterprise(data: any) {
  return request({ url: '/api/gallery/enterprises/', method: 'post', data });
}

export function UpdateEnterprise(id: any, data: any) {
  return request({ url: `/api/gallery/enterprises/${id}/`, method: 'put', data });
}

export function DeleteEnterprise(id: any) {
  return request({ url: `/api/gallery/enterprises/${id}/`, method: 'delete' });
}

// ===== MachineType (业务/机型) =====
export function GetMachineTypeList(params?: any) {
  return request({ url: '/api/gallery/machine-types/', method: 'get', params });
}

export function CreateMachineType(data: any) {
  return request({ url: '/api/gallery/machine-types/', method: 'post', data });
}

export function UpdateMachineType(id: any, data: any) {
  return request({ url: `/api/gallery/machine-types/${id}/`, method: 'put', data });
}

export function DeleteMachineType(id: any) {
  return request({ url: `/api/gallery/machine-types/${id}/`, method: 'delete' });
}

// ===== Platform =====
export function GetPlatformList(params?: any) {
  return request({ url: '/api/gallery/platforms/', method: 'get', params });
}

export function CreatePlatform(data: any) {
  return request({ url: '/api/gallery/platforms/', method: 'post', data });
}

export function UpdatePlatform(id: any, data: any) {
  return request({ url: `/api/gallery/platforms/${id}/`, method: 'put', data });
}

export function DeletePlatform(id: any) {
  return request({ url: `/api/gallery/platforms/${id}/`, method: 'delete' });
}

// ===== Theme =====
export function GetThemeList(params?: any) {
  return request({ url: '/api/gallery/themes/', method: 'get', params });
}

export function CreateTheme(data: any) {
  return request({ url: '/api/gallery/themes/', method: 'post', data });
}

export function UpdateTheme(id: any, data: any) {
  return request({ url: `/api/gallery/themes/${id}/`, method: 'put', data });
}

export function DeleteTheme(id: any) {
  return request({ url: `/api/gallery/themes/${id}/`, method: 'delete' });
}

// ===== Product Options (for bind dialog) =====
export function GetProductOptions(params?: any) {
  return request({ url: '/api/product/products/', method: 'get', params });
}

export function GetProductVersionOptions(params?: any) {
  return request({ url: '/api/product/versions/', method: 'get', params });
}

export function GetProductViewTypeOptions(params?: any) {
  return request({ url: '/api/product/view-types/', method: 'get', params });
}

export function CreateProductAsset(data: any) {
  return request({ url: '/api/product/assets/', method: 'post', data });
}
