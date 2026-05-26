import type { RouteRecordRaw } from 'vue-router';

/** 与后台菜单 web_path 保持一致（init_gallery_menu / 菜单管理） */
export const GALLERY_PUBLIC_PATH = '/gallery/index';
export const GALLERY_MANAGE_PATH = '/gallery/manage';

/** 与菜单 component_name 对齐，便于跳转与兜底路由命名 */
/** 须含 /index，避免 dynamicImport 同时匹配 manage/components 下多个 vue 导致组件为 false */
export const GALLERY_PUBLIC_COMPONENT = 'gallery/index';
export const GALLERY_MANAGE_COMPONENT = 'gallery/manage/index';

export const GALLERY_PUBLIC_NAME = 'gallery';
export const GALLERY_MANAGE_NAME = 'galleryManage';

/** 未在动态菜单注册时的兜底路由 name */
export const GALLERY_PUBLIC_FALLBACK_NAME = 'galleryPublicFallback';
export const GALLERY_MANAGE_FALLBACK_NAME = 'galleryManageFallback';

const galleryRouteMeta = {
  isLink: '',
  isHide: true,
  isAffix: false,
  isIframe: false,
  icon: 'iconfont icon-tupian',
  roles: ['admin'],
} as const;

/** 公开图库展示页：菜单未配置 /gallery 时由 backEnd 注入 */
export const galleryPublicFallbackRoute: RouteRecordRaw = {
  path: GALLERY_PUBLIC_PATH,
  name: GALLERY_PUBLIC_FALLBACK_NAME,
  component: () => import('/@/views/gallery/index.vue'),
  meta: {
    ...galleryRouteMeta,
    title: '图片图库',
    isKeepAlive: true,
  },
};

/** 图库管理页：菜单未配置 /gallery/manage 时由 backEnd 注入 */
export const galleryManageFallbackRoute: RouteRecordRaw = {
  path: GALLERY_MANAGE_PATH,
  name: GALLERY_MANAGE_FALLBACK_NAME,
  component: () => import('/@/views/gallery/manage/index.vue'),
  meta: {
    ...galleryRouteMeta,
    title: '图库管理',
    isKeepAlive: true,
  },
};
