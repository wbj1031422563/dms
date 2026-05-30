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
    const versionDict = { url: '/api/product/versions/', method: 'get', value: 'id', label: 'version' };
    const viewTypeDict = { url: '/api/product/view-types/', method: 'get', value: 'id', label: 'name' };

    return {
        crudOptions: {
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
                    title: '图库图片ID',
                    type: 'number',
                    search: { show: true },
                    column: {
                        width: 110,
                        align: 'center',
                        formatter: (ctx: any) => ctx.row?.image_title || ('#' + (ctx.row?.gallery_image ?? '')),
                    },
                    form: {
                        rules: [{ required: true, message: '请输入要绑定的图库图片ID' }],
                        helper: '在图库中查看到图片ID后填入；后续可改为图片选择器',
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
