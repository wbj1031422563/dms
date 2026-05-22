import type { InjectionKey } from 'vue';

/** 图库管理页内嵌子页切换（产品/分类/看板等 Tab） */
export type GalleryManageTabNav = {
  setTab: (name: string) => void;
};

export const galleryManageTabNavKey: InjectionKey<GalleryManageTabNav> = Symbol('galleryManageTabNav');
