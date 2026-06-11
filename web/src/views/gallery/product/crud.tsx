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

    const enterpriseDict = { url: '/api/gallery/enterprises/', method: 'get', value: 'id', label: 'name' };
    const machineTypeDict = { url: '/api/gallery/machine-types/', method: 'get', value: 'id', label: 'name' };
    const platformDict = { url: '/api/gallery/platforms/', method: 'get', value: 'id', label: 'name' };

    return {
        crudOptions: {
            request: { pageRequest, addRequest, editRequest, delRequest },
            actionbar: {
                buttons: { add: { show: true } },
            },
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
                    title: '产品名称',
                    type: 'text',
                    search: { show: true },
                    column: { minWidth: 160, showOverflowTooltip: true },
                    form: {
                        rules: [{ required: true, message: '请输入产品名称' }],
                    },
                },
                code: {
                    title: '产品编码',
                    type: 'text',
                    search: { show: true },
                    column: { width: 160 },
                    form: {
                        rules: [{ required: true, message: '请输入产品编码（唯一）' }],
                    },
                },
                enterprise: {
                    title: '所属企业',
                    type: 'dict-select',
                    dict: { ...enterpriseDict } as any,
                    search: { show: true },
                    column: {
                        width: 140,
                        formatter: (ctx: any) => ctx.row?.enterprise_name || '-',
                    },
                    form: {
                        // 选择企业后，重置机型/平台并联动过滤机型选项
                        valueChange(_key: string, _value: any, form: any, { getColumn, immediate }: any) {
                            if (immediate) return; // 编辑回显时不触发重置
                            form.machine_type = undefined;
                            form.platform = undefined;
                            // 动态更新机型下拉的 API 过滤参数
                            const mtCol = getColumn('machine_type');
                            if (mtCol) {
                                mtCol.dict = {
                                    ...machineTypeDict,
                                    url: _value
                                        ? `/api/gallery/machine-types/?enterprise=${_value}`
                                        : '/api/gallery/machine-types/',
                                };
                            }
                        },
                    },
                },
                machine_type: {
                    title: '所属机型',
                    type: 'dict-select',
                    dict: { ...machineTypeDict } as any,
                    search: { show: true },
                    column: {
                        width: 140,
                        formatter: (ctx: any) => ctx.row?.machine_type_name || '-',
                    },
                    form: {
                        // 选择机型后，重置平台并联动过滤平台选项
                        valueChange(_key: string, _value: any, form: any, { getColumn, immediate }: any) {
                            if (immediate) return;
                            form.platform = undefined;
                            const pfCol = getColumn('platform');
                            if (pfCol) {
                                pfCol.dict = {
                                    ...platformDict,
                                    url: _value
                                        ? `/api/gallery/platforms/?business=${_value}`
                                        : '/api/gallery/platforms/',
                                };
                            }
                        },
                    },
                },
                platform: {
                    title: '所属平台',
                    type: 'dict-select',
                    dict: { ...platformDict } as any,
                    search: { show: true },
                    column: {
                        width: 140,
                        formatter: (ctx: any) => ctx.row?.platform_name || '-',
                    },
                },
                description: {
                    title: '产品描述',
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
