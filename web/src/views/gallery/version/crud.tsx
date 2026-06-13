import * as api from './api';
import {
    PageQuery,
    AddReq,
    DelReq,
    EditReq,
    CreateCrudOptionsProps,
    CreateCrudOptionsRet,
} from '@fast-crud/fast-crud';
import { request } from '/@/utils/service';

let productData: any[] = [];

async function loadProductData() {
    try {
        const res = await request({ url: '/api/product/products/', method: 'get' });
        productData = res?.data || res?.data?.data || res?.data?.results || [];
    } catch(e) { console.error('加载产品列表失败', e); }
}

export const createCrudOptions = function ({ crudExpose }: CreateCrudOptionsProps): CreateCrudOptionsRet {
    const pageRequest = async (query: PageQuery) => await api.GetList(query);
    const editRequest = async ({ form, row }: EditReq) => {
        form.id = row.id;
        return await api.UpdateObj(form);
    };
    const delRequest = async ({ row }: DelReq) => await api.DelObj(row.id);
    const addRequest = async ({ form }: AddReq) => await api.AddObj(form);

    loadProductData();
    const productDict = { data: productData, value: 'id', label: 'name' };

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
                    title: '所属产品',
                    type: 'dict-select',
                    dict: { ...productDict } as any,
                    search: { show: true },
                    column: {
                        minWidth: 160,
                        formatter: (ctx: any) => ctx.row?.product_name || '-',
                    },
                    form: {
                        rules: [{ required: true, message: '请选择所属产品' }],
                    },
                },
                version: {
                    title: '版本号',
                    type: 'text',
                    search: { show: true },
                    column: { width: 140 },
                    form: {
                        rules: [{ required: true, message: '请输入版本号' }],
                    },
                },
                code: {
                    title: '版本编码',
                    type: 'text',
                    column: { width: 160 },
                },
                release_date: {
                    title: '发布日期',
                    type: 'date',
                    column: { width: 120 },
                    form: {
                        component: { valueFormat: 'YYYY-MM-DD' } as any,
                    },
                },
                description: {
                    title: '版本描述',
                    type: 'textarea',
                    column: { show: false },
                    form: { col: { span: 24 } },
                },
                sort: {
                    title: '排序',
                    type: 'number',
                    column: { width: 80, align: 'center' },
                    form: { value: 1 },
                },
                status: {
                    title: '状态',
                    type: 'dict-switch',
                    dict: {
                        data: [
                            { label: '启用', value: true, color: 'success' },
                            { label: '停用', value: false, color: 'danger' },
                        ],
                    } as any,
                    form: { value: true },
                    column: { width: 90, align: 'center' },
                },
            },
        },
    };
};
