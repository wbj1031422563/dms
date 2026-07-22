import * as api from './api';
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
                name: {
                    title: '视图名称',
                    type: 'text',
                    search: { show: true },
                    column: { minWidth: 160 },
                    form: {
                        rules: [{ required: true, message: '请输入视图名称' }],
                    },
                },
                code: {
                    title: '视图编码',
                    type: 'text',
                    column: { width: 160 },
                },
                description: {
                    title: '说明',
                    type: 'text',
                    column: { minWidth: 200, showOverflowTooltip: true },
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
