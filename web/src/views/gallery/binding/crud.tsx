import * as api from './api';
import { h } from 'vue';
import {
    PageQuery,
    AddReq,
    DelReq,
    EditReq,
    CreateCrudOptionsProps,
    CreateCrudOptionsRet,
} from '@fast-crud/fast-crud';

export const createCrudOptions = function ({ crudExpose }: CreateCrudOptionsProps): CreateCrudOptionsRet {
    const pageRequest = async (query: PageQuery) => await api.GetList(query);
    const editRequest = async ({ form, row }: EditReq) => {
        form.id = row.id;
        return await api.UpdateObj(form);
    };
    const delRequest = async ({ row }: DelReq) => await api.DelObj(row.id);
    const addRequest = async ({ form }: AddReq) => await api.AddObj(form);

    const productDict = { url: '/api/product/products/', method: 'get', value: 'id', label: 'name' };
    const versionDict = { url: '/api/product/versions/', method: 'get', value: 'id', label: 'version', params: { limit: 500 } };
    const viewTypeDict = { url: '/api/product/view-types/', method: 'get', value: 'id', label: 'name' };
    const imageDict = { url: '/api/gallery/images/', method: 'get', value: 'id', label: 'title', params: { limit: 1000 } };

    return {
        crudOptions: {
            container: { is: 'fs-layout-card' },
            request: { pageRequest, addRequest, editRequest, delRequest },
            actionbar: { buttons: { add: { show: true } } },
            rowHandle: {
                fixed: 'right',
                width: 180,
                buttons: {
                    view: { show: false },
                    edit: { type: 'text' },
                    remove: { type: 'text' },
                },
            },
            columns: {
                _index: {
                    title: '序号',
                    form: { show: false },
                    column: {
                        align: 'center',
                        width: 70,
                        columnSetDisabled: true,
                        formatter: (ctx: any) => {
                            return (((ctx?.index ?? 0) + 1) + (((crudExpose?.crudBinding?.value?.pagination?.currentPage ?? 1) - 1) * (crudExpose?.crudBinding?.value?.pagination?.pageSize ?? 10))) + '';
                        },
                    },
                },
                product: {
                    title: '产品',
                    type: 'dict-select',
                    dict: { ...productDict } as any,
                    search: { show: true },
                    column: {
                        minWidth: 160,
                        formatter: (ctx: any) => ctx.row?.product_name || '-',
                    },
                    form: {
                        rules: [{ required: true, message: '请选择产品' }],
                        valueChange(_key: string, _value: any, form: any, { getColumn, immediate }: any) {
                            if (immediate) return;
                            form.version = undefined;
                            const versionCol = getColumn('version');
                            if (versionCol) {
                                versionCol.dict = {
                                    ...versionDict,
                                    params: _value ? { product: _value, limit: 500 } : { limit: 500 },
                                };
                            }
                        },
                    },
                },
                product_enterprise_name: {
                    title: '所属企业',
                    type: 'text',
                    form: { show: false },
                    search: { show: true },
                    column: {
                        width: 120,
                        formatter: (ctx: any) => ctx.row?.product_enterprise_name || '-',
                    },
                },
                product_machine_type_name: {
                    title: '所属机型',
                    type: 'text',
                    form: { show: false },
                    search: { show: true },
                    column: {
                        width: 120,
                        formatter: (ctx: any) => ctx.row?.product_machine_type_name || '-',
                    },
                },
                product_platform_name: {
                    title: '所属平台',
                    type: 'text',
                    form: { show: false },
                    search: { show: true },
                    column: {
                        width: 120,
                        formatter: (ctx: any) => ctx.row?.product_platform_name || '-',
                    },
                },
                version: {
                    title: '版本',
                    type: 'dict-select',
                    dict: { ...versionDict } as any,
                    search: { show: true },
                    column: {
                        width: 140,
                        formatter: (ctx: any) => ctx.row?.version_name || '-',
                    },
                },
                view_type: {
                    title: '视图类型',
                    type: 'dict-select',
                    dict: { ...viewTypeDict } as any,
                    search: { show: true },
                    column: {
                        width: 140,
                        formatter: (ctx: any) => ctx.row?.view_type_name || '-',
                    },
                },
                gallery_image: {
                    title: '图库图片',
                    type: 'dict-select',
                    dict: { ...imageDict } as any,
                    search: { show: true },
                    column: {
                        width: 160,
                        formatter: (ctx: any) => {
                            const title = ctx.row?.image_title;
                            const id = ctx.row?.gallery_image;
                            if (title) return `${title} (#${id})`;
                            return id ? `#${id}` : '-';
                        },
                    },
                    form: {
                        rules: [{ required: true, message: '请选择图库图片' }],
                        component: {
                            filterable: true,
                            placeholder: '输入图片标题搜索',
                        } as any,
                        helper: '搜索图库图片标题进行绑定（支持模糊搜索）',
                    },
                },
                thumbnail_url: {
                    title: '缩略图',
                    form: { show: false },
                    column: {
                        width: 90,
                        align: 'center',
                        cellRender: ({ row }: any) => {
                            const url = row?.thumbnail_url || row?.image_url;
                            if (!url) return '-';
                            return h('img', {
                                src: url,
                                style: 'width:60px;height:60px;object-fit:cover;border-radius:4px;',
                            });
                        },
                    },
                },
                is_main: {
                    title: '主图',
                    type: 'dict-switch',
                    dict: {
                        data: [
                            { label: '是', value: true, color: 'success' },
                            { label: '否', value: false, color: 'info' },
                        ],
                    } as any,
                    form: { value: false },
                    column: { width: 80, align: 'center' },
                },
                sort: {
                    title: '排序',
                    type: 'number',
                    column: { width: 80, align: 'center' },
                    form: { value: 1 },
                },
            },
        },
    };
};
