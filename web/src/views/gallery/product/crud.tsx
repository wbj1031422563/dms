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

// 手动加载下拉数据
let enterpriseData: any[] = [];
let machineTypeData: any[] = [];
let platformData: any[] = [];

async function loadDictData() {
    try {
        const [eRes, mRes, pRes] = await Promise.all([
            request({ url: '/api/gallery/enterprises/', method: 'get' }),
            request({ url: '/api/gallery/machine-types/', method: 'get' }),
            request({ url: '/api/gallery/platforms/', method: 'get' }),
        ]);
        enterpriseData = eRes?.data || eRes?.data?.data || eRes?.data?.results || [];
        machineTypeData = mRes?.data || mRes?.data?.data || mRes?.data?.results || [];
        platformData = pRes?.data || pRes?.data?.data || pRes?.data?.results || [];
    } catch(e) { console.error('加载产品字典失败', e); }
}

export const createCrudOptions = function ({ crudExpose }: CreateCrudOptionsProps): CreateCrudOptionsRet {
    const pageRequest = async (query: PageQuery) => await api.GetList(query);
    const editRequest = async ({ form, row }: EditReq) => {
        form.id = row.id;
        return await api.UpdateObj(form);
    };
    const delRequest = async ({ row }: DelReq) => await api.DelObj(row.id);
    const addRequest = async ({ form }: AddReq) => await api.AddObj(form);

    loadDictData();

    const enterpriseDict = { data: enterpriseData, value: 'id', label: 'name' };
    const machineTypeDict = { data: machineTypeData, value: 'id', label: 'name' };
    const platformDict = { data: platformData, value: 'id', label: 'name' };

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
                        valueChange(_key: string, _value: any, form: any, { getColumn, immediate }: any) {
                            if (immediate) return;
                            form.machine_type = undefined;
                            form.platform = undefined;
                            const mtCol = getColumn('machine_type');
                            if (mtCol) {
                                mtCol.dict = {
                                    data: _value ? machineTypeData.filter((m: any) => m.enterprise == _value) : machineTypeData,
                                    value: 'id',
                                    label: 'name',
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
                        valueChange(_key: string, _value: any, form: any, { getColumn, immediate }: any) {
                            if (immediate) return;
                            form.platform = undefined;
                            const pfCol = getColumn('platform');
                            if (pfCol) {
                                pfCol.dict = {
                                    data: _value ? platformData.filter((p: any) => p.business == _value) : platformData,
                                    value: 'id',
                                    label: 'name',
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
