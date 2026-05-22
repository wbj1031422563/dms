import { CrudOptions, AddReq, DelReq, EditReq, dict, CrudExpose, compute } from '@fast-crud/fast-crud';
import { ElMessageBox } from 'element-plus';
import { nextTick, ref } from 'vue';
import XEUtils from 'xe-utils';
import * as api from './api';
import { dictionary } from '/@/utils/dictionary';
import { successMessage } from '../../../utils/message';
import { auth } from '/@/utils/authFunction';
import { getBaseURL } from '/@/utils/baseUrl';

interface CreateCrudOptionsTypes {
    output: any;
    crudOptions: CrudOptions;
}

//此处为crudOptions配置
export const createCrudOptions = function ({ crudExpose }: { crudExpose: CrudExpose; }): CreateCrudOptionsTypes {
    const pageRequest = async (query: any) => {
        return await api.GetList(query);
    };
    const editRequest = async ({ form, row }: EditReq) => {
        form.id = row.id;
        return await api.UpdateObj(form);
    };
    const delRequest = async ({ row }: DelReq) => {
        return await api.DelObj(row.id);
    };
    const addRequest = async ({ form }: AddReq) => {
        return await api.AddObj(form);
    };
    const selectedRows = ref<any>([]);

    const onSelectionChange = (changed: any) => {
        const tableData = crudExpose.getTableData();
        const unChanged = tableData.filter((row: any) => !changed.includes(row));
        XEUtils.arrayEach(changed, (item: any) => {
            const ids = XEUtils.pluck(selectedRows.value, 'id');
            if (!ids.includes(item.id)) {
                selectedRows.value = XEUtils.union(selectedRows.value, [item]);
            }
        });
        XEUtils.arrayEach(unChanged, (unItem: any) => {
            selectedRows.value = XEUtils.remove(selectedRows.value, (item: any) => item.id !== unItem.id);
        });
    };

    const toggleRowSelection = () => {
        const tableRef = crudExpose.getBaseTableRef();
        const tableData = crudExpose.getTableData();
        const selected = XEUtils.filter(tableData, (item: any) => {
            const ids = XEUtils.pluck(selectedRows.value, 'id');
            return ids.includes(item.id);
        });

        nextTick(() => {
            XEUtils.arrayEach(selected, (item) => {
                tableRef.toggleRowSelection(item, true);
            });
        });
    };

    const batchDelete = async () => {
        const keys = XEUtils.pluck(selectedRows.value, 'id');
        if (!keys.length) return;
        await ElMessageBox.confirm(`确定删除选中的 ${keys.length} 条记录吗？`, '批量删除', {
            type: 'warning',
        });
        await api.BatchDelete(keys);
        selectedRows.value = [];
        successMessage('删除成功');
        crudExpose.doRefresh();
    };

    //权限判定

    // @ts-ignore
    return {
        crudOptions: {
            request: {
                pageRequest,
                addRequest,
                editRequest,
                delRequest,
            },
            pagination: {
                show: true
            },
            actionbar: {
                buttons: {
                    batchDelete: {
                        text: '批量删除',
                        type: 'danger',
                        icon: 'Delete',
                        show: auth('downloadCenter:BatchDelete'),
                        click: batchDelete,
                    },
                    add: {
                        show: false
                    }
                }
            },
            toolbar: {
                buttons: {
                    export: {
                        show: false
                    }
                }
            },
            rowHandle: {
                fixed: 'right',
                width: 200,
                buttons: {
                    view: {
                        show: false
                    },
                    edit: {
                        show: false
                    },
                    remove: {
                        iconRight: 'Delete',
                        show: auth('downloadCenter:Delete'),
                        type: 'text',
                    },
                    download: {
                        show: compute(ctx => ctx.row.task_status === 2) as any,
                        text: '下载文件',
                        type: 'warning',
                        click: (ctx) => window.open(getBaseURL(ctx.row.url), '_blank')
                    }
                },
            },
            table: {
                rowKey: 'id',
                onSelectionChange,
                onRefreshed: () => toggleRowSelection(),
            },
            form: {
                col: { span: 24 },
                labelWidth: '100px',
                wrapper: {
                    is: 'el-dialog',
                    width: '600px',
                },
            },
            columns: {
                _selection: {
                    title: '选择',
                    form: { show: false },
                    column: {
                        type: 'selection',
                        align: 'center',
                        width: '55px',
                        columnSetDisabled: true,
                    },
                },
                _index: {
                    title: '序号',
                    form: { show: false },
                    column: {
                        type: 'index',
                        align: 'center',
                        width: '70px',
                        columnSetDisabled: true, //禁止在列设置中选择
                    },
                },
                task_name: {
                    title: '任务名',
                    type: 'text',
                    column: {
                        minWidth: 160,
                        align: 'left'
                    },
                    search: {
                        show: true
                    }
                },
                file_name: {
                    title: '文件名',
                    type: 'text',
                    column: {
                        minWidth: 160,
                        align: 'left'
                    },
                    search: {
                        show: true
                    }
                },
                size: {
                    title: '文件大小(b)',
                    type: 'number',
                    column: {
                        width: 100
                    }
                },
                task_status: {
                    title: '任务状态',
                    type: 'dict-select',
                    dict: dict({
                        data: [
                            { label: '任务已创建', value: 0 },
                            { label: '任务进行中', value: 1 },
                            { label: '任务完成', value: 2 },
                            { label: '任务失败', value: 3 },
                        ]
                    }),
                    column: {
                        width: 120
                    },
                    search: {
                        show: true
                    }
                },
                create_datetime: {
                    title: '创建时间',
                    column: {
                        width: 160
                    }
                },
                update_datetime: {
                    title: '创建时间',
                    column: {
                        width: 160
                    }
                },
                creator_name: {
                    title: '创建人',
                    column: {
                        minWidth: 140
                    },
                    form: {
                        show: false
                    }
                },
                creator: {
                    title: '创建人ID',
                    column: {
                        show: false
                    },
                    search: {
                        show: false
                    },
                    form: {
                        show: false
                    }
                }
            },
        },
    };
};
